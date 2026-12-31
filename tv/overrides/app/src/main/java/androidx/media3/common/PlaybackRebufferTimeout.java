// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common;

import androidx.media3.common.util.Clock;
import androidx.media3.common.util.HandlerWrapper;
import java.util.Objects;

/** Application-looper no-progress timeout after this item has actually reached READY. */
public final class PlaybackRebufferTimeout implements Player.Listener {
    private final Clock clock;
    private Player owner;
    private MediaItem item;
    private int index;
    private HandlerWrapper handler;
    private Runnable tick, expired;
    private long serial, timeoutMs, lastProgress, position, buffered;
    private boolean ready, waiting;

    public PlaybackRebufferTimeout(Clock clock) { this.clock=Objects.requireNonNull(clock); }

    public void cancel() {
        serial++;
        Player old=owner;
        owner=null; item=null; ready=false; waiting=false;
        if(handler!=null && tick!=null)handler.removeCallbacks(tick);
        handler=null;tick=null;expired=null;
        if(old!=null)old.removeListener(this);
    }

    public void start(Player player,long timeoutMs,Runnable expired) {
        cancel();
        if(timeoutMs<=0)return;
        this.owner=Objects.requireNonNull(player);
        this.timeoutMs=timeoutMs;this.expired=Objects.requireNonNull(expired);
        handler=clock.createHandler(player.getApplicationLooper(),null);
        long ticket=serial;
        tick=()->{if(owner==player && serial==ticket)update();};
        player.addListener(this);
        update();
    }

    private void update() {
        Player player=owner;
        if(player==null)return;
        handler.removeCallbacks(tick);
        if(!player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)){
            item=null;ready=false;waiting=false;return;
        }
        MediaItem current=player.getCurrentMediaItem();
        int nextIndex=player.getCurrentMediaItemIndex();
        if(index!=nextIndex || !Objects.equals(item,current)){
            item=current;index=nextIndex;ready=false;waiting=false;
        }
        int state=player.getPlaybackState();
        if(state==Player.STATE_READY)ready=true;
        if(state==Player.STATE_IDLE || state==Player.STATE_ENDED || player.getPlayerError()!=null)ready=false;
        boolean stalled=ready && item!=null && state==Player.STATE_BUFFERING
                && player.getPlayWhenReady() && player.getPlaybackSuppressionReason()==Player.PLAYBACK_SUPPRESSION_REASON_NONE
                && player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM);
        if(!stalled){waiting=false;return;}
        long now=clock.elapsedRealtime();
        long p=player.getContentPosition(), b=player.getContentBufferedPosition();
        if(!waiting || p!=position || b!=buffered){lastProgress=now;position=p;buffered=b;waiting=true;}
        long elapsed=Math.max(0,now-lastProgress);
        if(elapsed>=timeoutMs){Runnable callback=expired;cancel();callback.run();return;}
        handler.postDelayed(tick,Math.min(1000,timeoutMs-elapsed));
    }

    @Override public void onEvents(Player player,Player.Events events) {
        if(player==owner)update();
    }
}
