package androidx.media3.mpvplayer.nativebridge;

import java.util.concurrent.atomic.AtomicLong;
import is.xyz.mpv.MPVLib.MpvEvent;

final class MotionControlContract {
  static int n;
  static void check(boolean ok, String why) { if (!ok) throw new AssertionError(why); ++n; }
  static MpvFileEventOwner.Event event(int type, long entry) {
    return new MpvFileEventOwner.Event(type, entry, 0, 0, "", 0, 0, () -> {});
  }
  static void load(MpvFileEventOwner owner, long request, long entry) {
    owner.begin(request); owner.acknowledge(request, 0, entry);
    owner.event(event(MpvEvent.MPV_EVENT_START_FILE, entry));
    owner.event(event(MpvEvent.MPV_EVENT_FILE_LOADED, entry));
  }
  public static void main(String[] args) {
    MpvFileEventOwner owner = new MpvFileEventOwner();
    MpvMotionControl control = new MpvMotionControl(owner);
    AtomicLong surface = new AtomicLong(1);
    check(control.begin(1, 1, 60)==null, "no owner");
    load(owner, 11, 21);
    check(control.begin(0, 1, 60)==null && control.begin(1, 0, 60)==null && control.begin(1, 1, 30)==null, "invalid ticket");
    MpvMotionControl.Ticket t = control.begin(1, 101, 60);
    MpvMotionControl.State ready = control.read(surface::get, () -> "21:60:1:ready:101:59940");
    check(t != null && ready != null, "valid state");
    check(!control.confirmed(t, 1, ready), "publication before reply");
    check(!control.acknowledge(t,1,false) && !control.confirmed(t,1,ready), "failed command");
    check(control.acknowledge(t,1,true), "native success accepted");
    check(control.confirmed(t,1,ready) && ready.effectiveCap()==59.94f, "renderer config confirmed");
    for (String raw : new String[]{"21:60:1:ready:0:59940","21:60:1:ready:102:59940","21:120:1:ready:101:59940","21:60:1:error:101:59940","21:60:0:unsupported:101:0","21:60:0:ready:101:0","21:60:1:disabled:101:0"}) {
      check(!control.confirmed(t,1,control.read(surface::get,()->raw)), "wrong renderer receipt "+raw);
    }
    for (String raw : new String[]{"20:60:1:ready:101:0","21:60:2:ready:101:0","21:60:1:bogus:101:0","21:60:1:ready:-1:0","21:60:1:ready:101:60001","21:241:1:ready:101:0","21:60:1:ready:101:-1","","21:60:1:ready:101"})
      check(control.read(surface::get,()->raw)==null, "malformed or foreign snapshot "+raw);
    for (String phase : new String[]{"ready","source","idle","active","paused"})
      check(control.confirmed(t,1,control.read(surface::get,()->"21:60:1:"+phase+":101:0")), "configured phase "+phase);
    check(!control.confirmed(t,2,ready), "surface rebuild invalidates receipt");
    check(!control.acknowledge(t,2,true), "surface rebuild invalidates command");
    check(control.read(surface::get,()->{surface.set(2);return "21:60:1:ready:101:0";})==null, "surface changed during read");
    load(owner, 12, 22);
    check(!control.acknowledge(t,1,true) && !control.confirmed(t,1,ready), "old file receipt rejected");
    check(control.read(surface::get,()->"21:60:1:ready:101:0")==null, "old native entry rejected");
    MpvMotionControl.Ticket next=control.begin(2,102,120);
    owner.event(event(MpvEvent.MPV_EVENT_END_FILE,21));
    check(control.acknowledge(next,2,true) && control.confirmed(next,2,control.read(surface::get,()->"22:120:1:ready:102:60000")), "current receipt after old end event");
    check(control.read(surface::get,()->{load(owner,13,23);return "22:120:1:ready:102:60000";})==null, "load changed during read");
    MpvMotionControl.Ticket off=control.begin(2,103,0);
    check(control.acknowledge(off,2,true) && control.confirmed(off,2,control.read(surface::get,()->"23:0:0:disabled:103:0")), "off confirmed by disabled state");
    check(!control.confirmed(off,2,control.read(surface::get,()->"23:0:1:ready:103:0")), "off must really be disabled");
    owner.invalidate();
    check(!control.acknowledge(off,2,true) && control.read(surface::get,()->{throw new AssertionError("read after release");})==null, "release invalidates receipt");
    MpvMotionControl.Settings s=MpvMotionControl.Settings.parse("0","audio","59.94");
    check(s!=null && s.target(60).fps==60 && s.target(60).sync.equals("display-resample") && s.target(60).display.equals("0"), "real enable options");
    check(s.target(0).sync.equals("audio") && s.target(0).display.equals("59.94"), "restore captured options");
    check(MpvMotionControl.Settings.parse("60","audio","NaN")==null && MpvMotionControl.Settings.parse("241","audio","0")==null, "invalid option snapshots");
    check(ready.equals(MpvMotionControl.State.parse("21:60:1:ready:101:59940")) && !ready.equals(MpvMotionControl.State.parse("21:60:1:active:101:59940")), "listeners distinguish renderer state");
    System.out.println("PASS_MOTION_CONTROL_OWNER "+n+" NOT_ANDROID_OR_GPU_RUNTIME");
  }
}
