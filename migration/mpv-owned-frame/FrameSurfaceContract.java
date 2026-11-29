// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.video;
import android.view.Surface;
import androidx.media3.common.util.Size;
import androidx.media3.mpvplayer.nativebridge.MpvClient;
import is.xyz.mpv.MPVLib;

/** Exercise the actual Surface consumer while the bridge owns the file events. */
public final class FrameSurfaceContract {
  public static void run(MpvClient c, Surface a) {
    MpvNativeSurface target=new MpvNativeSurface(c,()->true);
    target.beginRegistrationChange();
    target.setSurfaceSize(new Size(640,360));
    target.setSurface(a);
    c.onCommandReply(MPVLib.surfaceId,0,81);
    int calls=MPVLib.frameCalls;
    if(target.getSubmittedFrameToken()!=0) throw new AssertionError("registration pending");
    target.endRegistrationChange();
    if(MPVLib.frameCalls!=calls+1) throw new AssertionError("actual target must request after registration");
    long old=MPVLib.frameToken;
    c.onCommandReply(MPVLib.frameId,0,0);
    MPVLib.frameProperty=old+":640:360";
    if(target.getSubmittedFrameToken()!=old) throw new AssertionError("actual target receipt");
    target.beginRegistrationChange();
    if(target.getSubmittedFrameToken()!=0) throw new AssertionError("old registration receipt");
    target.setSurface(a); target.endRegistrationChange();
    if(MPVLib.frameToken<=old || target.getSubmittedFrameToken()!=0) throw new AssertionError("same object must request new token");
    long next=MPVLib.frameToken;
    target.setSurfaceSize(new Size(800,450));
    if(MPVLib.frameToken<=next || target.getSubmittedFrameToken()!=0) throw new AssertionError("size must retire token");
    target.beginRegistrationChange(); target.setSurface(null); target.onNativeSessionEnded();
    if(target.getSubmittedFrameToken()!=0) throw new AssertionError("ended session receipt");
    System.out.println("PASS_OWNED_FRAME_SURFACE actual_consumer_checks=7");
  }
}
