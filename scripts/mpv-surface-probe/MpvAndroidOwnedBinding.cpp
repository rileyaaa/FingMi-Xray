#include "MpvAndroidOwnedBinding.h"
#include "MpvProgressiveStream.h"

#include <memory>
#include <string>
#include <string_view>

struct fm593_mpv_owned {
    fm593_stream::Registration streams;
    mpv_handle *handle = nullptr;
    uint64_t last_request = 0;

    ~fm593_mpv_owned() {
        streams.revoke();
        if (handle) mpv_terminate_destroy(handle);
    }
};

extern "C" fm593_mpv_owned *fm593_mpv_adopt_owned(mpv_handle *initialized) noexcept {
    if (!initialized) return nullptr;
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
    try {
        std::string_view capability(token, token_size);
        if (!fm593_stream::valid_token(capability)) return MPV_ERROR_INVALID_PARAMETER;
        std::string uri(fm593_stream::prefix);
        uri.append(capability);
        auto input = fm593_stream::Source::create(env, source);
        if (!input || !owned->streams.stage(std::string(capability), std::move(input)))
            return MPV_ERROR_INVALID_PARAMETER;
        owned->last_request = request_id;
        const char *command[] = {"loadfile", uri.c_str(), "replace", nullptr};
        const int result = mpv_command_async(owned->handle, request_id, command);
        if (result < 0) owned->streams.revoke();
        return result;
    } catch (...) {
        return MPV_ERROR_LOADING_FAILED;
    }
}

extern "C" int fm593_mpv_stop_owned(fm593_mpv_owned *owned, uint64_t request_id) noexcept {
    if (!owned || request_id <= owned->last_request) return MPV_ERROR_INVALID_PARAMETER;
    owned->last_request = request_id;
    owned->streams.revoke();
    const char *command[] = {"stop", nullptr};
    return mpv_command_async(owned->handle, request_id, command);
}

extern "C" void fm593_mpv_terminate_owned(fm593_mpv_owned *owned) noexcept {
    delete owned;
}
