#include "jin_engine.h"

#include <algorithm>
#include <atomic>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#if defined(__APPLE__)
#include <llama/llama.h>
#else
#include "llama.h"
#endif

namespace {
constexpr int context_size = 4096;
constexpr int response_tokens = 1536;
constexpr int minimum_reply_tokens = 128;
std::atomic<bool> cancelled{false};
std::mutex engine_lock;

using Model = std::unique_ptr<llama_model, decltype(&llama_model_free)>;
using Context = std::unique_ptr<llama_context, decltype(&llama_free)>;
using Sampler = std::unique_ptr<llama_sampler, decltype(&llama_sampler_free)>;
Model model(nullptr, llama_model_free);
std::string loaded_path;

char *copy_result(const std::string &text) {
    auto *result = static_cast<char *>(std::malloc(text.size() + 1));
    if (result) {
        std::memcpy(result, text.c_str(), text.size() + 1);
    }
    return result;
}

void append_tokens(const llama_vocab *vocab, std::vector<llama_token> &tokens,
                   const std::string &text, bool special) {
    if (text.empty()) return;
    const auto size = -llama_tokenize(vocab, text.data(), text.size(), nullptr, 0, false, special);
    if (size <= 0 || tokens.size() + size > context_size - minimum_reply_tokens) {
        throw std::runtime_error("The message is too long. Shorten it and try again.");
    }
    const auto offset = tokens.size();
    tokens.resize(offset + size);
    if (llama_tokenize(vocab, text.data(), text.size(), tokens.data() + offset,
                       size, false, special) != size) {
        throw std::runtime_error("Could not encode the message.");
    }
}

std::string generate(const char *path, const char *system, const char *prompt, const jin_chat_turn *history, size_t history_count, const char *assistant_prefix, float temperature, int max_tokens, bool &truncated, jin_token_callback callback, void *callback_context) {
    cancelled.store(false);
    static const bool initialized = [] { llama_backend_init(); return true; }();
    (void) initialized;
    if (!model || loaded_path != path) {
        model.reset();
        auto options = llama_model_default_params();
#if defined(__APPLE__)
        options.n_gpu_layers = 99;
#else
        options.n_gpu_layers = 0;
#endif
        model.reset(llama_model_load_from_file(path, options));
        if (!model) throw std::runtime_error("Could not load the 2B model.");
        loaded_path = path;
    }
    const auto *vocab = llama_model_get_vocab(model.get());
    std::vector<llama_token> tokens;
    // Qwen3.5 ChatML with the thinking block already closed.
    if (*system) {
        append_tokens(vocab, tokens, "<|im_start|>system\n", true);
        append_tokens(vocab, tokens, system, false);
        append_tokens(vocab, tokens, "<|im_end|>\n", true);
    }
    const auto history_offset = tokens.size();
    append_tokens(vocab, tokens, "<|im_start|>user\n", true);
    append_tokens(vocab, tokens, prompt, false);
    append_tokens(vocab, tokens, "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", true);

    if (*assistant_prefix) {
        std::vector<llama_token> prefix_tokens;
        append_tokens(vocab, prefix_tokens, assistant_prefix, false);
        const auto available = context_size - minimum_reply_tokens - static_cast<int>(tokens.size());
        const auto keep = std::min<size_t>(prefix_tokens.size(), std::min(available, 768));
        tokens.insert(tokens.end(), prefix_tokens.end() - keep, prefix_tokens.end());
    }
    max_tokens = std::min(max_tokens, context_size - static_cast<int>(tokens.size()));
    for (size_t i = history_count; i > 0; --i) {
        const auto &turn = history[i - 1];
        std::vector<llama_token> turn_tokens;
        append_tokens(vocab, turn_tokens,
                      turn.is_assistant ? "<|im_start|>assistant\n" : "<|im_start|>user\n", true);
        append_tokens(vocab, turn_tokens, turn.content, false);
        append_tokens(vocab, turn_tokens, "<|im_end|>\n", true);
        if (tokens.size() + turn_tokens.size() > context_size - max_tokens) break;
        tokens.insert(tokens.begin() + history_offset, turn_tokens.begin(), turn_tokens.end());
    }

    auto settings = llama_context_default_params();
    settings.n_ctx = context_size;
    settings.n_batch = 256;
    settings.n_ubatch = 256;
    const auto cores = std::thread::hardware_concurrency();
    settings.n_threads = settings.n_threads_batch = cores >= 4 ? 4 : 2;
    Context ctx(llama_init_from_model(model.get(), settings), llama_free);
    if (!ctx) throw std::runtime_error("Could not allocate memory for the 2B model.");
    llama_set_abort_callback(ctx.get(), [](void *) { return cancelled.load(); }, nullptr);

    auto decode = [&ctx](llama_token *data, int count) {
        if (cancelled.load()) throw std::runtime_error("Stopped.");
        if (llama_decode(ctx.get(), llama_batch_get_one(data, count)) != 0) {
            throw std::runtime_error(cancelled.load() ? "Stopped." : "Local model evaluation failed.");
        }
    };
    for (size_t offset = 0; offset < tokens.size(); offset += settings.n_batch) {
        const auto count = std::min<size_t>(settings.n_batch, tokens.size() - offset);
        decode(tokens.data() + offset, count);
    }

    Sampler sampler(llama_sampler_chain_init(llama_sampler_chain_default_params()), llama_sampler_free);
    if (temperature > 0) {
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_top_k(20));
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_top_p(0.95f, 1));
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_temp(temperature));
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_dist(LLAMA_DEFAULT_SEED));
    } else {
        llama_sampler_chain_add(sampler.get(), llama_sampler_init_greedy());
    }
    std::string answer;
    for (int count = 0; count < max_tokens; ++count) {
        if (cancelled.load()) throw std::runtime_error("Stopped.");
        auto token = llama_sampler_sample(sampler.get(), ctx.get(), -1);
        if (llama_vocab_is_eog(vocab, token)) return answer;
        const auto start = answer.size();
        char piece[256];
        int length = llama_token_to_piece(vocab, token, piece, sizeof(piece), 0, false);
        if (length < 0) {
            std::vector<char> large_piece(-length);
            length = llama_token_to_piece(vocab, token, large_piece.data(), large_piece.size(), 0, false);
            if (length > 0) answer.append(large_piece.data(), length);
        } else {
            answer.append(piece, length);
        }
        if (callback && answer.size() > start) {
            callback(callback_context, answer.data() + start, answer.size() - start);
        }
        if (count + 1 < max_tokens) decode(&token, 1);
    }
    truncated = true;
    return answer;
}
}

void jin_cancel(void) {
    cancelled.store(true);
}

char *jin_generate(const char *path, const char *system, const char *prompt,
                   const jin_chat_turn *history, size_t history_count, const char *assistant_prefix, float temperature, int max_tokens, int *success, jin_token_callback callback, void *callback_context) {
    try {
        const std::lock_guard<std::mutex> lock(engine_lock);
        bool truncated = false;
        auto result = generate(path, system, prompt, history, history_count, assistant_prefix, temperature, std::clamp(max_tokens, 1, response_tokens), truncated, callback, callback_context);
        *success = truncated ? 2 : 1;
        return copy_result(result);
    } catch (const std::exception &error) {
        *success = 0;
        return copy_result(error.what());
    }
}

void jin_free(char *result) {
    std::free(result);
}
