#include "jin_engine.h"

#include <cstring>
#include <jni.h>
#include <string>

namespace {
std::string utf8(JNIEnv *env, jbyteArray input) {
    std::string text(env->GetArrayLength(input), '\0');
    env->GetByteArrayRegion(input, 0, text.size(), reinterpret_cast<jbyte *>(text.data()));
    return text;
}
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_org_jinquran_phone_MainActivity_generateNative(JNIEnv *env, jclass, jbyteArray path,
                                                  jbyteArray system, jbyteArray prompt, jfloat temperature) {
    int success = 0;
    auto *text = jin_generate(utf8(env, path).c_str(), utf8(env, system).c_str(),
                              utf8(env, prompt).c_str(), temperature, &success);
    const auto length = text ? std::strlen(text) : 0;
    const auto result = env->NewByteArray(length + 1);
    jbyte status = success && text ? 1 : 0;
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
