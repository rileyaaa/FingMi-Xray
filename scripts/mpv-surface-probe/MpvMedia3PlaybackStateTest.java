package com.fongmi.android.tv.probe;

import androidx.media3.common.Player;
import androidx.media3.common.PlaybackException;

public final class MpvMedia3PlaybackStateTest {
    public static void main(String[] args) {
        int ready = MpvSurfaceProbe.PlaybackStatus.READY;
        assert MpvMedia3PlaybackState.playbackState(ready, false) == Player.STATE_READY;
        assert MpvMedia3PlaybackState.playbackState(ready, true) == Player.STATE_BUFFERING;
        assert MpvMedia3PlaybackState.playbackState(MpvSurfaceProbe.PlaybackStatus.ERROR, false) == Player.STATE_IDLE;
        assert MpvMedia3PlaybackState.playbackState(MpvSurfaceProbe.PlaybackStatus.ENDED, false) == Player.STATE_ENDED;
        MpvSurfaceProbe.PlaybackStatus state = new MpvSurfaceProbe.PlaybackStatus(
                44, 18, ready, true, false, 2040, 5000, 209, 0, 0, 0, 0);
        assert MpvMedia3PlaybackState.hasConfirmedSeek(state, 44, 209);
        assert !MpvMedia3PlaybackState.hasConfirmedSeek(state, 45, 209);
        assert !MpvMedia3PlaybackState.hasConfirmedSeek(state, 44, 208);
        assert !MpvMedia3PlaybackState.hasConfirmedSeek(state, 44, 0);
        assert MpvMedia3PlaybackState.media3ErrorCode(-17) == PlaybackException.ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED;
        assert MpvMedia3PlaybackState.media3ErrorCode(-13) == PlaybackException.ERROR_CODE_UNSPECIFIED;
        System.out.println("PASS: stock Media3 state mapping keeps EOF, loading, errors and seek owners separate");
    }
}
