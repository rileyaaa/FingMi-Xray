#include "MpvPcmReaderLease.h"
#include <jni.h>

namespace fingmi593 {
PcmReaderTable &pcmReaderTable() {
    static PcmReaderTable table;
    return table;
}
} // namespace fingmi593

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReader_nRead(JNIEnv *env, jclass, jlong id) {
    using namespace fingmi593;
    auto lease = id > 0 ? pcmReaderTable().find(static_cast<uint64_t>(id)) : nullptr;
    if (!lease) return nullptr;
    mpv_fingmi593_pcm_packet packet;
    if (!lease->read(packet)) return nullptr;

    std::array<jbyte,63> header{};
    size_t offset = 0;
    auto write = [&](uint64_t value, unsigned width) {
        while (width) header[offset++] = static_cast<jbyte>(value >> (--width * 8));
    };
    write(1, 1);
    write(lease->scope.media, 8);
    write(packet.playlist_entry, 8);
    write(lease->scope.seek, 8);
    write(packet.audio_track, 4);
    write(packet.epoch, 4);
    write(packet.format, 1);
    write(packet.channels, 1);
    write(packet.rate, 4);
    write(packet.frames, 4);
    write(packet.start_us, 8);
    write(packet.end_us, 8);
    write(packet.bytes, 4);
    if (offset != header.size() || !lease->current()) return nullptr;
    jbyteArray copy = env->NewByteArray(static_cast<jsize>(offset + packet.bytes));
    if (!copy) return nullptr;
    env->SetByteArrayRegion(copy, 0, static_cast<jsize>(offset), header.data());
    if (env->ExceptionCheck()) return nullptr;
    env->SetByteArrayRegion(copy, static_cast<jsize>(offset), static_cast<jsize>(packet.bytes),
                           reinterpret_cast<const jbyte *>(packet.data));
    return !env->ExceptionCheck() && lease->current() ? copy : nullptr;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReader_nIsCurrent(JNIEnv *, jclass, jlong id) {
    auto lease = id > 0 ? fingmi593::pcmReaderTable().find(static_cast<uint64_t>(id)) : nullptr;
    return lease && lease->current();
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReader_nMayPoll(JNIEnv *, jclass, jlong id) {
    // Retry on a busy registry rather than disrupting an existing lease.
    // nRead and nIsCurrent still decline an unverified read or publication.
    bool contended = false;
    auto lease = id > 0 ? fingmi593::pcmReaderTable().find(static_cast<uint64_t>(id), &contended) : nullptr;
    return contended || (lease && lease->current());
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReader_nBeginDrain(JNIEnv *, jclass, jlong id) {
    auto lease = id > 0 ? fingmi593::pcmReaderTable().find(static_cast<uint64_t>(id)) : nullptr;
    return lease && lease->beginDrain();
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReader_nTailCurrent(JNIEnv *, jclass, jlong id) {
    auto lease = id > 0 ? fingmi593::pcmReaderTable().findForTailPublication(static_cast<uint64_t>(id)) : nullptr;
    return lease && lease->tailCurrent();
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReader_nDrained(JNIEnv *, jclass, jlong id) {
    auto lease = id > 0 ? fingmi593::pcmReaderTable().find(static_cast<uint64_t>(id)) : nullptr;
    return lease && lease->drained();
}

extern "C" JNIEXPORT void JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReader_nClose(JNIEnv *, jclass, jlong id) {
    if (id > 0) fingmi593::pcmReaderTable().close(static_cast<uint64_t>(id));
}
