#pragma once
#include <mpv/client.h>

namespace fingmi593 {

// A pinned product-test producer may be certified to have no Lua, JS or C
// script loaders. mpv then omits the option itself. Unknown on an unverified
// runtime is not equivalent to "disabled"; fail initialization in that case.
inline bool configureProbe(mpv_handle *p, const char *vo, bool verifiedScriptless, const char *ao = "null") {
    if (!p || mpv_set_option_string(p, "config", "no") < 0 ||
        mpv_set_option_string(p, "vo", vo) < 0 ||
        mpv_set_option_string(p, "ao", ao) < 0 ||
        mpv_set_option_string(p, "audio-fallback-to-null", "no") < 0) return false;
    const int scripts = mpv_set_option_string(p, "load-scripts", "no");
    return scripts >= 0 || (scripts == MPV_ERROR_OPTION_NOT_FOUND && verifiedScriptless);
}

#ifdef FINGMI593_PROVEN_SCRIPTLESS
inline constexpr bool verifiedScriptlessProducer = true;
#else
inline constexpr bool verifiedScriptlessProducer = false;
#endif

} // namespace fingmi593
