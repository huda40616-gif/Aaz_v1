#include <jni.h>
#include <cstdint>

namespace {

// FNV-1a + hardware ARM64 CRC32C when compiled on aarch64 with CRC extension.
uint64_t fast_digest_64(const uint8_t* data, jsize len) {
    uint64_t hash = 14695981039346656037ULL;
#if defined(__aarch64__) && defined(__ARM_FEATURE_CRC32)
    uint32_t crc = 0xFFFFFFFFU;
    jsize idx = 0;
    while (idx + 8 <= len) {
        uint64_t word = 0;
        for (int b = 0; b < 8; ++b) {
            word |= (static_cast<uint64_t>(data[idx + b]) << (b * 8));
        }
        asm volatile("crc32cx %w0, %w0, %x1" : "+r"(crc) : "r"(word));
        idx += 8;
    }
    while (idx < len) {
        uint32_t byte_val = data[idx++];
        asm volatile("crc32cb %w0, %w0, %w1" : "+r"(crc) : "r"(byte_val));
    }
    hash ^= static_cast<uint64_t>(~crc);
#endif
    for (jsize i = 0; i < len; ++i) {
        hash ^= static_cast<uint64_t>(data[i]);
        hash *= 1099511628211ULL;
    }
    return hash;
}

} // namespace

extern "C" JNIEXPORT jlong JNICALL
Java_org_agenticai_zero_FastIntegrityBridge_nativeFastDigest64(
    JNIEnv* env,
    jobject /* thiz */,
    jbyteArray payload
) {
    if (payload == nullptr) {
        return 0L;
    }
    const jsize length = env->GetArrayLength(payload);
    if (length <= 0) {
        return 0L;
    }
    jbyte* raw = env->GetByteArrayElements(payload, nullptr);
    if (raw == nullptr) {
        return 0L;
    }
    const uint64_t digest = fast_digest_64(reinterpret_cast<const uint8_t*>(raw), length);
    env->ReleaseByteArrayElements(payload, raw, JNI_ABORT);
    return static_cast<jlong>(digest);
}
