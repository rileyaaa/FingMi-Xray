// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player;
import android.os.Handler;
import android.os.Looper;
import android.os.Message;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.util.Clock;
import androidx.media3.common.util.HandlerWrapper;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import java.util.*;
import java.lang.reflect.Proxy;

/** Actual stock SimpleBasePlayer + listeners. Only upstream/backend inputs and host dispatch are controlled. */
final class HostPlayer extends SimpleBasePlayer {
    private State fixture;
    final List<String> commands=new ArrayList<>();
    final List<String> events=new ArrayList<>();

    HostPlayer(MediaItem item){
        super(Looper.getMainLooper(),new HostClock());
        fixture=new State.Builder().setAvailableCommands(new Player.Commands.Builder()
                .add(COMMAND_PLAY_PAUSE).add(COMMAND_PREPARE).add(COMMAND_STOP)
                .add(COMMAND_GET_CURRENT_MEDIA_ITEM).build())
            .setPlaylist(List.of(new MediaItemData.Builder("period").setMediaItem(item).setDurationUs(50_000_000L).build()))
            .setCurrentMediaItemIndex(0)
            .setContentPositionMs(3210)
            .setPlaybackState(STATE_READY)
            .setPlayWhenReady(true,PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST).build();
        addListener(new Listener(){
            @Override public void onPlaybackStateChanged(int state){events.add("state:"+state);}
            @Override public void onPlayerError(PlaybackException failure){events.add("error:"+failure.errorCode);}
        });
        getPlaybackState(); // initialize stock state before the first backend input
    }
    @Override protected State getState(){return fixture;}
    @Override protected ListenableFuture<?> handleStop(){
        commands.add("stop");
        fixture=fixture.buildUpon().setPlaybackState(STATE_IDLE).setIsLoading(false).setPlayerError(null).build();
        return Futures.immediateVoidFuture();
    }
    @Override protected ListenableFuture<?> handleSetPlayWhenReady(boolean ready){
        commands.add(ready?"play":"pause");
        fixture=fixture.buildUpon().setPlayWhenReady(ready,PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST).build();
        return Futures.immediateVoidFuture();
    }
    @Override protected ListenableFuture<?> handlePrepare(){
        commands.add("prepare");
        fixture=fixture.buildUpon().setContentPositionMs(getCurrentPosition())
            .setPlaybackState(STATE_BUFFERING).setIsLoading(true).setPlayerError(null).build();
        return Futures.immediateVoidFuture();
    }
    void backendError(int code, Throwable cause){
        fixture=fixture.buildUpon().setContentPositionMs(getCurrentPosition())
            .setPlaybackState(STATE_IDLE).setIsLoading(false).setPlayerError(new PlaybackException(
            "synthetic terminal error",cause,code)).build();
        invalidateState();
    }
    void backendReplacement(MediaItem replacement){
        fixture=fixture.buildUpon()
            .setPlaylist(List.of(new MediaItemData.Builder("replacement-period").setMediaItem(replacement).setDurationUs(50_000_000L).build()))
            .setCurrentMediaItemIndex(0).setContentPositionMs(1010)
            .setPlaybackState(STATE_BUFFERING).setIsLoading(true).setPlayerError(null).build();
        invalidateState();
    }
    void backendBuffering(){
        fixture=fixture.buildUpon().setPlaybackState(STATE_BUFFERING).setIsLoading(true).setPlayerError(null).build();
        invalidateState();
    }
    void backendReady(){
        fixture=fixture.buildUpon().setPlaybackState(STATE_READY).setIsLoading(false).setPlayerError(null).build();
        invalidateState();
    }
    private static final class HostClock implements Clock {
        @Override public long currentTimeMillis(){return Looper.now();}
        @Override public long elapsedRealtime(){return Looper.now();}
        @Override public long uptimeMillis(){return Looper.now();}
        @Override public long nanoTime(){return Looper.now()*1_000_000L;}
        @Override public void onThreadBlocked(){}
        @Override public HandlerWrapper createHandler(Looper l,Handler.Callback callback){
            Handler queue=new Handler(l);
            Map<Integer,Runnable> pending=new HashMap<>();
            return (HandlerWrapper)Proxy.newProxyInstance(HostClock.class.getClassLoader(),new Class<?>[]{HandlerWrapper.class},(proxy,method,args)->switch(method.getName()){
                case "getLooper" -> l;
                case "hasMessages" -> pending.containsKey((Integer)args[0]);
                case "obtainMessage" -> new TestMessage((HandlerWrapper)proxy,(Integer)args[0],callback,queue,pending);
                case "sendMessageAtFrontOfQueue" -> {((TestMessage)args[0]).sendToTarget(); yield true;}
                case "post","postAtFrontOfQueue" -> queue.post((Runnable)args[0]);
                case "postDelayed" -> queue.postDelayed((Runnable)args[0],(Long)args[1]);
                case "removeCallbacks" -> {queue.removeCallbacks((Runnable)args[0]); yield null;}
                default -> throw new AssertionError("unimplemented host-only handler call: "+method.getName());
            });
        }
    }
    private record TestMessage(HandlerWrapper target,int what,Handler.Callback callback,Handler queue,Map<Integer,Runnable> pending)
            implements HandlerWrapper.Message {
        @Override public HandlerWrapper getTarget(){return target;}
        @Override public void sendToTarget(){
            Runnable r=()->{
                pending.remove(what);
                Message m=Message.obtain(); m.what=what; callback.handleMessage(m); m.recycle();
            };
            pending.put(what,r); queue.post(r);
        }
    }
}
