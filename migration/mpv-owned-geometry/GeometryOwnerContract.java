// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;
import android.content.Context;
import android.view.Surface;
import androidx.media3.common.VideoGeometry;
import is.xyz.mpv.MPVLib;
import static is.xyz.mpv.MPVLib.MpvEvent.*;

public final class GeometryOwnerContract {
  private static int checks, wakes;
  private static void check(boolean ok, String why) { if(!ok) throw new AssertionError(why); checks++; }
  private static void event(MpvClient c,int kind,long entry) {
    c.onFileEvent(new MpvFileEventOwner.Event(kind,entry,0,0,null,0,0,()->{}));
  }
  private static void ready(MpvClient c,long entry) {
    check(c.loadFile(new String[]{"loadfile","fixture"},()->{}),"load");
    long id=MPVLib.commandId;
    event(c,MPV_EVENT_START_FILE,entry);event(c,MPV_EVENT_FILE_LOADED,entry);
    c.onCommandReply(id,0,entry);event(c,MPV_EVENT_PLAYBACK_RESTART,entry);
  }
  public static void main(String[] args) {
    VideoGeometry g=VideoGeometry.fromView(1920,1080,320,180,1280,720,2f,1f,100f,-50f);
    check(g!=null&&g.left==-220&&g.top==130&&g.right==2340&&g.bottom==850,"unclipped host rect");
    check(g.subtitleAspect==1280d/720,"baseline before gestures");
    check(g.equals(VideoGeometry.fromView(1920,1080,320,180,1280,720,2f,1f,100f,-50f)),"equal snapshot");
    check(VideoGeometry.fromView(0,1080,0,0,1280,720,1,1,0,0)==null,"unknown viewport");
    check(VideoGeometry.fromView(1920,1080,0,0,1280,720,Float.POSITIVE_INFINITY,1,0,0)==null,"infinite scale");
    check(VideoGeometry.fromView(1920,1080,0,0,1280,720,1,1,Float.MAX_VALUE,0)==null,"overflow pan");
    check(VideoGeometry.fromView(1920,1080,0,0,1280,720,0.00001f,1,0,0)==null,"collapsed rect");
    MpvClient c=new MpvClient(); Surface a=new Surface(),b=new Surface();
    check(c.create(new Context()),"create");c.setVideoFrameTracking(true);
    c.setVideoGeometry(g,()->wakes++);c.setVideoFrameTarget(a,640,360);ready(c,19);
    check(MPVLib.geometryCalls==0,"no confirmed attachment");c.attachSurface(a);long attach=MPVLib.surfaceId;
    c.onCommandReply(attach,0,71);long id=MPVLib.frameId,t=MPVLib.frameToken;
    check(MPVLib.geometryCalls==1&&MPVLib.frameAttach==attach&&MPVLib.frameEntry==19,"real owned geometry command");
    MPVLib.geometryActive=true;MPVLib.frameProperty=t+":640:360";
    check(!c.isVideoGeometrySubmitted(g),"publication before ACK");
    MPVLib.frameProperty="0:0:0";c.onCommandReply(id,0,0);
    check(!c.isVideoGeometrySubmitted(g),"ACK active but no frame");
    MPVLib.frameProperty=t+":640:360";MPVLib.geometryActive=false;
    check(!c.isVideoGeometrySubmitted(g),"frame without transform-active");
    MPVLib.geometryActive=true;c.onVideoFramePropertyChanged();
    check(c.isVideoGeometrySubmitted(g)&&wakes>0,"actual current geometry submitted");
    int n=MPVLib.geometryCalls;c.setVideoGeometry(g,()->wakes++);check(MPVLib.geometryCalls==n,"unchanged layout no new token");
    VideoGeometry h=VideoGeometry.fromView(1920,1080,320,180,1280,720,1.5f,1f,0,0);
    c.setVideoGeometry(h,()->wakes++);long id2=MPVLib.frameId,t2=MPVLib.frameToken;
    check(t2>t&&MPVLib.cancelToken==t,"same-size geometry change has new token");
    c.onCommandReply(id,0,0);c.onCommandReply(id2,0,0);
    check(!c.isVideoGeometrySubmitted(h)&&!c.isVideoGeometrySubmitted(g),"old receipt not new geometry");
    MPVLib.frameProperty=t2+":640:360";check(c.isVideoGeometrySubmitted(h),"new snapshot");
    MPVLib.geometryActive=false;c.onVideoFramePropertyChanged();
    check(!c.isVideoGeometrySubmitted(h)&&MPVLib.cancelToken==t2,"native fallback retires");
    MPVLib.geometryActive=true;check(!c.isVideoGeometrySubmitted(h),"old active cannot resurrect");
    c.setVideoFrameTarget(a,800,450);long resizeId=MPVLib.frameId,resize=MPVLib.frameToken;
    check(resize>t2,"size new owner");c.onCommandReply(resizeId,-12,0);MPVLib.frameProperty=resize+":800:450";
    check(!c.isVideoGeometrySubmitted(h),"failed geometry command");
    c.setVideoGeometry(g,()->wakes++);long oldId=MPVLib.frameId,old=MPVLib.frameToken;
    ready(c,20);long newId=MPVLib.frameId,fresh=MPVLib.frameToken;
    check(fresh>old&&MPVLib.frameEntry==20,"media renews geometry");
    c.onCommandReply(oldId,0,0);c.onCommandReply(newId,0,0);MPVLib.frameProperty=old+":800:450";
    check(!c.isVideoGeometrySubmitted(g),"old media receipt rejected");
    MPVLib.frameProperty=fresh+":800:450";check(c.isVideoGeometrySubmitted(g),"new media geometry");
    c.setVideoGeometry(null,null);check(!c.isVideoGeometrySubmitted(g)&&MPVLib.cancelToken==fresh,"clear owned geometry");
    check(MPVLib.frameToken>fresh,"ordinary frame path restored");
    c.setVideoGeometry(g,()->wakes++);long finalId=MPVLib.frameId,finalToken=MPVLib.frameToken;
    c.replaceSurface(b);c.setVideoFrameTarget(b,640,360);c.onCommandReply(finalId,0,0);
    MPVLib.frameProperty=finalToken+":800:450";check(!c.isVideoGeometrySubmitted(g),"old Surface rejected");
    c.destroy();check(!c.isVideoGeometrySubmitted(g),"session end");
    System.out.println("PASS_OWNED_GEOMETRY_JAVA checks="+checks);
  }
}
