package com.fongmi.android.tv.player.media;

import androidx.annotation.Nullable;
import com.fongmi.android.tv.player.media.CmgSourceInfo;
import com.github.catvod.utils.Auth;
import okhttp3.Call;

/** In-memory transport owner plus upstream source metadata; never infer a route from a URL. */
public record PlaybackNetworkScope(Auth.Context auth, Call.Factory calls,
                                   @Nullable Object sourceTag, @Nullable CmgSourceInfo cmg)
        implements CmgSourceInfo.Provider {
    public PlaybackNetworkScope(Auth.Context auth, Call.Factory calls) {
        this(auth, calls, null, null);
    }
    public PlaybackNetworkScope {
        if (calls == null) throw new IllegalArgumentException("media calls required");
    }
    @Override @Nullable public CmgSourceInfo getCmgConfiguration() { return cmg; }
}
