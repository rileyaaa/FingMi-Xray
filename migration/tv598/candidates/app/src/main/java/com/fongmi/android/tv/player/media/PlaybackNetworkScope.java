package com.fongmi.android.tv.player.media;

import com.github.catvod.utils.Auth;
import okhttp3.Call;

/** Optional in-memory MediaItem tag. No route is inferred from a URL or process-wide flag. */
public record PlaybackNetworkScope(Auth.Context auth, Call.Factory calls) {
    public PlaybackNetworkScope {
        if (calls == null) throw new IllegalArgumentException("media calls required");
    }
}
