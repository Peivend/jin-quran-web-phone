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
constexpr int response_tokens = 768;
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
    if (size <= 0 || tokens.size() + size > context_size - response_tokens) {
        throw std::runtime_error("The message is too long. Shorten it and try again.");
    }
    const auto offset = tokens.size();
    tokens.resize(offset + size);
    if (llama_tokenize(vocab, text.data(), text.size(), tokens.data() + offset,
                       size, false, special) != size) {
        throw std::runtime_error("Could not encode the message.");
    }
}

std::string generate(const char *path, const char *system, const char *prompt, float temperature) {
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
    append_tokens(vocab, tokens, "<|im_start|>user\n", true);
    append_tokens(vocab, tokens, prompt, false);
    append_tokens(vocab, tokens, "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", true);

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
    for (int count = 0; count < response_tokens; ++count) {
        if (cancelled.load()) throw std::runtime_error("Stopped.");
        auto token = llama_sampler_sample(sampler.get(), ctx.get(), -1);
        if (llama_vocab_is_eog(vocab, token)) break;
        char piece[256];
        int length = llama_token_to_piece(vocab, token, piece, sizeof(piece), 0, false);
        if (length < 0) {
            std::vector<char> large_piece(-length);
            length = llama_token_to_piece(vocab, token, large_piece.data(), large_piece.size(), 0, false);
            if (length > 0) answer.append(large_piece.data(), length);
        } else {
            answer.append(piece, length);
        }
        if (count + 1 < response_tokens) decode(&token, 1);
    }
    return answer;
}
}

void jin_cancel(void) {
    cancelled.store(true);
}

char *jin_generate(const char *path, const char *system, const char *prompt,
                   float temperature, int *success) {
    try {
        const std::lock_guard<std::mutex> lock(engine_lock);
        auto result = generate(path, system, prompt, temperature);
        *success = 1;
        return copy_result(result);
    } catch (const std::exception &error) {
        *success = 0;
        return copy_result(error.what());
    }
}

void jin_free(char *result) {
    std::free(result);
}
