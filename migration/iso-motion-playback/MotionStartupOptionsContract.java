package com.fongmi.android.tv.player.mpv;
import java.util.LinkedHashMap;
import java.util.Map;
final class MotionStartupOptionsContract {
  static int n;
  static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);n++;}
  public static void main(String[] args){
    Map<String,String> before=new LinkedHashMap<>(),after=new LinkedHashMap<>();
    before.put("video-sync","audio");after.put("motion-interpolation","30");
    MotionStartupOptions.apply(0,before::put,after::put);
    check(before.size()==1&&"audio".equals(before.get("video-sync")),"disabled preserves preinit");
    check(after.size()==1&&"30".equals(after.get("motion-interpolation")),"disabled preserves app-owned");
    for(int fps:new int[]{60,120}){
      before.clear();after.clear();before.put("vo","gpu-next");after.put("gpu-api","vulkan");
      MotionStartupOptions.apply(fps,before::put,after::put);
      for(Map<String,String> opts:java.util.Arrays.asList(before,after)){
        check(opts.size()==4,"only three motion options");
        check(Integer.toString(fps).equals(opts.get("motion-interpolation")),"requested interpolation rate");
        check("display-resample".equals(opts.get("video-sync")),"display sync required");
        check("0".equals(opts.get("display-fps-override")),"do not fake display refresh");
      }
      check("gpu-next".equals(before.get("vo"))&&"vulkan".equals(after.get("gpu-api")),"existing output unchanged");
    }
    for(int fps:new int[]{-1,1,59,121,240,241}){
      before.clear();after.clear();try{MotionStartupOptions.apply(fps,before::put,after::put);throw new AssertionError("invalid rate");}catch(IllegalArgumentException e){n++;}
      check(before.isEmpty()&&after.isEmpty(),"invalid rate no mutation");
    }
    System.out.println("PASS_MOTION_STARTUP_OPTIONS "+n+" NOT_NATIVE_RENDERER");
  }
}
