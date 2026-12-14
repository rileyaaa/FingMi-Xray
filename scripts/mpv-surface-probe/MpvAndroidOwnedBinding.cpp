#include "MpvAndroidOwnedBinding.h"
#include "MpvProgressiveStream.h"
#include "MpvOwnedEventReceipt.h"
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
#include "MpvOwnedAudioReceipt.h"
#endif

#if defined(FM593_OPEN_SESSION)
#include "MpvTrackCatalog.h"
#endif
#include <cmath>
#include <cstdio>

#include <memory>
#include <string>
#include <string_view>

// Production inputs must contain the pinned restrictive policy. This weak
// import also lets the established progressive-only host test use unpatched mpv.
extern "C" __attribute__((weak)) unsigned mpv_fingmi593_owned_segment_policy(void);

struct fm593_mpv_owned {
    fm593_stream::Registration streams;
    fm593_stream::EventReceipt events;
    mpv_handle *handle = nullptr;
    uint64_t last_request = 0;
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
    fm593_audio::ReplyIds replyIds;
    std::unique_ptr<fm593_audio::Owner> audio;
    bool audioClosed = false;
    uint64_t fenceTicket = 0, fenceRequest = 0;
    bool fenceStopped = false;

    // Internal integration seam only; the current Java bridge still has no audio JNI entry.
    std::pair<fm593_audio::State,uint64_t> request_audio(
            uint64_t media, int64_t entry, bool enable,
            std::chrono::milliseconds budget=std::chrono::milliseconds(1500)) {
        if (!audio || audioClosed || media != last_request || entry <= 0 || events.ready(media) != entry)
            return {fm593_audio::State::Stale,0};
        const auto lease=audio->lease();
        if (lease.entry != entry) return {fm593_audio::State::Stale,0};
        return audio->begin(lease,enable,budget);
    }


#endif

    ~fm593_mpv_owned() {
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
        audio.reset();
#endif
        streams.revoke();
        if (handle) mpv_terminate_destroy(handle);
    }
};

extern "C" uint32_t fm593_mpv_owned_contract() noexcept {
    // Binding's current event/promotion schema + libmpv ABI generation.
    const auto api = mpv_client_api_version();
    return (api >> 16) == (MPV_CLIENT_API_VERSION >> 16) && api >= MPV_MAKE_VERSION(1, 106)
            ? 0x05930004U : 0;
}

extern "C" fm593_mpv_owned *fm593_mpv_adopt_owned(mpv_handle *initialized) noexcept {
    if (!initialized || !fm593_mpv_owned_contract()) return nullptr;
    try {
        auto owned = std::make_unique<fm593_mpv_owned>();
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
        // Allocate/observe before transferring any resources. A failed proof-build
        // adoption must leave the original owner responsible for termination.
        owned->audio = std::make_unique<fm593_audio::Owner>(
                initialized, reinterpret_cast<uintptr_t>(initialized), owned->replyIds);
#endif
        if (owned->streams.bind(initialized) < 0) return nullptr;
#ifdef FM593_OPEN_SESSION
        // Dirty notifications only. Read the list again under the current entry receipt.
        if (mpv_observe_property(initialized, fingmi593::MpvTrackCatalog::kObserveTracks,
                                 "track-list", MPV_FORMAT_NONE) < 0) return nullptr;
#endif
        owned->handle = initialized;
        return owned.release();
    } catch (...) {
        return nullptr;
    }
}

static int submit_load(fm593_mpv_owned &owned, std::string &uri, uint64_t request_id,
                       int64_t start_ms = -1) noexcept {
    owned.last_request = request_id;
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
    // Any new native submission consumes the previous generation's authority.
    owned.fenceTicket = owned.fenceRequest = 0;
    owned.fenceStopped = false;
#endif
    // Node command returns the actual accepted playlist_entry_id from loadfile.
    char name[] = "loadfile", mode[] = "replace";
    mpv_node args[5]{};
    args[0].format = args[1].format = args[2].format = MPV_FORMAT_STRING;
    args[0].u.string = name;
    args[1].u.string = uri.data();
    args[2].u.string = mode;
    // mpv 0.41: -1 is the unused insertion index for replace; the fourth argument
    // is a file-local options map. Never change the global position or seek the prior entry.
    char key[] = "start", seconds[64]{};
    char *keys[] = {key};
    mpv_node setting{};
    mpv_node_list options{1, &setting, keys};
    int count = 3;
    if (start_ms >= 0) {
        std::snprintf(seconds, sizeof seconds, "%lld.%03lld", static_cast<long long>(start_ms / 1000),
                      static_cast<long long>(start_ms % 1000));
        setting.format = MPV_FORMAT_STRING;
        setting.u.string = seconds;
        args[3].format = MPV_FORMAT_INT64;
        args[3].u.int64 = -1;
        args[4].format = MPV_FORMAT_NODE_MAP;
        args[4].u.list = &options;
        count = 5;
    }
    mpv_node_list list{count, args, nullptr};
    mpv_node command{};
    command.format = MPV_FORMAT_NODE_ARRAY;
    command.u.list = &list;
    owned.events.submitted(request_id);
    const int result = mpv_command_node_async(owned.handle, request_id, &command);
    if (result < 0) {
        owned.events.retired();
        owned.streams.revoke();
    }
    return result;
}

static int load_owned(fm593_mpv_owned *owned, JNIEnv *env, jobject source,
                      const char *token, size_t token_size, uint64_t request_id, int64_t start_ms) noexcept {
    if (!owned || !env || !source || !token || token_size != 32 || request_id <= owned->last_request)
        return MPV_ERROR_INVALID_PARAMETER;
    if (!owned->events.usable()) return MPV_ERROR_UNINITIALIZED;
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
    if (request_id >= fm593_audio::privateBit) return MPV_ERROR_INVALID_PARAMETER;
    if (owned->audioClosed) return MPV_ERROR_UNINITIALIZED;
    if (owned->audio && owned->audio->blocksReplacement()) return MPV_ERROR_COMMAND;
#endif
    try {
        std::string_view capability(token, token_size);
        if (!fm593_stream::valid_token(capability)) return MPV_ERROR_INVALID_PARAMETER;
        std::string uri(fm593_stream::prefix);
        uri.append(capability);
        auto input = fm593_stream::Source::create(env, source);
        if (!input || !owned->streams.stage(std::string(capability), std::move(input)))
            return MPV_ERROR_INVALID_PARAMETER;
        return submit_load(*owned, uri, request_id, start_ms);
    } catch (...) {
        return MPV_ERROR_LOADING_FAILED;
    }
}

extern "C" int fm593_mpv_load_owned(fm593_mpv_owned *owned, JNIEnv *env, jobject source,
                                   const char *token, size_t token_size, uint64_t request_id) noexcept {
    return load_owned(owned, env, source, token, token_size, request_id, -1);
}

int fm593_mpv_load_owned_at(fm593_mpv_owned *owned, JNIEnv *env, jobject source, const char *token,
                           size_t token_size, uint64_t request_id, int64_t start_ms) noexcept {
    if (start_ms < 0 || start_ms > (1LL << 42) - 1) return MPV_ERROR_INVALID_PARAMETER;
    // Feature gate only for the pinned 0.41 client-API generation or a compatible upgrade.
    if (!fm593_mpv_owned_contract() || mpv_client_api_version() < MPV_MAKE_VERSION(2, 5))
        return fm593_start_unavailable;
    return load_owned(owned, env, source, token, token_size, request_id, start_ms);
}

static int load_edl_owned(
        fm593_mpv_owned *owned, JNIEnv *env, const fm593_mpv_owned_segment *parts, size_t count,
        uint64_t request_id, int64_t start_ms) noexcept {
    if (!owned || !env || !parts || count < 2 || count > fm593_stream::Registration::max_entries ||
            request_id <= owned->last_request)
        return MPV_ERROR_INVALID_PARAMETER;
    if (!owned->events.usable()) return MPV_ERROR_UNINITIALIZED;
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
    if (request_id >= fm593_audio::privateBit) return MPV_ERROR_INVALID_PARAMETER;
    if (owned->audioClosed) return MPV_ERROR_UNINITIALIZED;
    if (owned->audio && owned->audio->blocksReplacement()) return MPV_ERROR_COMMAND;
#endif

    if (!mpv_fingmi593_owned_segment_policy ||
            mpv_fingmi593_owned_segment_policy() != 0x05930001U)
        return start_ms >= 0 ? fm593_start_unavailable : MPV_ERROR_UNSUPPORTED;

    // An intentionally tight finite representation; coordinates remain whole
    // milliseconds even when converted to libmpv's double timeline in seconds.
    constexpr int64_t max_total_ms = (int64_t{1} << 42) - 1;
    int64_t total = 0;
    for (size_t i = 0; i < count; i++) {
        const auto &part = parts[i];
        if (!part.source || !part.token || !fm593_stream::valid_token(std::string_view(part.token, 32)) ||
                part.duration_ms <= 0 || part.duration_ms > max_total_ms - total)
            return MPV_ERROR_INVALID_PARAMETER;
        total += part.duration_ms;
        for (size_t j = 0; j < i; j++)
            if (std::string_view(parts[j].token, 32) == std::string_view(part.token, 32) ||
                    env->IsSameObject(parts[j].source, part.source))
                return MPV_ERROR_INVALID_PARAMETER;
    }
    // Reject before acquiring any source or replacing the current generation.
    if (start_ms >= total) return MPV_ERROR_INVALID_PARAMETER;
    struct Prepared {
        std::vector<fm593_stream::Registration::Entry> entries;
        ~Prepared() {
            // Owned only if a Java source granted its one-shot claim. No provider
            // was opened; never cancel an already occupied input or previous EDL.
            for (auto &entry : entries) if (entry.input) entry.input->cancel();
        }
    } prepared;
    try {
        // edl:// has filesystem origin and correctly refuses callback streams.
        // This generated, in-memory EDL has no uncontrolled content or nested
        // locators; each owned child also refuses its own external references.
        // Do not turn on load-unsafe-playlists, even for this request.
        std::string edl("memory://# mpv EDL v0\n");
        prepared.entries.reserve(count);
        for (size_t i = 0; i < count; i++) {
            const auto &part = parts[i];
            std::string token(part.token, 32);
            const auto ms = std::to_string(1000 + part.duration_ms % 1000);
            // The quote-length grammar is documented by the pinned upstream.
            // Omit start to use each source's own first timestamp. All sources
            // open eagerly so a missing part cannot pass FILE_LOADED up front.
            if (i) edl.push_back(';');
            edl += "file=%" + std::to_string(fm593_stream::prefix.size() + token.size()) + "%";
            edl.append(fm593_stream::prefix).append(token)
                .append(",length=").append(std::to_string(part.duration_ms / 1000))
                .append(".").append(ms, 1, 3);
            auto source = fm593_stream::Source::create(env, part.source);
            if (!source) return MPV_ERROR_INVALID_PARAMETER;
            prepared.entries.push_back({std::move(token), std::move(source)});
        }
        if (!owned->streams.stage_all(prepared.entries)) return MPV_ERROR_INVALID_PARAMETER;
        return submit_load(*owned, edl, request_id, start_ms);
    } catch (...) {
        return MPV_ERROR_LOADING_FAILED;
    }
}

extern "C" int fm593_mpv_load_edl_owned(
        fm593_mpv_owned *owned, JNIEnv *env, const fm593_mpv_owned_segment *parts, size_t count,
        uint64_t request_id) noexcept {
    return load_edl_owned(owned, env, parts, count, request_id, -1);
}

int fm593_mpv_load_edl_owned_at(
        fm593_mpv_owned *owned, JNIEnv *env, const fm593_mpv_owned_segment *parts, size_t count,
        uint64_t request_id, int64_t start_ms) noexcept {
    if (start_ms < 0 || start_ms > (int64_t{1} << 42) - 1) return MPV_ERROR_INVALID_PARAMETER;
    if (!fm593_mpv_owned_contract() || mpv_client_api_version() < MPV_MAKE_VERSION(2, 5))
        return fm593_start_unavailable;
    return load_edl_owned(owned, env, parts, count, request_id, start_ms);
}

#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
int64_t fm593_mpv_begin_resume_fence(fm593_mpv_owned *owned, uint64_t request, int64_t entry) noexcept {
    if (!owned || !request || request != owned->last_request || entry <= 0 ||
            owned->events.ready(request) != entry) return -1; // Stale
    if (owned->audioClosed || !owned->events.usable()) return -3; // Failed, not unsupported
    if (!owned->audio) return 0; // Optional dispatcher is not installed
    if (owned->fenceTicket) return -2; // Already waiting/observed on this owner
    if (owned->audio->lease().entry != entry) return -1;
    try {
        if (owned->audio->prepareReplace() < 0) return -3;
        owned->fenceRequest = request;
        // Map the private negative/high-bit namespace to a positive opaque Java ticket.
        owned->fenceTicket = owned->audio->currentFence() & (fm593_audio::privateBit - 1);
        return static_cast<int64_t>(owned->fenceTicket);
    } catch (...) {
        owned->audioClosed = true;
        return -3;
    }
}

fm593_resume_fence_status fm593_mpv_read_resume_fence(fm593_mpv_owned *owned, uint64_t ticket) noexcept {
    using Result = fm593_resume_fence_status;
    using Native = fm593_audio::Owner::FenceStatus;
    if (!owned || !ticket || ticket != owned->fenceTicket) return Result::stale;
    if (owned->fenceStopped) return Result::stopped;
    if (owned->fenceRequest != owned->last_request) return Result::stale;
    if (!owned->audio || owned->audioClosed || !owned->events.usable()) return Result::failed;
    switch (owned->audio->checkFence(ticket | fm593_audio::privateBit)) {
        case Native::Stale: return Result::stale;
        case Native::Waiting: return Result::pending;
        case Native::Ready: return Result::ready;
        case Native::TimedOut: return Result::timed_out;
        case Native::Failed: return Result::failed;
    }
    return Result::failed;
}

#endif

extern "C" int fm593_mpv_stop_owned(fm593_mpv_owned *owned, uint64_t request_id) noexcept {
    if (!owned || request_id <= owned->last_request) return MPV_ERROR_INVALID_PARAMETER;
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
    if (request_id >= fm593_audio::privateBit) return MPV_ERROR_INVALID_PARAMETER;
#endif
    owned->last_request = request_id;
    owned->events.retired();
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
    if (owned->fenceTicket) owned->fenceStopped = true;
    if (owned->audio) {
        try { owned->audio->invalidate(owned->fenceStopped); }
        catch (...) { owned->audio.reset(); owned->audioClosed=true; }
    }
#endif
    owned->streams.revoke();
    const char *command[] = {"stop", nullptr};
    return mpv_command_async(owned->handle, request_id, command);
}

extern "C" const mpv_event *fm593_mpv_wait_owned(fm593_mpv_owned *owned, double seconds) noexcept {
    if (!owned || !std::isfinite(seconds) || seconds < 0 || seconds > 0.1) return nullptr;
    const auto *event = mpv_wait_event(owned->handle, seconds);
    if (event) {
        const auto pending = owned->events.active_request();
        owned->events.consume(*event);
        if (!owned->events.usable() || (pending && !owned->events.active_request())) owned->streams.revoke();
#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
        if (owned->audio) {
            try {
                owned->audio->consume(*event);
                if (!owned->events.usable()) owned->audio->invalidate(true);
                else if (event->event_id == MPV_EVENT_NONE) owned->audio->tick();
            } catch (...) {
                owned->audio.reset();
                owned->audioClosed=true;
            }
        }
#endif
    }
    return event;
}

extern "C" int64_t fm593_mpv_ready_owned(fm593_mpv_owned *owned, uint64_t request_id) noexcept {
    return owned ? owned->events.ready(request_id) : 0;
}

namespace {

constexpr int64_t subtitle_offset_max_ms = 300000;
constexpr char primary_delay[] = "file-local-options/sub-delay";
constexpr char secondary_delay[] = "file-local-options/secondary-sub-delay";
constexpr char primary_visibility[] = "file-local-options/sub-visibility";
constexpr char secondary_visibility[] = "file-local-options/secondary-sub-visibility";

bool playback_current(fm593_mpv_owned *own, uint64_t request, int64_t entry) noexcept {
    if (!own || entry <= 0 || own->events.ready(request) != entry) return false;
    // Read actual native playback position, not just the most recently dispatched
    // event. On this one-source player no second controller may advance the playlist.
    int64_t index = -1, actual = 0;
    if (mpv_get_property(own->handle, "playlist-playing-pos", MPV_FORMAT_INT64, &index) < 0 || index < 0)
        return false;
    char property[64];
    const int len = std::snprintf(property, sizeof property, "playlist/%lld/id", static_cast<long long>(index));
    return len > 0 && static_cast<size_t>(len) < sizeof property &&
            mpv_get_property(own->handle, property, MPV_FORMAT_INT64, &actual) >= 0 && entry == actual;
}

bool subtitle_offset_valid(int64_t ms) noexcept {
    return ms >= -subtitle_offset_max_ms && ms <= subtitle_offset_max_ms;
}

struct NativeSubtitleOptions {
    double main_delay, second_delay;
    int main_visible, second_visible;
    bool read(mpv_handle *p) noexcept {
        return mpv_get_property(p, primary_delay, MPV_FORMAT_DOUBLE, &main_delay) >= 0 &&
                mpv_get_property(p, secondary_delay, MPV_FORMAT_DOUBLE, &second_delay) >= 0 &&
                mpv_get_property(p, primary_visibility, MPV_FORMAT_FLAG, &main_visible) >= 0 &&
                mpv_get_property(p, secondary_visibility, MPV_FORMAT_FLAG, &second_visible) >= 0 &&
                std::isfinite(main_delay) && std::isfinite(second_delay) &&
                std::abs(main_delay) <= subtitle_offset_max_ms / 1000.0 &&
                std::abs(second_delay) <= subtitle_offset_max_ms / 1000.0;
    }
};

} // namespace

extern "C" bool fm593_mpv_get_subtitle_presentation(
        fm593_mpv_owned *owned, uint64_t request, int64_t entry, fm593_mpv_subtitle_presentation *out) noexcept {
    NativeSubtitleOptions raw{};
    if (!out || !playback_current(owned, request, entry) || !raw.read(owned->handle) ||
            !playback_current(owned, request, entry))
        return false;
    *out = {std::llround(raw.main_delay * 1000.0), std::llround(raw.second_delay * 1000.0),
            raw.main_visible != 0, raw.second_visible != 0};
    return true;
}

extern "C" bool fm593_mpv_set_subtitle_presentation(
        fm593_mpv_owned *owned, uint64_t request, int64_t entry,
        const fm593_mpv_subtitle_presentation *value) noexcept {
    if (!value || !subtitle_offset_valid(value->primary_ms) || !subtitle_offset_valid(value->secondary_ms) ||
            !playback_current(owned, request, entry))
        return false;
    NativeSubtitleOptions before{};
    if (!before.read(owned->handle)) return false;
    NativeSubtitleOptions desired{value->primary_ms / 1000.0, value->secondary_ms / 1000.0,
                                  value->primary_visible, value->secondary_visible};
    struct Change { const char *property; mpv_format format; void *next; void *previous; };
    const Change options[] = {
        {primary_delay, MPV_FORMAT_DOUBLE, &desired.main_delay, &before.main_delay},
        {secondary_delay, MPV_FORMAT_DOUBLE, &desired.second_delay, &before.second_delay},
        {primary_visibility, MPV_FORMAT_FLAG, &desired.main_visible, &before.main_visible},
        {secondary_visibility, MPV_FORMAT_FLAG, &desired.second_visible, &before.second_visible},
    };
    size_t count = 0;
    for (const auto &option : options) {
        if (!playback_current(owned, request, entry)) break;
        if (mpv_set_property(owned->handle, option.property, option.format, option.next) < 0) break;
        ++count;
    }
    if (count == std::size(options) && playback_current(owned, request, entry)) return true;
    // Do not claim an applied value or write rollback into a replacement entry.
    // mpv owns restoration when this file retires. Roll back any partial update
    // best-effort only while the same file is still alive.
    while (count > 0 && playback_current(owned, request, entry)) {
        const auto &option = options[--count];
        (void)mpv_set_property(owned->handle, option.property, option.format, option.previous);
    }
    return false;
}

extern "C" void fm593_mpv_terminate_owned(fm593_mpv_owned *owned) noexcept {
    delete owned;
}

#ifdef FM593_OPEN_SESSION
namespace {
constexpr int64_t max_ms = (1LL << 42) - 1;
int64_t read_time(mpv_handle *handle, const char *key) noexcept {
    double value = 0;
    if (mpv_get_property(handle, key, MPV_FORMAT_DOUBLE, &value) < 0 ||
            !std::isfinite(value) || value < 0 || value > max_ms / 1000.0) return -1;
    return std::llround(value * 1000.0);
}
}

bool fm593_clock_read(fm593_mpv_owned *own, uint64_t request, int64_t entry, fm593_clock &clock) noexcept {
    if (!playback_current(own, request, entry)) return false;
    int pause = 0, seekable = 0;
    clock.position_ms = read_time(own->handle, "time-pos");
    clock.duration_ms = read_time(own->handle, "duration");
    if (clock.position_ms < 0 || mpv_get_property(own->handle, "pause", MPV_FORMAT_FLAG, &pause) < 0 ||
            mpv_get_property(own->handle, "seekable", MPV_FORMAT_FLAG, &seekable) < 0) return false;
    if (mpv_get_property(own->handle, "speed", MPV_FORMAT_DOUBLE, &clock.speed) < 0 ||
            mpv_get_property(own->handle, "pitch", MPV_FORMAT_DOUBLE, &clock.pitch) < 0 ||
            !(clock.speed > 0 && clock.speed <= 100 && clock.pitch > 0 && clock.pitch <= 100)) return false;
    clock.paused = pause != 0;
    clock.seekable = seekable != 0;
    return playback_current(own, request, entry);
}

namespace {
using namespace fingmi593;

bool load_tracks(fm593_mpv_owned *own, uint64_t request, int64_t entry, FixtureTracks &out) {
    if (!playback_current(own, request, entry)) return false;
    mpv_node list{};
    if (mpv_get_property(own->handle, "track-list", MPV_FORMAT_NODE, &list) < 0) return false;
    std::unique_ptr<mpv_node, decltype(&mpv_free_node_contents)> lease(&list, mpv_free_node_contents);
    out.media = request;
    out.revision = entry;
    out.entries = MpvTrackCatalog::parse(list, true);
    return !out.entries.empty() && playback_current(own, request, entry);
}

struct Selected {
    int audio = 0, primary = 0, secondary = 0;
    explicit Selected(const FixtureTracks &catalog) {
        for (const auto &item : catalog.entries) {
            if (item.type == FixtureTrackType::Audio && item.selected()) audio = item.id;
            if (item.type == FixtureTrackType::Subtitle && item.selected()) primary = item.id;
            if (item.type == FixtureTrackType::Subtitle && (item.flags & 8)) secondary = item.id;
        }
    }
};
} // namespace

jbyteArray fm593_track_bytes(JNIEnv *env, fm593_mpv_owned *own, uint64_t request, int64_t entry) noexcept {
    try {
        fingmi593::FixtureTracks state;
        if (!load_tracks(own, request, entry, state)) return nullptr;
        const auto data = state.bytes(true);
        if (data.empty() || data.size() > 16384) return nullptr;
        auto result = env->NewByteArray(static_cast<jsize>(data.size()));
        if (result) env->SetByteArrayRegion(result, 0, static_cast<jsize>(data.size()),
                                             reinterpret_cast<const jbyte *>(data.data()));
        return result;
    } catch (...) {
        return nullptr;
    }
}

bool fm593_choose_tracks(fm593_mpv_owned *own, uint64_t request, int64_t entry,
                         int audio, int primary, int secondary) noexcept {
    using namespace fingmi593;
    try {
        FixtureTracks before;
        if (!load_tracks(own, request, entry, before) || (primary && primary == secondary) ||
                (audio && !before.find(FixtureTrackType::Audio, audio)) ||
                (primary && !before.find(FixtureTrackType::Subtitle, primary)) ||
                (secondary && !before.find(FixtureTrackType::Subtitle, secondary))) return false;
        const Selected original(before);
        // This command does not disable audio, select external files or load a new item.
        if (!audio && original.audio) return false;
        auto set = [&](const char *property, int value) {
            char id[16];
            std::snprintf(id, sizeof id, "%d", value);
            return playback_current(own, request, entry) &&
                    mpv_set_property_string(own->handle, property, value ? id : "no") >= 0;
        };
        auto apply = [&] {
            // Detach a secondary track before promoting it. Do not touch unchanged streams.
            if (original.secondary && original.secondary != secondary && !set("secondary-sid", 0)) return false;
            if (original.primary != primary && !set("sid", primary)) return false;
            if (secondary && original.secondary != secondary && !set("secondary-sid", secondary)) return false;
            if (original.audio != audio && !set("aid", audio)) return false;
            FixtureTracks after;
            if (!load_tracks(own, request, entry, after)) return false;
            const Selected current(after);
            return current.audio == audio && current.primary == primary && current.secondary == secondary;
        };
        if (apply()) return true;
        if (secondary != original.secondary) set("secondary-sid", 0);
        if (primary != original.primary) set("sid", original.primary);
        if (secondary != original.secondary) set("secondary-sid", original.secondary);
        if (audio != original.audio) set("aid", original.audio);
        return false;
    } catch (...) {
        return false;
    }
}

bool fm593_rate(fm593_mpv_owned *own, uint64_t request, int64_t entry, float speed, float pitch) noexcept {
    if (!(speed >= 0.1f && speed <= 5 && pitch >= 0.01f && pitch <= 100) ||
            !playback_current(own, request, entry)) return false;
    double previous_speed = 0, previous_pitch = 0;
    if (mpv_get_property(own->handle, "speed", MPV_FORMAT_DOUBLE, &previous_speed) < 0 ||
            mpv_get_property(own->handle, "pitch", MPV_FORMAT_DOUBLE, &previous_pitch) < 0) return false;
    auto update = [&](const char *key, double value) {
        double actual = 0;
        return playback_current(own, request, entry) &&
               mpv_set_property(own->handle, key, MPV_FORMAT_DOUBLE, &value) >= 0 &&
               mpv_get_property(own->handle, key, MPV_FORMAT_DOUBLE, &actual) >= 0 &&
               std::abs(actual - value) < 0.000001;
    };
    // Float 0.01 is just below the corresponding double bound in mpv.
    if (update("speed", speed) && update("pitch", pitch == 0.01f ? 0.01 : pitch) &&
            playback_current(own, request, entry)) return true;
    update("pitch", previous_pitch);
    update("speed", previous_speed);
    return false;
}

bool fm593_pause(fm593_mpv_owned *own, uint64_t request, int64_t entry, bool paused) noexcept {
    if (!playback_current(own, request, entry)) return false;
    int value = paused, actual = -1;
    return mpv_set_property(own->handle, "pause", MPV_FORMAT_FLAG, &value) >= 0 &&
           mpv_get_property(own->handle, "pause", MPV_FORMAT_FLAG, &actual) >= 0 &&
           actual == value && playback_current(own, request, entry);
}

bool fm593_seek(fm593_mpv_owned *own, uint64_t request, int64_t entry, int64_t ms) noexcept {
    fm593_clock clock{};
    if (ms < 0 || ms > max_ms || !fm593_clock_read(own, request, entry, clock) ||
            !clock.seekable || (clock.duration_ms >= 0 && ms >= clock.duration_ms)) return false;
    double seconds = ms / 1000.0;
    return mpv_set_property(own->handle, "time-pos", MPV_FORMAT_DOUBLE, &seconds) >= 0 &&
           playback_current(own, request, entry);
}
#endif
