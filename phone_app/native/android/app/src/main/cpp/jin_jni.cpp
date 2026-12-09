#include "jin_engine.h"

#include <cstring>
#include <jni.h>
#include <string>
#include <vector>

namespace {
std::string utf8(JNIEnv *env, jbyteArray input) {
    std::string text(env->GetArrayLength(input), '\0');
    env->GetByteArrayRegion(input, 0, text.size(), reinterpret_cast<jbyte *>(text.data()));
    return text;
}

struct ReplyStream {
    JNIEnv *env;
    jobject receiver;
    jmethodID append;
};

void emit_token(void *context, const char *bytes, size_t count) {
    const auto &stream = *static_cast<ReplyStream *>(context);
    if (stream.env->ExceptionCheck()) return;
    auto chunk = stream.env->NewByteArray(count);
    if (!chunk) return;
    stream.env->SetByteArrayRegion(chunk, 0, count, reinterpret_cast<const jbyte *>(bytes));
    stream.env->CallVoidMethod(stream.receiver, stream.append, chunk);
    stream.env->DeleteLocalRef(chunk);
}
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_org_jinquran_phone_MainActivity_generateNative(JNIEnv *env, jclass, jbyteArray path,
                                                  jbyteArray system, jbyteArray prompt, jobjectArray history,
                                                  jbooleanArray assistant, jbyteArray prefix, jfloat temperature,
                                                  jint max_tokens, jobject receiver) {
    const auto count = env->GetArrayLength(history);
    std::vector<std::string> strings;
    strings.reserve(count);
    std::vector<jboolean> roles(count);
    if (count) env->GetBooleanArrayRegion(assistant, 0, count, roles.data());
    for (jsize i = 0; i < count; ++i) {
        auto content = static_cast<jbyteArray>(env->GetObjectArrayElement(history, i));
        strings.push_back(utf8(env, content));
        env->DeleteLocalRef(content);
    }

    std::vector<jin_chat_turn> turns;
    turns.reserve(count);
    for (jsize i = 0; i < count; ++i) {
        turns.push_back({strings[i].c_str(), roles[i] == JNI_TRUE});
    }

    ReplyStream stream{env, receiver, nullptr};
    if (receiver) {
        jclass stream_class = env->GetObjectClass(receiver);
        stream.append = env->GetMethodID(stream_class, "append", "([B)V");
        env->DeleteLocalRef(stream_class);
        if (!stream.append) return nullptr;
    }
    int success = 0;
    auto *text = jin_generate(utf8(env, path).c_str(), utf8(env, system).c_str(), utf8(env, prompt).c_str(),
                              turns.data(), turns.size(), utf8(env, prefix).c_str(), temperature, max_tokens,
                              &success, receiver ? emit_token : nullptr, receiver ? &stream : nullptr);
    if (env->ExceptionCheck()) {
        jin_free(text);
        return nullptr;
    }
    const auto length = text ? std::strlen(text) : 0;
    const auto result = env->NewByteArray(length + 1);
    jbyte status = text ? success : 0;
    if (result) {
        env->SetByteArrayRegion(result, 0, 1, &status);
        if (length) env->SetByteArrayRegion(result, 1, length, reinterpret_cast<jbyte *>(text));
    }
    jin_free(text);
    return result;
}

extern "C" JNIEXPORT void JNICALL
Java_org_jinquran_phone_MainActivity_cancelNative(JNIEnv *, jclass) {
    jin_cancel();
}
