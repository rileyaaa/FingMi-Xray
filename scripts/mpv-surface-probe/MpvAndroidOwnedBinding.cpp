#include "MpvAndroidOwnedBinding.h"
#include "MpvProgressiveStream.h"
#include "MpvOwnedEventReceipt.h"

#include <cmath>

#include <memory>
#include <string>
#include <string_view>

struct fm593_mpv_owned {
    fm593_stream::Registration streams;
    fm593_stream::EventReceipt events;
    mpv_handle *handle = nullptr;
    uint64_t last_request = 0;

    ~fm593_mpv_owned() {
        streams.revoke();
        if (handle) mpv_terminate_destroy(handle);
    }
};

extern "C" uint32_t fm593_mpv_owned_contract() noexcept {
    // Binding's current event/promotion schema + libmpv ABI generation.
    const auto api = mpv_client_api_version();
    return (api >> 16) == (MPV_CLIENT_API_VERSION >> 16) && api >= MPV_MAKE_VERSION(1, 106)
            ? 0x05930002U : 0;
}

extern "C" fm593_mpv_owned *fm593_mpv_adopt_owned(mpv_handle *initialized) noexcept {
    if (!initialized || !fm593_mpv_owned_contract()) return nullptr;
    try {
        auto owned = std::make_unique<fm593_mpv_owned>();
        if (owned->streams.bind(initialized) < 0) return nullptr;
        owned->handle = initialized;
        return owned.release();
    } catch (...) {
        return nullptr;
    }
}

extern "C" int fm593_mpv_load_owned(fm593_mpv_owned *owned, JNIEnv *env, jobject source,
                                   const char *token, size_t token_size, uint64_t request_id) noexcept {
    if (!owned || !env || !source || !token || token_size != 32 || request_id <= owned->last_request)
        return MPV_ERROR_INVALID_PARAMETER;
    if (!owned->events.usable()) return MPV_ERROR_UNINITIALIZED;
    try {
        std::string_view capability(token, token_size);
        if (!fm593_stream::valid_token(capability)) return MPV_ERROR_INVALID_PARAMETER;
        std::string uri(fm593_stream::prefix);
        uri.append(capability);
        auto input = fm593_stream::Source::create(env, source);
        if (!input || !owned->streams.stage(std::string(capability), std::move(input)))
            return MPV_ERROR_INVALID_PARAMETER;
        owned->last_request = request_id;
        // Node command returns the actual accepted playlist_entry_id from loadfile.
        char name[] = "loadfile", mode[] = "replace";
        mpv_node args[3]{};
        args[0].format = args[1].format = args[2].format = MPV_FORMAT_STRING;
        args[0].u.string = name;
        args[1].u.string = uri.data();
        args[2].u.string = mode;
        mpv_node_list list{3, args, nullptr};
        mpv_node command{};
        command.format = MPV_FORMAT_NODE_ARRAY;
        command.u.list = &list;
        owned->events.submitted(request_id);
        const int result = mpv_command_node_async(owned->handle, request_id, &command);
        if (result < 0) {
            owned->events.retired();
            owned->streams.revoke();
        }
        return result;
    } catch (...) {
        return MPV_ERROR_LOADING_FAILED;
    }
}

extern "C" int fm593_mpv_stop_owned(fm593_mpv_owned *owned, uint64_t request_id) noexcept {
    if (!owned || request_id <= owned->last_request) return MPV_ERROR_INVALID_PARAMETER;
    owned->last_request = request_id;
    owned->events.retired();
    owned->streams.revoke();
    const char *command[] = {"stop", nullptr};
    return mpv_command_async(owned->handle, request_id, command);
}

extern "C" const mpv_event *fm593_mpv_wait_owned(fm593_mpv_owned *owned, double seconds) noexcept {
    if (!owned || !std::isfinite(seconds) || seconds < 0 || seconds > 0.1) return nullptr;
    const auto *event = mpv_wait_event(owned->handle, seconds);
    if (event) {
        owned->events.consume(*event);
        if (!owned->events.usable()) owned->streams.revoke();
    }
    return event;
}

extern "C" int64_t fm593_mpv_ready_owned(fm593_mpv_owned *owned, uint64_t request_id) noexcept {
    return owned ? owned->events.ready(request_id) : 0;
}

extern "C" void fm593_mpv_terminate_owned(fm593_mpv_owned *owned) noexcept {
    delete owned;
}
