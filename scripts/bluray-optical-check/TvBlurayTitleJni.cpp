// SPDX-License-Identifier: GPL-3.0-only
#include <array>
#include <cstdint>
#include <memory>
#include <new>

#include <jni.h>
extern "C" {
#include <bluray.h>
}

namespace {
constexpr int kContract = 0x05931401;
constexpr int kSector = 2048;
constexpr int kChunk = 64 * 1024;
constexpr int kPacket = 192;
constexpr int kOutput = kPacket * 128;
constexpr int kTracks = 9;
constexpr int kChapters = 128;

struct Bound {
    JNIEnv *env;
    jobject owner;
    jmethodID readSectors;
    jbyteArray input;
    uint64_t size;
    BLURAY *bd = nullptr;
    BLURAY_TITLE_INFO *title = nullptr;
    uint64_t length = 0;
    bool failed = false;
    ~Bound() {
        if (title) bd_free_title_info(title);
        if (bd) bd_close(bd);
        if (input) env->DeleteGlobalRef(input);
        if (owner) env->DeleteGlobalRef(owner);
    }
};

int blocks(void *opaque, void *out, int lba, int count) {
    auto &b = *static_cast<Bound *>(opaque);
    if (b.failed || !out || lba < 0 || count <= 0 || count > 512 ||
            static_cast<uint64_t>(lba) + static_cast<uint64_t>(count) > b.size / kSector) {
        b.failed = true;
        return -1;
    }
    int done = 0;
    while (done < count) {
        const int available = count - done;
        const jint bytes = (available > kChunk / kSector ? kChunk / kSector : available) * kSector;
        const jlong pos = (static_cast<jlong>(lba) + done) * kSector;
        const jint got = b.env->CallIntMethod(b.owner, b.readSectors, pos, b.input, bytes);
        if (b.env->ExceptionCheck()) {
            b.env->ExceptionClear();
            b.failed = true;
            return -1;
        }
        if (got != bytes) {
            b.failed = true;
            return -1;
        }
        b.env->GetByteArrayRegion(b.input, 0, bytes, static_cast<jbyte *>(out) + static_cast<size_t>(done) * kSector);
        if (b.env->ExceptionCheck()) {
            b.env->ExceptionClear();
            b.failed = true;
            return -1;
        }
        done += bytes / kSector;
    }
    return done;
}

bool canUse(const Bound *b, JNIEnv *env) {
    return b && b->env == env && !b->failed && b->title != nullptr;
}

bool readProfile(const Bound &b) {
    const auto &t = *b.title;
    if (!t.clips || !t.chapters || t.clip_count != 1 || t.angle_count != 1 ||
            t.chapter_count < 1 || t.chapter_count > kChapters || t.duration == 0 ||
            t.duration >= (UINT64_C(1) << 33)) return false;
    const auto &c = t.clips[0];
    if (c.still_mode != BLURAY_STILL_NONE || c.video_stream_count != 1 || !c.video_streams ||
            c.video_streams[0].coding_type != BLURAY_STREAM_TYPE_VIDEO_H264 ||
            !c.audio_streams || c.audio_stream_count < 1 || c.audio_stream_count + 1 > kTracks ||
            c.pg_stream_count || c.ig_stream_count || c.sec_audio_stream_count || c.sec_video_stream_count) return false;
    std::array<bool, 8192> seen{};
    auto validPid = [&seen](uint16_t p) {
        if (p < 0x20 || p >= 0x1fff || seen[p]) return false;
        seen[p] = true;
        return true;
    };
    if (!validPid(c.video_streams[0].pid) || c.video_streams[0].subpath_id != 0xff) return false;
    for (unsigned i = 0; i < c.audio_stream_count; ++i) {
        const auto &a = c.audio_streams[i];
        if (!validPid(a.pid) || a.subpath_id != 0xff || a.rate != BLURAY_AUDIO_RATE_48 ||
                a.coding_type != BLURAY_STREAM_TYPE_AUDIO_AC3) return false;
    }
    for (unsigned i = 0; i < t.chapter_count; ++i) {
        if (t.chapters[i].idx != i || t.chapters[i].clip_ref != 0 || t.chapters[i].start >= t.duration ||
                bd_chapter_pos(b.bd, i) < 0) return false;
    }
    return true;
}

jlong packedLanguage(const BLURAY_STREAM_INFO &t) {
    return t.lang[0] * 65536L + t.lang[1] * 256L + t.lang[2];
}
}

JNIEXPORT jint JNICALL Java_com_fingmi593_tv_TvBlurayTitle_nativeContract(JNIEnv *, jclass) {
    int major = 0, minor = 0, patch = 0;
    bd_get_version(&major, &minor, &patch);
    return major == 1 && minor == 4 && patch == 1 ? kContract : 0;
}

JNIEXPORT jlong JNICALL Java_com_fingmi593_tv_TvBlurayTitle_nativeOpen(JNIEnv *env, jobject owner, jlong bytes) {
    if (bytes < 257L * kSector || bytes % kSector || bytes / kSector > INT32_MAX) return 0;
    jclass cls = env->GetObjectClass(owner);
    if (!cls) return 0;
    jmethodID method = env->GetMethodID(cls, "readSectors", "(J[BI)I");
    env->DeleteLocalRef(cls);
    if (!method) return 0;
    auto b = std::unique_ptr<Bound>(new(std::nothrow) Bound{env, nullptr, method, nullptr,
                                                               static_cast<uint64_t>(bytes)});
    if (!b) return 0;
    const auto local = env->NewByteArray(kChunk);
    if (!local) return 0;
    b->input = static_cast<jbyteArray>(env->NewGlobalRef(local));
    env->DeleteLocalRef(local);
    if (!b->input) return 0;
    b->owner = env->NewGlobalRef(owner);
    if (!b->owner) return 0;
    b->bd = bd_init();
    if (!b->bd || !bd_open_stream(b->bd, b.get(), blocks) || b->failed) return 0;
    const auto *d = bd_get_disc_info(b->bd);
    if (!d || !d->bluray_detected || d->aacs_detected || d->bdplus_detected || d->bdj_detected ||
            d->libaacs_detected || d->libbdplus_detected || d->libjvm_detected ||
            d->num_hdmv_titles != 1 || d->num_bdj_titles != 0 || d->num_unsupported_titles != 0 ||
            bd_get_titles(b->bd, TITLES_RELEVANT, 0) != 1 || b->failed) return 0;
    b->title = bd_get_title_info(b->bd, 0, 0);
    if (!b->title || b->failed ||
            !bd_set_player_setting(b->bd, BLURAY_PLAYER_SETTING_UO_RESTRICTION_LEVEL,
                                   BLURAY_PLAYER_SETTING_UO_RESTRICTION_COMPLIANT) ||
            !bd_select_title(b->bd, 0) || b->failed || !readProfile(*b)) return 0;
    b->length = bd_get_title_size(b->bd);
    if (!b->length || b->length > b->size || b->length % kPacket) return 0;
    return reinterpret_cast<jlong>(b.release());
}

JNIEXPORT jlongArray JNICALL Java_com_fingmi593_tv_TvBlurayTitle_nativeInfo(
        JNIEnv *env, jclass, jlong pointer) {
    auto *b = reinterpret_cast<Bound *>(pointer);
    if (!canUse(b, env)) return nullptr;
    const auto &t = *b->title;
    const auto &c = t.clips[0];
    std::array<jlong, 5 + kTracks * 4 + kChapters * 2> a{};
    int i = 0;
    a[i++] = t.playlist;
    a[i++] = static_cast<jlong>(t.duration);
    a[i++] = static_cast<jlong>(b->length);
    a[i++] = 1 + c.audio_stream_count;
    a[i++] = t.chapter_count;
    auto track = [&a, &i](const BLURAY_STREAM_INFO &stream, bool video) {
        a[i++] = stream.pid;
        a[i++] = stream.coding_type;
        a[i++] = video;
        a[i++] = packedLanguage(stream);
    };
    track(c.video_streams[0], true);
    for (unsigned n = 0; n < c.audio_stream_count; ++n) track(c.audio_streams[n], false);
    for (unsigned n = 0; n < t.chapter_count; ++n) {
        a[i++] = static_cast<jlong>(t.chapters[n].start);
        a[i++] = bd_chapter_pos(b->bd, n);
    }
    jlongArray output = env->NewLongArray(i);
    if (output) env->SetLongArrayRegion(output, 0, i, a.data());
    return output;
}

JNIEXPORT jlong JNICALL Java_com_fingmi593_tv_TvBlurayTitle_nativeSeek(
        JNIEnv *env, jclass, jlong pointer, jint chapter) {
    auto *b = reinterpret_cast<Bound *>(pointer);
    if (!canUse(b, env) || chapter < 0 || static_cast<unsigned>(chapter) >= b->title->chapter_count) return -1;
    const int64_t mark = bd_chapter_pos(b->bd, chapter);
    if (mark < 0 || static_cast<uint64_t>(mark) >= b->length ||
            bd_seek_chapter(b->bd, chapter) != mark || b->failed) return -1;
    return mark;
}

JNIEXPORT jint JNICALL Java_com_fingmi593_tv_TvBlurayTitle_nativeRead(
        JNIEnv *env, jclass, jlong pointer, jbyteArray output, jint count, jlongArray positions) {
    auto *b = reinterpret_cast<Bound *>(pointer);
    if (!canUse(b, env) || !output || !positions || count < kPacket || count > kOutput || count % kPacket ||
            env->GetArrayLength(output) < count || env->GetArrayLength(positions) != 2) return -1;
    std::array<uint8_t, kOutput> buffer{};
    const int n = bd_read(b->bd, buffer.data(), count);
    const uint64_t after = bd_tell(b->bd);
    if (b->failed || n < 0 || n > count || n % kPacket || after > b->length ||
            after < static_cast<uint64_t>(n) || (!n && after != b->length)) return -1;
    // No partial/unconfirmed bytes reach caller output. The native first range can include tables before the mark.
    const jlong range[] = {static_cast<jlong>(after - n), static_cast<jlong>(after)};
    env->SetLongArrayRegion(positions, 0, 2, range);
    if (env->ExceptionCheck()) return -1;
    if (n) env->SetByteArrayRegion(output, 0, n, reinterpret_cast<const jbyte *>(buffer.data()));
    return env->ExceptionCheck() ? -1 : n;
}

JNIEXPORT void JNICALL Java_com_fingmi593_tv_TvBlurayTitle_nativeClose(JNIEnv *env, jclass, jlong pointer) {
    auto *b = reinterpret_cast<Bound *>(pointer);
    if (b && b->env == env) delete b;
}
