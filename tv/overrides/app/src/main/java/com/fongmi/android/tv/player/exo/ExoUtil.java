package com.fongmi.android.tv.player.exo;

import androidx.annotation.Nullable;
import androidx.media3.common.AudioAttributes;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PriorityTaskManager;
import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.decoder.ffmpeg.OpenTvRenderers;
import androidx.media3.exoplayer.DecoderManager;
import androidx.media3.exoplayer.DefaultLoadControl;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.LoadControl;
import androidx.media3.exoplayer.RenderersFactory;
import androidx.media3.exoplayer.analytics.PlayerId;
import androidx.media3.exoplayer.libass.LibassPlaybackSession;
import androidx.media3.exoplayer.source.preload.DefaultPreloadManager;
import androidx.media3.exoplayer.text.TextOutput;
import androidx.media3.exoplayer.trackselection.DecodeTrackSelector;
import androidx.media3.exoplayer.trackselection.DefaultTrackSelector;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.player.track.TrackUtil;
import com.fongmi.android.tv.setting.OutputSetting;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.setting.SpeedSetting;
import com.github.catvod.utils.Auth;

import java.util.Map;

public final class ExoUtil {

    public static ExoPlayer buildPlayer(DefaultPreloadManager.Builder preloadManagerBuilder, PriorityTaskManager priorityTaskManager) {
        ExoPlayer.Builder playerBuilder = new ExoPlayer.Builder(App.get()).setSkipSilenceEnabled(SpeedSetting.isSkipSilence()).setPriorityTaskManager(priorityTaskManager);
        ExoPlayer player = preloadManagerBuilder.buildExoPlayer(playerBuilder);
        player.setAudioAttributes(AudioAttributes.DEFAULT, true);
        player.setHandleAudioBecomingNoisy(true);
        player.setPlayWhenReady(true);
        return player;
    }

    static LoadControl buildLoadControl(int maxPreloadBufferBytes) {
        int buffer = PlayerSetting.getBuffer();
        return new DefaultLoadControl.Builder()
                .setBufferDurationsMsForStreaming(DefaultLoadControl.DEFAULT_MIN_BUFFER_MS * buffer, DefaultLoadControl.DEFAULT_MAX_BUFFER_MS * buffer, DefaultLoadControl.DEFAULT_BUFFER_FOR_PLAYBACK_MS, DefaultLoadControl.DEFAULT_BUFFER_FOR_PLAYBACK_AFTER_REBUFFER_MS)
                .setBufferDurationsMsForLocalPlayback(DefaultLoadControl.DEFAULT_MIN_BUFFER_FOR_LOCAL_PLAYBACK_MS * buffer, DefaultLoadControl.DEFAULT_MAX_BUFFER_FOR_LOCAL_PLAYBACK_MS * buffer, DefaultLoadControl.DEFAULT_BUFFER_FOR_PLAYBACK_FOR_LOCAL_PLAYBACK_MS, DefaultLoadControl.DEFAULT_BUFFER_FOR_PLAYBACK_AFTER_REBUFFER_FOR_LOCAL_PLAYBACK_MS)
                .setPlayerTargetBufferBytes(PlayerId.PRELOAD.name, maxPreloadBufferBytes)
                .build();
    }

    public static Map<String, String> extractHeaders(MediaItem item) {
        return ExoPreloadAdmission.requestHeaders(item);
    }

    public static Auth.Context extractAuth(MediaItem item) {
        Object tag = ExoPreloadAdmission.routeTag(item);
        if (tag instanceof com.fongmi.android.tv.player.media.PlaybackNetworkScope owner) return owner.auth();
        if (tag instanceof MediaItemFactory.CmgTag cmg) return cmg.auth();
        return tag instanceof Auth.Context auth ? auth : null;
    }

    static void configureTrackSelector(DecodeTrackSelector trackSelector) {
        DefaultTrackSelector.Parameters.Builder builder = trackSelector.buildUponParameters();
        trackSelector.setParameters(TrackUtil.buildSelectionParameters(builder));
    }

    static RenderersFactory buildRenderersFactory() {
        return buildRenderersFactory(null, null, null, null, 0, false);
    }

    static OpenTvRenderers buildRenderersFactory(AudioProcessor audioProcessor, TextOutput secondaryTextOutput,
            LibassPlaybackSession libassPlaybackSession, DecoderManager decoderManager, int motionFps,
            boolean decoderPrewarmingEnabled) {
        return new OpenTvRenderers(App.get(), audioProcessor, secondaryTextOutput, libassPlaybackSession,
                decoderManager, motionFps, decoderPrewarmingEnabled, OutputSetting.isAudioPassThrough(),
                OutputSetting.getDolbyVisionOutputPolicy());
    }
}
