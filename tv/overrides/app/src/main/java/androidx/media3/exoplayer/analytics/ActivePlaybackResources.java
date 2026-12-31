package androidx.media3.exoplayer.analytics;

import androidx.media3.exoplayer.audio.AudioSink.AudioTrackConfig;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

/** Counts real renderer resource callbacks; never treats a requested decoder as an active one. */
public final class ActivePlaybackResources implements AnalyticsListener {
    private final Map<String,Integer> audio = new LinkedHashMap<>(), video = new LinkedHashMap<>();
    private final Map<AudioTrackConfig,Integer> outputs = new LinkedHashMap<>();
    private final Runnable outputChanged;
    public ActivePlaybackResources(Runnable changed) { outputChanged = Objects.requireNonNull(changed); }
    private static <T> void add(Map<T,Integer> values, T value) { values.merge(value, 1, Integer::sum); }
    private static <T> void remove(Map<T,Integer> values, T value) {
        Integer count = values.get(value);
        if (count == null) return;
        if (count <= 1) values.remove(value); else values.put(value, count - 1);
    }
    public synchronized Map<String,Integer> getAudioDecoders() { return Map.copyOf(audio); }
    public synchronized Map<String,Integer> getVideoDecoders() { return Map.copyOf(video); }
    public synchronized Map<AudioTrackConfig,Integer> getAudioOutputs() { return Map.copyOf(outputs); }
    public void clear() {
        synchronized (this) { audio.clear(); video.clear(); outputs.clear(); }
        outputChanged.run();
    }
    @Override public synchronized void onAudioDecoderInitialized(EventTime event, String name, long timestampMs, long durationMs) { add(audio,name); }
    @Override public synchronized void onAudioDecoderReleased(EventTime event, String name) { remove(audio,name); }
    @Override public synchronized void onVideoDecoderInitialized(EventTime event, String name, long timestampMs, long durationMs) { add(video,name); }
    @Override public synchronized void onVideoDecoderReleased(EventTime event, String name) { remove(video,name); }
    @Override public void onAudioTrackInitialized(EventTime event, AudioTrackConfig config) {
        synchronized (this) { add(outputs,config); }
        outputChanged.run();
    }
    @Override public void onAudioTrackReleased(EventTime event, AudioTrackConfig config) {
        synchronized (this) { remove(outputs,config); }
        outputChanged.run();
    }
}
