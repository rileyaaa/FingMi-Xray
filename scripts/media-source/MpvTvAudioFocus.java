package com.fingmi593.tv;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Build;
import android.os.Handler;

import java.util.Objects;
import java.util.function.IntConsumer;

/** One platform focus request for one TV media occurrence. The owning player
 * Looper serializes the public methods and the checked callbacks. */
final class MpvTvAudioFocus {
    static final int DENIED = -1, WAITING = 0, GRANTED = 1;
    private final AudioManager manager;
    private final Handler owner;
    private final IntConsumer changed;
    private Lease lease;
    private int state = DENIED;

    private final class Lease implements AudioManager.OnAudioFocusChangeListener {
        Object platform;
        @Override public void onAudioFocusChange(int event) {
            // Never apply a synchronous grant callback during request, or a
            // late callback from a retired item/engine.
            owner.post(() -> accept(this, event));
        }
    }

    MpvTvAudioFocus(Context context, Handler owner, IntConsumer changed) {
        Context app = Objects.requireNonNull(context).getApplicationContext();
        manager = (app == null ? context : app).getSystemService(AudioManager.class);
        this.owner = Objects.requireNonNull(owner);
        this.changed = Objects.requireNonNull(changed);
    }

    int state() { return state; }

    int request() {
        if (lease != null) return state;
        if (manager == null) return DENIED;
        Lease next = new Lease();
        lease = next;
        state = WAITING;
        int result;
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                next.platform = Api26.build(next, owner);
                result = Api26.request(manager, next.platform);
            } else {
                result = manager.requestAudioFocus(next, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN);
            }
        } catch (RuntimeException rejected) {
            abandon();
            return DENIED;
        }
        if (result == AudioManager.AUDIOFOCUS_REQUEST_GRANTED) state = GRANTED;
        else if (Build.VERSION.SDK_INT < 26 || result != AudioManager.AUDIOFOCUS_REQUEST_DELAYED) {
            lease = null;
            state = DENIED;
        }
        return state;
    }

    void abandon() {
        Lease old = lease;
        lease = null;
        state = DENIED;
        if (old == null) return;
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                if (old.platform != null) Api26.abandon(manager, old.platform);
            } else manager.abandonAudioFocus(old);
        } catch (RuntimeException ignored) {
            // Even an unavailable AudioService cannot revive the old owner.
        }
    }

    private void accept(Lease source, int event) {
        if (source != lease) return;
        int next;
        switch (event) {
            case AudioManager.AUDIOFOCUS_GAIN -> next = GRANTED;
            case AudioManager.AUDIOFOCUS_LOSS_TRANSIENT,
                 AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK -> next = WAITING;
            case AudioManager.AUDIOFOCUS_LOSS -> {
                abandon();
                changed.accept(DENIED);
                return;
            }
            default -> { return; }
        }
        if (next == state) return;
        state = next;
        changed.accept(next);
    }

    // Do not resolve the API26 AudioFocusRequest type on Android 7.x.
    private static final class Api26 {
        static Object build(AudioManager.OnAudioFocusChangeListener listener, Handler owner) {
            return new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
                    .setAudioAttributes(new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_MOVIE).build())
                    .setAcceptsDelayedFocusGain(true)
                    .setWillPauseWhenDucked(true)
                    .setOnAudioFocusChangeListener(listener, owner)
                    .build();
        }
        static int request(AudioManager manager, Object request) {
            return manager.requestAudioFocus((AudioFocusRequest) request);
        }
        static void abandon(AudioManager manager, Object request) {
            manager.abandonAudioFocusRequest((AudioFocusRequest) request);
        }
    }
}
