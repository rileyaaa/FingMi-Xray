package androidx.media3.ui;

import android.content.Context;
import android.graphics.Color;
import android.util.AttributeSet;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import androidx.media3.common.C;
import androidx.media3.common.Player;
import androidx.media3.common.util.Util;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.LongSupplier;
import java.util.function.Supplier;

/** Seek-only TV control for Live, VOD and Cast. The Web view drives the time bar when unbound. */
public final class PlayerSeekView extends LinearLayout implements Player.Listener, TimeBar.OnScrubListener {
    private final TextView position;
    private final TextView duration;
    private final DefaultTimeBar bar;
    private final TvSeekWindow window = new TvSeekWindow();
    private final Runnable update = this::refresh;
    private Player player;
    private LongSupplier supplied;
    private Supplier<BooleanSupplier> scrubGuardSupplier;
    private Consumer<Player> afterScrubSeek;
    private BooleanSupplier scrubAttempt;

    public PlayerSeekView(Context context) {
        this(context, null);
    }

    public PlayerSeekView(Context context, AttributeSet attributes) {
        super(context, attributes);
        setOrientation(HORIZONTAL);
        setGravity(Gravity.CENTER_VERTICAL);
        position = label("exo_position");
        bar = new DefaultTimeBar(context);
        bar.setId(mediaId("exo_progress"));
        bar.setFocusable(true);
        bar.addListener(this);
        addView(bar, new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1));
        duration = label("exo_duration");
    }

    private int mediaId(String name) {
        // Resolve the merged Media3 UI resource namespace; never hardcode application IDs.
        int id = getResources().getIdentifier(name, "id", getContext().getPackageName());
        if (id == 0) throw new IllegalStateException("Missing Media3 UI ID: " + name);
        return id;
    }

    private TextView label(String name) {
        TextView view = new TextView(getContext());
        view.setId(mediaId(name));
        view.setSingleLine();
        view.setTextColor(Color.WHITE);
        view.setText(Util.getStringForTime(0L));
        addView(view, new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT));
        return view;
    }

    public TimeBar getTimeBar() { return bar; }

    /** Drop the TV control overlay's unconfirmed seek before it loses focus. */
    public void cancelScrub() {
        boolean enabled = bar.isEnabled();
        window.interrupt();
        scrubAttempt = null;
        // Disabling can synchronously drop focus; discard the seek before notifying listeners.
        bar.setEnabled(false);
        if (player != null) refresh();
        else if (enabled) bar.setEnabled(true);
    }

    public void cancelScrubbing() { cancelScrub(); }

    public void setDisplayedDurationSupplier(LongSupplier durationSupplier) { setDurationSupplier(durationSupplier); }

    /** External browser progress must never overwrite a bound native player's timeline. */
    public void setExternalProgress(long positionMs, long bufferedMs, long durationMs) {
        if (player != null) return;
        long total = durationMs > 0 ? durationMs : 0;
        long now = Math.max(0, positionMs);
        if (total > 0) now = Math.min(now, total);
        long buffered = Math.max(now, bufferedMs);
        if (total > 0) buffered = Math.min(buffered, total);
        window.update(total, total > 0);
        bar.setDuration(total > 0 ? total : C.TIME_UNSET);
        bar.setEnabled(total > 0);
        updateLabel(duration, total);
        if (!window.scrubbing()) { updateLabel(position, now); bar.setPosition(now); }
        bar.setBufferedPosition(buffered);
    }

    public void setDurationSupplier(LongSupplier durationSupplier) {
        supplied = durationSupplier;
        refresh();
    }

    /** A native seek and any follow-up play belong to the attempt captured at gesture start. */
    public void setNativeScrubPolicy(Supplier<BooleanSupplier> supplier, Consumer<Player> afterSeek) {
        window.interrupt();
        scrubAttempt = null;
        scrubGuardSupplier = supplier;
        afterScrubSeek = afterSeek;
    }

    public void setPlayer(Player next) {
        if (next == player) {
            refresh();
            return;
        }
        if (player != null && isAttachedToWindow()) player.removeListener(this);
        removeCallbacks(update);
        window.bind(next);
        scrubAttempt = null;
        player = next;
        bar.setEnabled(false); // Cancel the previous gesture, also notifying PlaybackActivity.
        if (next == null) {
            bar.setEnabled(true); // The caller now owns browser-media progress and seeks.
            return;
        }
        if (isAttachedToWindow()) next.addListener(this);
        refresh();
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        if (player != null) player.addListener(this);
        refresh();
    }

    @Override protected void onVisibilityChanged(View changedView, int visibility) {
        super.onVisibilityChanged(changedView, visibility);
        refreshVisibility();
    }

    @Override protected void onWindowVisibilityChanged(int visibility) {
        super.onWindowVisibilityChanged(visibility);
        refreshVisibility();
    }

    private boolean displayed() {
        return getWindowVisibility() == VISIBLE && isShown();
    }

    private void refreshVisibility() {
        // A parent may hide the entire control row while playback continues.
        // Web media owns the unbound bar and its progress independently.
        if (player == null || !isAttachedToWindow()) return;
        if (displayed()) refresh();
        else {
            removeCallbacks(update);
            if (window.scrubbing()) cancelScrub();
        }
    }

    @Override protected void onDetachedFromWindow() {
        removeCallbacks(update);
        window.interrupt();
        scrubAttempt = null;
        if (player != null) player.removeListener(this);
        super.onDetachedFromWindow();
    }

    @Override public void onEvents(Player source, Player.Events events) {
        if (source != player) return;
        if (events.contains(Player.EVENT_MEDIA_ITEM_TRANSITION)) {
            window.interrupt();
            scrubAttempt = null;
            bar.setEnabled(false);
        }
        refresh();
    }

    private void syncWindow() {
        boolean readable = player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM);
        long total = readable ? supplied != null ? supplied.getAsLong() : player.getDuration() : C.TIME_UNSET;
        window.update(total, readable && player.isCommandAvailable(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM)
                && player.isCurrentMediaItemSeekable() && !player.isPlayingAd());
    }

    private void refresh() {
        removeCallbacks(update);
        if (player == null || !isAttachedToWindow()) return;
        syncWindow();
        bar.setEnabled(window.enabled());
        if (!displayed()) return;
        bar.setDuration(window.duration() == 0 ? C.TIME_UNSET : window.duration());
        updateLabel(duration, window.duration());
        boolean readable = player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM);
        long now = readable ? window.progress(player.getContentPosition()) : 0;
        if (!window.scrubbing()) {
            updateLabel(position, now);
            bar.setPosition(now);
        }
        bar.setBufferedPosition(readable ? window.buffer(player.getContentBufferedPosition(), now) : 0);
        if (player.isPlaying() || player.getPlaybackState() == Player.STATE_BUFFERING) postDelayed(update, 250);
    }

    private static void updateLabel(TextView view, long time) {
        String label = Util.getStringForTime(time);
        if (!label.contentEquals(view.getText())) view.setText(label);
    }

    @Override public void onScrubStart(TimeBar timeBar, long ms) {
        scrubAttempt = scrubGuardSupplier != null && player != null ? scrubGuardSupplier.get() : null;
        if (scrubAttempt == null) window.begin();
        else window.begin(scrubAttempt);
        onScrubMove(timeBar, ms);
    }

    @Override public void onScrubMove(TimeBar timeBar, long ms) {
        if (window.scrubbing()) position.setText(Util.getStringForTime(window.progress(ms)));
    }

    @Override public void onScrubStop(TimeBar timeBar, long ms, boolean cancelled) {
        BooleanSupplier attempt = scrubAttempt;
        scrubAttempt = null;
        Player targetPlayer = player;
        if (targetPlayer == null || !isAttachedToWindow()) {
            window.interrupt();
            return;
        }
        syncWindow();
        long target = window.end(ms, cancelled);
        if (target >= 0) {
            targetPlayer.seekTo(target);
            if (afterScrubSeek != null && player == targetPlayer && attempt != null && attempt.getAsBoolean()) {
                afterScrubSeek.accept(targetPlayer);
            }
        }
        refresh();
    }
}
