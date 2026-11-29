// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;
import android.content.Context;
import android.view.Surface;
import is.xyz.mpv.MPVLib;
import static is.xyz.mpv.MPVLib.MpvEvent.*;

public final class FrameOwnerContract {
  static int checks;
  static void check(boolean ok, String reason) {
    if (!ok) throw new AssertionError(reason);
    checks++;
  }
  static void event(MpvClient c, int kind, long entry) {
    c.onFileEvent(new MpvFileEventOwner.Event(kind,entry,0,0,null,0,0,()->{}));
  }
  static void ready(MpvClient c,long entry) {
    check(c.loadFile(new String[]{"loadfile","fixture"},()->{}),"load queued");
    long load=MPVLib.commandId;
    event(c,MPV_EVENT_START_FILE,entry);
    event(c,MPV_EVENT_FILE_LOADED,entry);
    c.onCommandReply(load,0,entry);
    event(c,MPV_EVENT_PLAYBACK_RESTART,entry);
  }
  static long received(MpvClient c, Surface s, int w, int h) {
    return c.getSubmittedVideoFrameToken(s,w,h);
  }
  public static void main(String[] args) {
    MpvClient c = new MpvClient(); Surface a = new Surface(), b = new Surface();
    check(c.create(new Context()),"create"); c.setVideoFrameTracking(true);
    c.setVideoFrameTarget(a,640,360); ready(c,10);
    check(MPVLib.frameCalls==0,"must wait for attached wid");
    check(c.attachSurface(a),"attach"); long attach=MPVLib.surfaceId;
    check(MPVLib.frameCalls==0,"attach enqueue is not confirmation");
    c.onCommandReply(attach,0,71);
    long id=MPVLib.frameId, token=MPVLib.frameToken;
    check(MPVLib.frameCalls==1 && MPVLib.frameAttach==attach && MPVLib.frameWid==71 && MPVLib.frameEntry==10,"actual owner forwarded");
    check(received(c,a,640,360)==0,"enqueue is not rendered");
    MPVLib.frameProperty=token+":640:360"; c.onVideoFramePropertyChanged();
    check(received(c,a,640,360)==0,"publication before command reply not accepted");
    MPVLib.frameProperty="0:0:0"; c.onCommandReply(id,0,0);
    check(received(c,a,640,360)==0,"command success is not rendered");
    MPVLib.frameProperty=token+":640:361"; c.onVideoFramePropertyChanged();
    check(received(c,a,640,360)==0,"wrong dimensions");
    MPVLib.frameProperty=token+":640:360"; c.onVideoFramePropertyChanged();
    check(received(c,a,640,360)==token,"exact actual publication");
    MPVLib.frameProperty="0:0:0";
    check(received(c,a,640,360)==0,"fresh native read invalidates cached receipt");
    // Resize A->B->A has a different token even on the same Java Surface.
    c.setVideoFrameTarget(a,800,450); long resized=MPVLib.frameId, rtoken=MPVLib.frameToken;
    c.setVideoFrameTarget(a,640,360); long newId=MPVLib.frameId,newToken=MPVLib.frameToken;
    check(newToken>rtoken && rtoken>token,"resize ABA has fresh tokens");
    c.onCommandReply(resized,0,0); MPVLib.frameProperty=token+":640:360"; c.onVideoFramePropertyChanged();
    check(received(c,a,640,360)==0,"old size callback cannot match");
    c.onCommandReply(newId,0,0); check(received(c,a,640,360)==0,"old same-size publication rejected");
    MPVLib.frameProperty=newToken+":640:360"; check(received(c,a,640,360)==newToken,"new size receipt");
    // Registration rebind of the same object, independent of native attach.
    c.setVideoFrameTarget(null,0,0); check(MPVLib.cancelToken==newToken,"cancel exact old token");
    c.setVideoFrameTarget(a,640,360); long rebind=MPVLib.frameId,rebindToken=MPVLib.frameToken;
    check(rebindToken>newToken && MPVLib.frameAttach==attach,"same binding new registration token");
    c.onCommandReply(rebind,0,0); check(received(c,a,640,360)==0,"old registration publication rejected");
    // Replacing the real native Surface retires the old request before admission.
    check(c.replaceSurface(b),"replace"); c.setVideoFrameTarget(b,640,360); long attachB=MPVLib.surfaceId;
    c.onCommandReply(rebind,0,0); check(received(c,b,640,360)==0,"old attach reply ignored");
    c.onCommandReply(attachB,0,72); long frameB=MPVLib.frameId,tB=MPVLib.frameToken;
    check(MPVLib.frameAttach==attachB && MPVLib.frameWid==72,"new attach forwarded");
    c.onCommandReply(frameB,0,0); MPVLib.frameProperty=tB+":640:360";
    check(received(c,b,640,360)==tB,"new binding submission");
    check(c.loadFile(new String[]{"loadfile","next"},()->{}),"replace media"); long load=MPVLib.commandId;
    check(received(c,b,640,360)==0,"media change retires prior receipt");
    int calls=MPVLib.frameCalls; event(c,MPV_EVENT_PLAYBACK_RESTART,10);
    c.onCommandReply(load,0,20); event(c,MPV_EVENT_START_FILE,20); event(c,MPV_EVENT_FILE_LOADED,20);
    check(MPVLib.frameCalls==calls,"loaded not yet restarted");
    event(c,MPV_EVENT_PLAYBACK_RESTART,20); long nextId=MPVLib.frameId, next=MPVLib.frameToken;
    check(MPVLib.frameEntry==20 && next>tB,"next media own token");
    c.onCommandReply(nextId,0,0); check(received(c,b,640,360)==0,"old media property ignored");
    MPVLib.frameProperty=next+":640:360"; check(received(c,b,640,360)==next,"next media frame");
    c.onFileEvent(new MpvFileEventOwner.Event(MPV_EVENT_END_FILE,20,2,0,null,30,2,()->{}));
    check(received(c,b,640,360)==0,"redirect retires old entry"); calls=MPVLib.frameCalls;
    event(c,MPV_EVENT_START_FILE,999); event(c,MPV_EVENT_FILE_LOADED,999); event(c,MPV_EVENT_PLAYBACK_RESTART,999);
    check(MPVLib.frameCalls==calls,"unowned redirect child ignored");
    event(c,MPV_EVENT_START_FILE,31); event(c,MPV_EVENT_FILE_LOADED,31); event(c,MPV_EVENT_PLAYBACK_RESTART,31);
    long childId=MPVLib.frameId, child=MPVLib.frameToken;
    check(MPVLib.frameEntry==31 && child>next,"real redirect child token");
    c.onCommandReply(childId,0,0); MPVLib.frameProperty=child+":640:360";
    check(received(c,b,640,360)==child,"redirect child receipt");
    event(c,MPV_EVENT_SEEK,31); check(received(c,b,640,360)==0,"seek retires old receipt");
    event(c,MPV_EVENT_PLAYBACK_RESTART,31); long seekId=MPVLib.frameId, seek=MPVLib.frameToken;
    check(seek>child,"restart issues new request");
    c.onCommandReply(seekId,-12,0); MPVLib.frameProperty=seek+":640:360";
    check(received(c,b,640,360)==0,"failed command not rendered");
    c.cancelFileEvents(); check(received(c,b,640,360)==0,"stop retires");
    ready(c,40); long stopId=MPVLib.frameId, stop=MPVLib.frameToken;
    check(c.destroy(),"destroy"); c.onCommandReply(stopId,0,0); MPVLib.frameProperty=stop+":640:360";
    check(received(c,b,640,360)==0,"old session reply ignored");
    MpvClient nextClient=new MpvClient(); nextClient.create(new Context()); nextClient.setVideoFrameTracking(true);
    nextClient.setVideoFrameTarget(a,640,360); nextClient.attachSurface(a); nextClient.onCommandReply(MPVLib.surfaceId,0,71);
    ready(nextClient,40); long freshId=MPVLib.frameId, fresh=MPVLib.frameToken;
    check(fresh>stop,"process-wide fresh token"); nextClient.onCommandReply(freshId,0,0);
    check(received(nextClient,a,640,360)==0,"old session property ignored");
    androidx.media3.mpvplayer.video.FrameSurfaceContract.run(nextClient,new Surface());
    System.out.println("PASS_OWNED_FRAME_JAVA checks="+checks);
  }
}
