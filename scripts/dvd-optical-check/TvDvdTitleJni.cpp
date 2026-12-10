// SPDX-License-Identifier: GPL-3.0-only
#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <new>

#include <jni.h>
extern "C" {
#include <dvdnav/dvdnav.h>
}

namespace {
constexpr int kContract = 0x05930703;
constexpr int kSector = 2048;
constexpr int kChunk = 64 * 1024;

struct Title {
    JNIEnv *env;
    jobject owner;
    jmethodID readAt;
    jbyteArray input;
    uint64_t size;
    int requestedTitle;
    int requestedChapter;
    uint64_t position = 0;
    int64_t navSequence = 0;
    dvdnav_t *nav = nullptr;
    bool failed = false;
    bool produced = false;
    bool stopped = false;
    dvdnav_stream_cb callbacks{};

    ~Title() {
        if (nav) dvdnav_close(nav);
        if (input) env->DeleteGlobalRef(input);
        if (owner) env->DeleteGlobalRef(owner);
    }
};

void quiet(void *, dvdnav_logger_level_t, const char *, va_list) {}

int seek(void *p, uint64_t offset) {
    auto &t = *static_cast<Title *>(p);
    if (t.failed || offset > t.size) return -1;
    t.position = offset;
    return 0; // The pinned file_seek contract is status, not offset.
}

int read(void *p, void *destination, int asked) {
    auto &t = *static_cast<Title *>(p);
    if (t.failed || !destination || asked <= 0) return -1;
    if (t.position == t.size) return 0;
    const auto bounded = static_cast<uint64_t>(asked < kChunk ? asked : kChunk);
    const auto remaining = t.size - t.position;
    const auto count = static_cast<jint>(bounded < remaining ? bounded : remaining);
    jint n = t.env->CallIntMethod(t.owner, t.readAt, static_cast<jlong>(t.position), t.input, count);
    if (t.env->ExceptionCheck()) {
        t.env->ExceptionClear(); // never relay request data, Java sends a generic error
        t.failed = true;
        return -1;
    }
    if (n != count) {
        t.failed = true;
        return -1;
    }
    t.env->GetByteArrayRegion(t.input, 0, n, static_cast<jbyte *>(destination));
    if (t.env->ExceptionCheck()) {
        t.env->ExceptionClear();
        t.failed = true;
        return -1;
    }
    t.position += static_cast<uint64_t>(n);
    return n;
}

// Deliberately narrow DVD MPEG-2 pack profile. Inspect only real start lengths, not byte
// signatures inside the payload. Even with no crypto compiled, flagged PES bytes must
// never escape as if this were clear media. This is not a general disc classifier.
bool clearProgramPack(const std::array<uint8_t, kSector> &b) {
    if (b[0] || b[1] || b[2] != 1 || b[3] != 0xba || (b[4] & 0xc0) != 0x40) return false;
    size_t i = 14 + (b[13] & 7);
    bool media = false;
    while (i < b.size()) {
        if (b.size() - i < 6 || b[i] || b[i + 1] || b[i + 2] != 1) return false;
        const int id = b[i + 3];
        const size_t length = static_cast<size_t>(b[i + 4]) * 256 + b[i + 5];
        const size_t end = i + 6 + length;
        if (!length || end > b.size()) return false;
        if (id == 0xbd || (id >= 0xc0 && id <= 0xef)) {
            if (length < 3 || (b[i + 6] & 0xf0) != 0x80 ||
                    static_cast<size_t>(3 + b[i + 8]) > length) return false;
            media = true;
        } else if (id != 0xbb && id != 0xbc && id != 0xbe && id != 0xbf) {
            return false;
        }
        i = end;
    }
    return media;
}
}

JNIEXPORT jint JNICALL Java_com_fingmi593_tv_TvDvdTitle_nativeContract(JNIEnv *, jclass) {
    return kContract;
}

JNIEXPORT jlong JNICALL Java_com_fingmi593_tv_TvDvdTitle_nativeOpen(
        JNIEnv *env, jobject owner, jlong size, jint requestedTitle, jint chapter) {
    if (size < 257L * kSector || size % kSector || size / kSector > INT32_MAX ||
            requestedTitle < 1 || chapter < 1) return 0;
    jclass cls = env->GetObjectClass(owner);
    if (!cls) return 0;
    jmethodID readAt = env->GetMethodID(cls, "readAt", "(J[BI)I");
    env->DeleteLocalRef(cls);
    if (!readAt) return 0;
    jbyteArray local = env->NewByteArray(kChunk);
    if (!local) return 0;
    auto t = std::unique_ptr<Title>(new (std::nothrow) Title{env, nullptr, readAt, nullptr,
            static_cast<uint64_t>(size), requestedTitle, chapter});
    if (!t) return 0;
    t->input = static_cast<jbyteArray>(env->NewGlobalRef(local));
    env->DeleteLocalRef(local);
    if (!t->input) return 0;
    t->owner = env->NewGlobalRef(owner);
    if (!t->owner) return 0;
    t->callbacks.pf_seek = seek;
    t->callbacks.pf_read = read;
    const dvdnav_logger_cb logger{quiet};
    int32_t chapters = 0;
    if (dvdnav_open_stream2(&t->nav, t.get(), &logger, &t->callbacks) != DVDNAV_STATUS_OK ||
            t->failed || dvdnav_set_readahead_flag(t->nav, 0) != DVDNAV_STATUS_OK ||
            dvdnav_get_number_of_parts(t->nav, requestedTitle, &chapters) != DVDNAV_STATUS_OK ||
            chapter > chapters || dvdnav_part_play(t->nav, requestedTitle, chapter) != DVDNAV_STATUS_OK ||
            t->failed) return 0;
    return reinterpret_cast<jlong>(t.release());
}

JNIEXPORT jint JNICALL Java_com_fingmi593_tv_TvDvdTitle_nativeSeek(
        JNIEnv *env, jclass, jlong pointer, jint chapter) {
    auto *t = reinterpret_cast<Title *>(pointer);
    if (!t || t->env != env || t->failed || t->stopped || chapter < 1) return -1;
    int32_t count = 0;
    if (dvdnav_get_number_of_parts(t->nav, t->requestedTitle, &count) != DVDNAV_STATUS_OK || t->failed) return -1;
    if (chapter > count) return 0;
    if (dvdnav_part_play(t->nav, t->requestedTitle, chapter) != DVDNAV_STATUS_OK || t->failed) {
        t->failed = true;
        return -1;
    }
    t->requestedChapter = chapter;
    t->navSequence = 0; // The next chapter must present a new actual NAV, not the old PCI.
    t->produced = false;
    return 1;
}

JNIEXPORT jint JNICALL Java_com_fingmi593_tv_TvDvdTitle_nativeNext(
        JNIEnv *env, jclass, jlong pointer, jbyteArray output, jlongArray timing) {
    auto *t = reinterpret_cast<Title *>(pointer);
    if (!t || t->env != env || !output || env->GetArrayLength(output) < kSector || t->failed) return -1;
    if (t->stopped) return 0;
    alignas(std::max_align_t) std::array<uint8_t, kSector> buffer{};
    // Navigation transitions do not count as media. Guard looping event-only titles.
    for (int i = 0; i < 128; ++i) {
        int32_t event = -1, length = 0;
        if (dvdnav_get_next_block(t->nav, buffer.data(), &event, &length) != DVDNAV_STATUS_OK || t->failed) break;
        if (event == DVDNAV_STOP && t->produced) {
            t->stopped = true;
            return 0;
        }
        if (event == DVDNAV_BLOCK_OK) {
            int32_t title = 0, chapter = 0;
            if (length != kSector || dvdnav_is_domain_vts(t->nav) != 1 ||
                    dvdnav_current_title_info(t->nav, &title, &chapter) != DVDNAV_STATUS_OK ||
                    title != t->requestedTitle || chapter < 1 || !clearProgramPack(buffer)) break;
            if (timing) {
                const auto *pci = dvdnav_get_current_nav_pci(t->nav);
                const jlong elapsed = dvdnav_get_current_time(t->nav);
                if (!pci || (!t->produced && chapter != t->requestedChapter) ||
                        t->navSequence < 1 || elapsed < 0 || env->GetArrayLength(timing) != 6 ||
                        pci->pci_gi.vobu_e_ptm <= pci->pci_gi.vobu_s_ptm) break;
                const jlong meta[] = {chapter, t->navSequence, pci->pci_gi.vobu_s_ptm,
                    pci->pci_gi.vobu_e_ptm, elapsed, pci->pci_gi.nv_pck_lbn};
                env->SetLongArrayRegion(timing, 0, 6, meta);
                if (env->ExceptionCheck()) break;
            }
            env->SetByteArrayRegion(output, 0, length, reinterpret_cast<const jbyte *>(buffer.data()));
            if (env->ExceptionCheck()) break;
            t->produced = true;
            return length;
        }
        if (event == DVDNAV_HIGHLIGHT || event == DVDNAV_NAV_PACKET) {
            // The VM emits an initial highlight even on buttonless titles.
            // Only actual NAV metadata, not the advisory highlight number, can clear it.
            const auto *pci = dvdnav_get_current_nav_pci(t->nav);
            if (!pci || dvdnav_is_domain_vts(t->nav) != 1 ||
                    (pci->hli.hl_gi.hli_ss & 3) != 0 || (pci->hli.hl_gi.btn_ns & 63) != 0) break;
            if (event == DVDNAV_NAV_PACKET) {
                if (length != kSector || t->navSequence == INT64_MAX) break;
                ++t->navSequence;
            }
        }
        // Menus, waits and still frames need real UI/navigation acknowledgement.
        switch (event) {
            case DVDNAV_NOP: case DVDNAV_SPU_STREAM_CHANGE: case DVDNAV_AUDIO_STREAM_CHANGE:
            case DVDNAV_VTS_CHANGE: case DVDNAV_CELL_CHANGE: case DVDNAV_NAV_PACKET:
            case DVDNAV_HIGHLIGHT: case DVDNAV_SPU_CLUT_CHANGE:
                continue;
            case DVDNAV_HOP_CHANNEL:
                if (!t->produced) continue;
                break;
            default:
                break;
        }
        break;
    }
    t->failed = true;
    return -1;
}

JNIEXPORT void JNICALL Java_com_fingmi593_tv_TvDvdTitle_nativeClose(JNIEnv *env, jclass, jlong pointer) {
    auto *t = reinterpret_cast<Title *>(pointer);
    if (t && t->env == env) delete t;
}
