// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import android.net.Uri;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Tracks;
import androidx.media3.mpvplayer.audio.MpvAudioFocusManager;
import androidx.media3.mpvplayer.core.MpvPlaybackState;
import androidx.media3.mpvplayer.media.MpvMediaLoader;
import androidx.media3.mpvplayer.media.MpvSubtitleController;
import is.xyz.mpv.MPVLib;
import java.lang.reflect.Proxy;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class OwnerContract implements MpvEventAdapter.PlayerEventHost, MpvMediaLoader.Host {
  static final int START = 6, LOADED = 8, END = 7;
  static final long A = (1L << 40) + 10, B = A + 1, C = A + 2, D = A + 3;
  static int checks;
  static native void emit(int kind, long entry, int reason, int error, String detail,
      long insertId, int insertCount);
  final ArrayDeque<Runnable> looper = new ArrayDeque<>();
  final List<String> hits = new ArrayList<>();
  final List<Long> requests = new ArrayList<>();
  final List<Long> ordinary = new ArrayList<>();
  final MediaItem item = new MediaItem(Uri.parse("file:///same-clear-fixture.wav"));
  final MpvClient client;
  final MpvCommandDispatcher dispatcher;
  final MpvMediaLoader loader;
  final MpvEventAdapter adapter;
  int enqueueError, failures, snapshot, trackUpdates, legacyEvents, legacyEnds, invalidations;
  boolean released, reenter;
  String[] command;

  OwnerContract() {
    client = new MpvClient((id, args) -> { ordinary.add(id); command = args; return 0; },
        (id, key, args) -> {
          check("playlist_entry_id".equals(key), "native result key");
          requests.add(id); command = args; return enqueueError;
        });
    dispatcher = new MpvCommandDispatcher(client);
    loader = new MpvMediaLoader(client, dispatcher, new MpvPlaybackState(),
        new MpvSubtitleController(), new MpvAudioFocusManager(), new MpvPlaybackErrorFactory(client),
        (uri, mime, opts) -> opts.set("start", "1"), this);
    MpvEventAdapter.PropertyEventHost properties = (MpvEventAdapter.PropertyEventHost)
        Proxy.newProxyInstance(getClass().getClassLoader(),
            new Class<?>[]{MpvEventAdapter.PropertyEventHost.class}, (obj, method, args) -> {
              if (method.getName().equals("readTracks")) return new Tracks(++snapshot);
              if (method.getName().equals("onTrackPropertyChanged")) { trackUpdates++; return true; }
              if (method.getReturnType() == boolean.class) return false;
              return null;
            });
    adapter = new MpvEventAdapter(this, properties, client::onCommandReply, () -> {}, client);
    MPVLib.addObserver(adapter);

  }

  static void check(boolean ok, String name) {
    if (!ok) throw new AssertionError(name);
    checks++;
  }
  long load() { loader.load(item, 0); return requests.get(requests.size() - 1); }
  void drain() { while (!looper.isEmpty()) looper.remove().run(); }
  void ack(long request, int error, long entry) { MPVLib.eventCommandReply(request,error,entry); }
  void send(int kind, long entry) { emit(kind,entry,0,0,null,0,0); }
  void redirect(long entry, long first, int count) { emit(END,entry,5,0,null,first,count); }
  void expect(String... values) { check(hits.equals(Arrays.asList(values)), "events " + hits + " expected " + Arrays.toString(values)); hits.clear(); }
  void close() { MPVLib.removeObserver(adapter); }

  public void runOnPlayerLooper(Runnable r) { if (!released) looper.add(() -> { if (!released) r.run(); }); }
  public void runOnPlayerLooperAfterRelease(Runnable r) { looper.add(r); }
  public void invalidateState() { invalidations++; }
  public void onStartFile() { hits.add("START"); if (reenter) { reenter=false; load(); } }
  public void onFileLoaded(Tracks tracks) { hits.add("LOADED:" + tracks.id); }
  public void onEndFile(int reason, int error, String detail) { hits.add("END:"+reason+":"+error+":"+detail); }
  public void onSeek() { hits.add("SEEK"); }
  public void onPlaybackRestart(Double positionSeconds) { hits.add("RESTART"); }
  public void onShutdown() { hits.add("SHUTDOWN"); }
  public boolean hasActiveMpvFile() { return false; }
  public void expectProgrammaticEndFile() {}
  public boolean isPlayWhenReady() { return false; }
  public void clearPlayerError() {}
  public void resetSeekState() {}
  public void resetCurrentMediaState() {}
  public void invalidatePlayerState() {}
  public void fail(PlaybackException error) { failures++; hits.add("FAIL:" + error.getMessage()); }

  public static void main(String[] args) {
    System.load(args[0]);
    OwnerContract t = new OwnerContract();
    long a=t.load(), b=t.load();
    check(a!=b, "different request IDs for same URI");
    check(Arrays.equals(t.command,new String[]{"loadfile",t.item.uri.toString(),"replace","-1","%5%start=%1%1"}), "loadfile argument preservation");
    t.send(START,A); t.send(LOADED,0); t.send(END,A); t.ack(a,-12,A); t.drain(); t.expect();
    check(t.failures==0 && !t.client.hasLastFailure(),"old ACK cannot fail new load");
    t.send(START,B); t.send(LOADED,0); t.drain(); t.expect();
    int captured=t.snapshot;
    t.ack(b,0,B); t.drain(); t.expect("START","LOADED:"+captured);
    MPVLib.eventProperty("track-list"); t.drain(); check(t.trackUpdates==1,"owned track update");
    MPVLib.event(START); MPVLib.event(LOADED); MPVLib.eventEndFile(0,0,null); t.drain(); t.expect();
    t.send(LOADED,0); t.drain(); t.expect();
    emit(END,B,4,-13,"fixture",0,0); t.send(END,B); t.drain(); t.expect("END:4:-13:fixture");
    long r=t.load();
    t.send(START,A); t.redirect(A,C,2); t.send(START,B); t.send(LOADED,0); t.send(END,B);
    t.send(START,D); t.send(LOADED,0); int redirSnapshot=t.snapshot;
    t.ack(r,0,A); t.drain(); t.expect("START","START","LOADED:"+redirSnapshot);
    t.send(END,D); t.drain(); t.expect("END:0:0:null");
    r=t.load(); t.ack(r,0,A); t.send(START,A); t.redirect(A,Long.MAX_VALUE,2);
    t.send(START,Long.MAX_VALUE); t.send(LOADED,0); t.drain(); t.expect("START","END:5:0:null");
    r=t.load(); t.ack(r,0,A); t.send(START,A); t.redirect(A,C,1); t.send(START,C); t.redirect(C,D,1);
    t.send(START,D); t.send(LOADED,0); captured=t.snapshot; t.drain(); t.expect("START","START","START","LOADED:"+captured);
    MPVLib.eventProperty("track-list"); int oldTrackUpdates=t.trackUpdates;
    long s=t.load(); t.drain(); check(t.trackUpdates==oldTrackUpdates,"old queued track snapshot rejected");
    t.ack(s,0,B); t.send(START,B); t.send(LOADED,0); captured=t.snapshot; t.drain(); t.expect("START","LOADED:"+captured);
    long pending=t.load(); check(t.loader.cancelFileEvents(),"pending load visible despite idle host");
    check(t.dispatcher.stop() && "stop".equals(t.command[0]),"ordinary stop submitted");
    t.ack(pending,0,A); t.send(START,A); t.send(LOADED,0); t.send(END,A); t.drain(); t.expect();
    check(!t.loader.cancelFileEvents(),"cancel idempotent");
    r=t.load(); t.ack(r,-12,0); t.drain(); t.expect("FAIL:load:-12");
    t.ack(r,-12,0); t.drain(); t.expect();
    r=t.load(); t.ack(r,0,0); t.drain(); t.expect("FAIL:load:-12");
    t.enqueueError=-12; t.load(); t.expect("FAIL:load:-12"); t.enqueueError=0;
    r=t.load(); for(int i=0;i<65;i++) t.send(START,A+i); t.ack(r,0,B); t.drain(); t.expect("FAIL:load:-1");
    r=t.load(); t.ack(r,0,A); t.send(START,A); t.drain(); t.expect("START");
    t.send(24,0); t.send(LOADED,0); t.send(END,A); t.drain(); t.expect("FAIL:load:-1");
    r=t.load(); t.reenter=true; t.send(START,A); t.send(LOADED,0); t.send(END,A); t.ack(r,0,A); t.drain(); t.expect("START");
    long newer=t.requests.get(t.requests.size()-1); t.ack(newer,0,B); t.send(START,B); t.send(LOADED,0); captured=t.snapshot; t.drain(); t.expect("START","LOADED:"+captured);
    final int[] seek={0}; check(t.dispatcher.seekTo(2500,ok->{if(ok)seek[0]++;}),"ordinary seek submitted");
    MPVLib.eventCommandReply(t.ordinary.get(t.ordinary.size()-1),0,0); t.drain(); check(seek[0]==1,"ordinary seek ACK preserved");
    r=t.load(); t.ack(r,0,C); t.send(START,C); t.released=true; t.loader.cancelFileEvents(); t.client.clearPendingRequests();
    t.drain(); t.expect(); t.send(1,0); t.drain(); t.expect("SHUTDOWN");
    t.close();
    System.out.println("PASS_MPV_OWNER_ACTUAL_CONSUMERS_SYNTHETIC_JNI checks="+checks);
  }
}
