package com.fongmi.android.tv.dlna;

import android.content.Context;
import android.content.Intent;
import android.os.Build;

import androidx.media3.common.Player;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.ui.activity.CastActivity;
import com.google.gson.reflect.TypeToken;

import org.jupnp.model.types.UnsignedIntegerFourBytes;
import org.jupnp.model.types.ErrorCode;
import org.jupnp.support.avtransport.AbstractAVTransportService;
import org.jupnp.support.avtransport.AVTransportErrorCode;
import org.jupnp.support.avtransport.AVTransportException;
import org.jupnp.support.avtransport.lastchange.AVTransportVariable;
import org.jupnp.support.contentdirectory.DIDLParser;
import org.jupnp.support.model.DIDLContent;
import org.jupnp.support.model.DIDLObject;
import org.jupnp.support.model.DeviceCapabilities;
import org.jupnp.support.model.MediaInfo;
import org.jupnp.support.model.PlayMode;
import org.jupnp.support.model.PositionInfo;
import org.jupnp.support.model.RecordQualityMode;
import org.jupnp.support.model.SeekMode;
import org.jupnp.support.model.StorageMedium;
import org.jupnp.support.model.TransportAction;
import org.jupnp.support.model.TransportInfo;
import org.jupnp.support.model.TransportSettings;
import org.jupnp.support.model.TransportState;
import org.jupnp.support.model.TransportStatus;

import java.math.BigDecimal;
import java.math.BigInteger;
import java.net.URI;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

public class DLNAAvTransportImpl extends AbstractAVTransportService {

    private final Context context;
    private final Runnable onChange;

    private volatile PlayerManager player;
    private volatile PlayMode currentPlayMode = PlayMode.NORMAL;
    private volatile TransportState currentState = TransportState.NO_MEDIA_PRESENT;

    private volatile String nextURI = "";
    private volatile String currentURI = "";
    private volatile String nextMetaData = "";
    private volatile String currentMetaData = "";

    private volatile boolean dlnaActive;
    private volatile long pendingSeekMs = -1;
    private volatile long cachedPosition = -1;
    private volatile long cachedDuration = -1;
    private volatile String cachedSpeed = "1";
    private TransportState pendingState;
    private boolean launching;
    private boolean playerPrepared;
    private long generation;
    private final TvCastLaunch castLaunch = new TvCastLaunch();
    private Runnable selectedPlaybackRetirement;
    // Disconnection of the local PlaybackService is not a new remote URI.
    // Keep only a weak reference to the exact formerly prepared player.
    private record Suspended(java.lang.ref.WeakReference<PlayerManager> player, long generation) {}
    private Suspended suspended;

    public DLNAAvTransportImpl(Context context, Runnable onChange) {
        this.context = context;
        this.onChange = onChange;
    }

    public synchronized void setPlayerManager(PlayerManager player) {
        this.player = player;
        if (player == null) {
            reset();
            return;
        }
        Suspended previous = suspended;
        suspended = null;
        if (previous != null && previous.generation() == generation &&
                previous.player().get() == player && dlnaActive &&
                isCurrentURI(player.getKey()) && !player.isEmpty()) playerPrepared = true;
    }

    public synchronized void playbackServiceDisconnected(PlayerManager expected) {
        if (expected == null || player != expected) return;
        boolean owned = ownsPlayer();
        player = null;
        playerPrepared = false;
        if (!owned) return;
        suspended = new Suspended(new java.lang.ref.WeakReference<>(expected), generation);
        // Preserve the selected URI, pending user command and next item. Do
        // not claim active audio/video while the actual player is unavailable.
        if (currentState != TransportState.STOPPED) fireStateChange(RenderState.PREPARING);
    }

    public synchronized void setDlnaActive(boolean active) {
        this.dlnaActive = active;
        if (!active) {
            generation++;
            suspended = null;
            castLaunch.clear();
            selectedPlaybackRetirement = null;
        }
    }

    public synchronized boolean isDlnaActive() {
        return dlnaActive;
    }

    public synchronized void reset() {
        generation++;
        suspended = null;
        castLaunch.clear();
        selectedPlaybackRetirement = null;
        dlnaActive = false;
        launching = false;
        playerPrepared = false;
        pendingState = null;
        nextURI = "";
        currentURI = "";
        nextMetaData = "";
        pendingSeekMs = -1;
        cachedPosition = -1;
        cachedDuration = -1;
        cachedSpeed = "1";
        currentMetaData = "";
        currentPlayMode = PlayMode.NORMAL;
        fireStateChange(RenderState.IDLE);
    }

    /** The renderer samples controls on the main thread; a remote URI
     * selection can replace this transport even while that sample is read. */
    public synchronized long playerObservation(PlayerManager expected) {
        return expected != null && player == expected && ownsPlayer() ? generation : -1;
    }

    public synchronized boolean updatePositionCache(PlayerManager expected, long observedGeneration,
                                                    String uri, long position, long duration) {
        if (observedGeneration < 0 || observedGeneration != generation || player != expected
                || !ownsPlayer() || !isCurrentURI(uri)) return false;
        cachedPosition = position;
        cachedDuration = duration;
        return true;
    }

    public synchronized void updateState(PlayerManager expected, long observedGeneration,
                                         String uri, long position, long duration, float speed, RenderState state) {
        if (!updatePositionCache(expected, observedGeneration, uri, position, duration)) return;
        BigDecimal value = new BigDecimal(Float.toString(speed)).stripTrailingZeros();
        cachedSpeed = value.scale() <= 0 ? value.toPlainString() : value.unscaledValue() + "/" + BigInteger.TEN.pow(value.scale());
        if (state != null) fireStateChange(state);
    }

    public synchronized boolean isCurrentURI(String uri) {
        return !currentURI.isEmpty() && currentURI.equals(uri);
    }

    public synchronized boolean ownsPlayer() {
        return dlnaActive && playerPrepared && player != null && isCurrentURI(player.getKey()) && !player.isEmpty();
    }

    public synchronized void onPrepared(String uri) {
        if (!isCurrentURI(uri)) return;
        playerPrepared = true;
        applyPendingCommands();
    }

    public synchronized void applyPendingCommands() {
        if (!ownsPlayer()) return;
        launching = false;
        player.setRepeatOne(currentPlayMode == PlayMode.REPEAT_ONE);
        if (pendingSeekMs >= 0 && player.getPlaybackState() == Player.STATE_READY) {
            player.seekTo(pendingSeekMs);
            pendingSeekMs = -1;
        }
        TransportState state = pendingState;
        pendingState = null;
        if (state == TransportState.STOPPED) player.stop();
        else if (state == TransportState.PAUSED_PLAYBACK) player.pause();
        else if (state == TransportState.PLAYING) player.play();
    }

    private void postCommand(Runnable action) {
        long expectedGeneration = generation;
        App.post(() -> {
            synchronized (DLNAAvTransportImpl.this) {
                if (generation == expectedGeneration) action.run();
            }
        });
    }

    @Override
    public UnsignedIntegerFourBytes[] getCurrentInstanceIds() {
        return new UnsignedIntegerFourBytes[]{getDefaultInstanceID()};
    }

    @Override
    public synchronized void setAVTransportURI(UnsignedIntegerFourBytes instanceId, String currentURI, String currentURIMetaData) throws AVTransportException {
        validateURI(currentURI);
        if (currentURI != null && !currentURI.isEmpty() && !canLaunchCast()) throw new AVTransportException(AVTransportErrorCode.TRANSITION_NOT_AVAILABLE);
        String previousURI = this.currentURI;
        PlayerManager previousOwner = ownsPlayer() ? player : null;
        generation++;
        suspended = null;
        castLaunch.clear();
        this.nextURI = "";
        this.nextMetaData = "";
        this.dlnaActive = false;
        this.pendingSeekMs = -1;
        this.pendingState = TransportState.PLAYING;
        this.launching = currentURI != null && !currentURI.isEmpty();
        this.playerPrepared = false;
        this.cachedPosition = -1;
        this.cachedDuration = -1;
        this.cachedSpeed = "1";
        this.currentURI = currentURI != null ? currentURI : "";
        this.currentMetaData = currentURIMetaData != null ? currentURIMetaData : "";
        fireStateChange(this.currentURI.isEmpty() ? RenderState.IDLE : RenderState.PREPARING);
        boolean retired = retireSelectedPlayback();
        if (this.currentURI.isEmpty()) {
            // Preserve the legacy null-request case. A normal internal cast
            // already supplied an exact Activity-owned retirement action.
            if (!retired) postCommand(() -> {
                if (previousOwner != null && player == previousOwner && previousURI.equals(previousOwner.getKey())) previousOwner.stop();
            });
        } else {
            String request = castLaunch.replace();
            postCommand(() -> startPendingCast(request));
        }
    }

    private Map<String, String> parseHeaders(String metaData) {
        try {
            DIDLContent content = new DIDLParser().parse(metaData);
            return content.getItems().stream().flatMap(item -> item.getProperties().stream()).filter(p -> p instanceof DIDLObject.Property.DC.DESCRIPTION).findFirst().map(p -> App.gson().<Map<String, String>>fromJson(p.getValue().toString(), TypeToken.getParameterized(Map.class, String.class, String.class).getType())).orElse(new HashMap<>());
        } catch (Exception ignored) {
            return new HashMap<>();
        }
    }

    @Override
    public synchronized void setNextAVTransportURI(UnsignedIntegerFourBytes instanceId, String nextURI, String nextURIMetaData) throws AVTransportException {
        validateURI(nextURI);
        this.nextURI = nextURI != null ? nextURI : "";
        this.nextMetaData = nextURIMetaData != null ? nextURIMetaData : "";
        fireMediaChange();
    }

    @Override
    public synchronized MediaInfo getMediaInfo(UnsignedIntegerFourBytes instanceId) {
        String nURI = nextURI.isEmpty() ? "" : nextURI;
        String nMeta = nextURI.isEmpty() ? "" : nextMetaData;
        String durStr = cachedDuration > 0 ? formatMs(cachedDuration) : "00:00:00";
        return new MediaInfo(currentURI, currentMetaData, nURI, nMeta, new UnsignedIntegerFourBytes(currentURI.isEmpty() ? 0 : 1), durStr, StorageMedium.NETWORK);
    }

    @Override
    public synchronized TransportInfo getTransportInfo(UnsignedIntegerFourBytes instanceId) {
        return new TransportInfo(currentState, TransportStatus.OK, cachedSpeed);
    }

    @Override
    public synchronized PositionInfo getPositionInfo(UnsignedIntegerFourBytes instanceId) {
        long posMs = cachedPosition;
        long durMs = cachedDuration;
        int track = currentURI.isEmpty() ? 0 : 1;
        if (posMs < 0) return new PositionInfo(track, currentMetaData, currentURI);
        String relTime = formatMs(posMs);
        String durStr = durMs > 0 ? formatMs(durMs) : "00:00:00";
        return new PositionInfo(track, durStr, currentMetaData, currentURI, relTime, relTime, Integer.MAX_VALUE, Integer.MAX_VALUE);
    }

    @Override
    public DeviceCapabilities getDeviceCapabilities(UnsignedIntegerFourBytes instanceId) {
        return new DeviceCapabilities(new StorageMedium[]{StorageMedium.NETWORK});
    }

    @Override
    public TransportSettings getTransportSettings(UnsignedIntegerFourBytes instanceId) {
        return new TransportSettings(currentPlayMode, RecordQualityMode.NOT_IMPLEMENTED);
    }

    @Override
    public synchronized void stop(UnsignedIntegerFourBytes instanceId) {
        if (currentURI.isEmpty()) return;
        pendingState = TransportState.STOPPED;
        pendingSeekMs = -1;
        cancelNotStartedLaunch();
        fireStateChange(RenderState.STOPPED);
        postCommand(this::applyPendingCommands);
    }

    private boolean cancelUnclaimedLaunch() {
        if (!launching || playerPrepared || !castLaunch.cancelBeforeClaim()) return false;
        launching = false;
        return true;
    }

    private boolean cancelNotStartedLaunch() {
        if (!launching || playerPrepared || selectedPlaybackRetirement != null) return false;
        // The Activity may have claimed the intent without beginning playback.
        // Stop/Pause still cancel that start; a later explicit Play may create
        // one new request instead of leaving a claimed launch stranded.
        castLaunch.clear();
        launching = false;
        return true;
    }

    public synchronized boolean mayStartCast(String request, String uri) {
        return launching && pendingState == TransportState.PLAYING
                && isCurrentURI(uri) && castLaunch.mayClaim(request);
    }

    public synchronized boolean claimCastStart(String request, String uri) {
        return mayStartCast(request, uri) && castLaunch.claim(request);
    }

    public synchronized boolean ownsCastRequest(String request, String uri) {
        return isCurrentURI(uri) && castLaunch.owns(request);
    }

    // Register on the main thread at the actual start/restore boundary,
    // not merely when Android accepts a launch intent. Replacing a selected
    // item retires its still-owned playback even if the next launch fails.
    public synchronized boolean registerPlaybackRetirement(String request, String uri, Runnable retirement) {
        if (!dlnaActive || !isCurrentURI(uri) || !castLaunch.owns(request) || retirement == null) return false;
        selectedPlaybackRetirement = retirement;
        return true;
    }

    private boolean retireSelectedPlayback() {
        Runnable previous = selectedPlaybackRetirement;
        selectedPlaybackRetirement = null;
        if (previous == null) return false;
        // This single old-owner action is deliberately not a command for a
        // new transport generation: B -> C must not drop A's retirement.
        // The action itself does an exact local playback-binding check.
        App.post(previous);
        return true;
    }

    private void startPendingCast(String request) {
        if (!mayStartCast(request, currentURI)) return;
        startCastActivity(new CastAction(currentURI, currentMetaData, parseHeaders(currentMetaData), request));
    }

    @Override
    public synchronized void play(UnsignedIntegerFourBytes instanceId, String speed) throws AVTransportException {
        if (currentURI.isEmpty() || !launching && !ownsPlayer() && !canLaunchCast()) throw new AVTransportException(AVTransportErrorCode.TRANSITION_NOT_AVAILABLE);
        pendingState = TransportState.PLAYING;
        postCommand(this::onPlay);
    }

    private void onPlay() {
        if (pendingState != TransportState.PLAYING) {
            applyPendingCommands();
            return;
        }
        if (launching && castLaunch.canRetryUnclaimed(android.os.SystemClock.elapsedRealtime())) cancelUnclaimedLaunch();
        if (ownsPlayer() && player.getPlaybackState() != Player.STATE_ENDED && player.getPlaybackState() != Player.STATE_IDLE) {
            applyPendingCommands();
        } else if (!launching && (suspended == null || suspended.generation() != generation)) {
            launching = true;
            fireStateChange(RenderState.PREPARING);
            startPendingCast(castLaunch.replace());
        }
    }

    @Override
    public synchronized void pause(UnsignedIntegerFourBytes instanceId) {
        if (currentURI.isEmpty()) return;
        pendingState = TransportState.PAUSED_PLAYBACK;
        // Hold a selected cast which has not actually begun playback.
        // A later explicit Play starts it once.
        if (cancelNotStartedLaunch()) fireStateChange(RenderState.PAUSED);
        postCommand(this::applyPendingCommands);
    }

    @Override
    public void record(UnsignedIntegerFourBytes instanceId) {
        throw new UnsupportedOperationException("Recording not supported");
    }

    @Override
    public synchronized void seek(UnsignedIntegerFourBytes instanceId, String unit, String target) throws AVTransportException {
        if (currentURI.isEmpty()) throw new AVTransportException(AVTransportErrorCode.TRANSITION_NOT_AVAILABLE);
        if (!SeekMode.REL_TIME.toString().equals(unit) && !SeekMode.ABS_TIME.toString().equals(unit)) throw new AVTransportException(AVTransportErrorCode.SEEKMODE_NOT_SUPPORTED);
        pendingSeekMs = parseTimeToMs(target);
        postCommand(this::applyPendingCommands);
    }

    @Override
    public synchronized void next(UnsignedIntegerFourBytes instanceId) {
        if (!canNext() || !canLaunchCast()) return;
        CastAction action = popNext();
        postCommand(() -> startCastActivity(action));
    }

    @Override
    public synchronized void previous(UnsignedIntegerFourBytes instanceId) {
        if (currentURI.isEmpty()) return;
        pendingSeekMs = 0;
        postCommand(this::applyPendingCommands);
    }

    @Override
    public synchronized void setPlayMode(UnsignedIntegerFourBytes instanceId, String newPlayMode) {
        boolean repeat = PlayMode.REPEAT_ONE.name().equals(newPlayMode);
        currentPlayMode = repeat ? PlayMode.REPEAT_ONE : PlayMode.NORMAL;
        fireMediaChange();
        postCommand(this::applyPendingCommands);
    }

    @Override
    public void setRecordQualityMode(UnsignedIntegerFourBytes instanceId, String newRecordQualityMode) {
        throw new UnsupportedOperationException("Recording not supported");
    }

    @Override
    protected synchronized TransportAction[] getCurrentTransportActions(UnsignedIntegerFourBytes instanceId) {
        if (currentURI.isEmpty()) return new TransportAction[0];
        return switch (currentState) {
            case PLAYING -> withNext(TransportAction.Pause, TransportAction.Stop, TransportAction.Seek);
            case PAUSED_PLAYBACK -> withNext(TransportAction.Play, TransportAction.Stop, TransportAction.Seek);
            // These commands already apply to the selected, not-yet-prepared item.
            case TRANSITIONING -> withNext(TransportAction.Play, TransportAction.Pause, TransportAction.Stop, TransportAction.Seek);
            default -> withNext(TransportAction.Play);
        };
    }

    private boolean canNext() {
        return dlnaActive && !currentURI.isEmpty() && hasNext();
    }

    private TransportAction[] withNext(TransportAction... actions) {
        if (!canNext()) return actions;
        TransportAction[] result = Arrays.copyOf(actions, actions.length + 1);
        result[actions.length] = TransportAction.Next;
        return result;
    }

    private boolean canLaunchCast() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.Q || App.activity() != null;
    }

    private void startCastActivity(CastAction action) {
        if (!canLaunchCast()) {
            launching = false;
            pendingState = null;
            fireStateChange(RenderState.STOPPED);
            return;
        }
        String request = action.getTransportRequest();
        if (!mayStartCast(request, action.getCurrentURI())
                || !castLaunch.markDispatched(request, android.os.SystemClock.elapsedRealtime())) return;
        Intent intent = new Intent(context, CastActivity.class);
        intent.putExtra(CastAction.KEY_EXTRA, action);
        intent.putExtra(CastAction.KEY_TRANSPORT_REQUEST, request);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        try {
            context.startActivity(intent);
        } catch (android.content.ActivityNotFoundException | SecurityException unavailable) {
            // A normal platform refusal must not leave this transport
            // permanently "launching". A new explicit Play may try again.
            cancelUnclaimedLaunch();
            pendingState = TransportState.STOPPED;
            pendingSeekMs = -1;
            fireStateChange(RenderState.STOPPED);
        }
    }

    public boolean hasNext() {
        return !nextURI.isEmpty();
    }

    public synchronized CastAction popNext() {
        if (nextURI.isEmpty()) return null;
        generation++;
        suspended = null;
        dlnaActive = false;
        currentURI = nextURI;
        currentMetaData = nextMetaData;
        nextURI = "";
        nextMetaData = "";
        cachedPosition = -1;
        cachedDuration = -1;
        pendingSeekMs = -1;
        pendingState = TransportState.PLAYING;
        playerPrepared = false;
        launching = true;
        cachedSpeed = "1";
        fireStateChange(RenderState.PREPARING);
        retireSelectedPlayback();
        return new CastAction(currentURI, currentMetaData, parseHeaders(currentMetaData), castLaunch.replace());
    }

    public synchronized void fireStateChange(RenderState state) {
        currentState = toTransportState(state);
        getLastChange().setEventedValue(getDefaultInstanceID(), new AVTransportVariable.TransportState(currentState));
        fireMediaChange();
    }

    private void fireMediaChange() {
        getLastChange().setEventedValue(getDefaultInstanceID(),
                new AVTransportVariable.AVTransportURI(URI.create(currentURI)),
                new AVTransportVariable.AVTransportURIMetaData(currentMetaData),
                new AVTransportVariable.NextAVTransportURI(URI.create(nextURI)),
                new AVTransportVariable.NextAVTransportURIMetaData(nextMetaData),
                new AVTransportVariable.TransportPlaySpeed(cachedSpeed),
                new AVTransportVariable.CurrentPlayMode(currentPlayMode),
                new AVTransportVariable.CurrentTransportActions(getCurrentTransportActions(getDefaultInstanceID())));
        onChange.run();
    }

    private void validateURI(String uri) throws AVTransportException {
        try {
            if (uri != null) URI.create(uri);
        } catch (IllegalArgumentException e) {
            throw new AVTransportException(ErrorCode.ARGUMENT_VALUE_INVALID, "Invalid transport URI");
        }
    }

    private TransportState toTransportState(RenderState state) {
        return switch (state) {
            case PLAYING -> TransportState.PLAYING;
            case PAUSED -> TransportState.PAUSED_PLAYBACK;
            case STOPPED -> TransportState.STOPPED;
            case PREPARING -> TransportState.TRANSITIONING;
            default -> TransportState.NO_MEDIA_PRESENT;
        };
    }

    private long parseTimeToMs(String time) throws AVTransportException {
        try {
            if (time == null || !time.matches("[0-9]+:[0-5][0-9]:[0-5][0-9](\\.[0-9]+)?")) throw new NumberFormatException();
            String[] parts = time.split(":");
            int dot = parts[2].indexOf('.');
            long secs = Long.parseLong(dot >= 0 ? parts[2].substring(0, dot) : parts[2]);
            long frac = dot >= 0 ? Math.round(Double.parseDouble("0" + parts[2].substring(dot)) * 1000) : 0;
            long seconds = Math.addExact(Math.multiplyExact(Long.parseLong(parts[0]), 3600), Long.parseLong(parts[1]) * 60 + secs);
            return Math.addExact(Math.multiplyExact(seconds, 1000), frac);
        } catch (NumberFormatException | ArithmeticException e) {
            throw new AVTransportException(AVTransportErrorCode.ILLEGAL_SEEK_TARGET);
        }
    }

    private String formatMs(long ms) {
        if (ms <= 0) return "00:00:00";
        long s = ms / 1000;
        return String.format(Locale.US, "%02d:%02d:%02d", s / 3600, (s % 3600) / 60, s % 60);
    }
}
