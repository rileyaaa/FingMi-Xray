// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import android.content.Context;
import android.net.Uri;
import androidx.media3.mpvplayer.MpvPlayerConfig;
import androidx.media3.mpvplayer.options.MpvOptions;
import androidx.media3.mpvplayer.options.MpvPerFileOptions;
import com.google.common.util.concurrent.ListenableFuture;
import is.xyz.mpv.MPVLib.MpvEvent;
import is.xyz.mpv.MPVLib.MpvEndFileReason;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutionException;

public final class GpuOutputContract {
  private static int checks;
  private static native void configure(String vo, String context, boolean supported, boolean configured);
  private static void check(boolean b, String label) {
    if (!b) throw new AssertionError(label);
    checks++;
  }
  private static void failed(ListenableFuture<Void> f, String label) throws Exception {
    try { f.get(); throw new AssertionError(label); }
    catch (ExecutionException e) { check(e.getCause() instanceof IllegalStateException, label); }
  }
  private static final class Queue implements MpvClient.NativeCommandQueue, MpvClient.NativeLongResultQueue {
    long id; String[] args; int result; int count;
    public int enqueue(long id, String[] args) { this.id=id; this.args=args.clone(); count++; return result; }
    public int enqueue(long id, String key, String[] args) { check(key.equals("playlist_entry_id"), "load result key"); return enqueue(id,args); }
  }
  private static void event(MpvClient c,int kind,long entry,int reason,long insert,int n) {
    c.onFileEvent(new MpvFileEventOwner.Event(kind,entry,reason,0,null,insert,n,()->{}));
  }
  private static void load(MpvClient c,Queue q,long entry) {
    check(c.loadFile(new String[]{"loadfile","file:///local"},()->{throw new AssertionError("load failure");}),"load accepted");
    c.onCommandReply(q.id,0,entry);
    event(c,MpvEvent.MPV_EVENT_START_FILE,entry,0,0,0);
    event(c,MpvEvent.MPV_EVENT_FILE_LOADED,entry,0,0,0);
  }
  private static Map<String,String> options(MpvOptions o,boolean preInit) {
    Map<String,String> values=new LinkedHashMap<>();
    MpvOptions.StringOptionWriter writer=(k,v)->{if(values.put(k,v)!=null)throw new AssertionError("duplicate option "+k);};
    if(preInit)o.applyPreInit(writer);else o.applyAppOwned(writer);
    return values;
  }
  private static void pair(Map<String,String> values,String vo,String api,String context,String label) {
    check(vo.equals(values.get("vo"))&&api.equals(values.get("gpu-api"))&&context.equals(values.get("gpu-context")),label);
  }
  public static void main(String[] args) throws Exception {
    System.load(args[0]);
    Queue q=new Queue(); MpvClient c=new MpvClient(q,q); MpvCommandDispatcher d=new MpvCommandDispatcher(c);
    MpvOptions o=new MpvOptions(new Context(),new MpvPlayerConfig());
    MpvGpuOutput initial=o.getConfiguredGpuOutput();
    check(initial!=null&&!initial.gpuNext&&!initial.vulkan,"initial pair");
    check(MpvGpuOutput.fromOptions("gpu","vulkan","android")==null,"incompatible pair rejected");
    configure("gpu","android",true,true);
    check(!d.canSetGpuOutput(initial),"no file unavailable");
    long entry=9007199254740993L; load(c,q,entry);
    configure("mediacodec_embed","android",true,true);
    check(!d.canSetGpuOutput(initial),"direct output unavailable");
    configure("gpu","android",false,true);
    check(!d.canSetGpuOutput(initial),"capability unavailable");
    configure("gpu","android",true,false);
    check(!d.canSetGpuOutput(initial),"unconfigured output unavailable");
    configure("gpu-next","android",true,true);
    check(!d.canSetGpuOutput(initial),"mismatched output unavailable");
    configure("gpu","android",true,true);
    check(d.canSetGpuOutput(initial),"configured actual output");
    o.deferVideoOutputUntilLoad("gpu",(k,v)->check(k.equals("vo")&&v.equals("null"),"deferred startup"));
    ListenableFuture<Void> f=d.setGpuOutput(initial,true,true,o::onGpuOutputApplied);long id=q.id;
    check(Arrays.equals(q.args,new String[]{"android-set-gpu-output-for-entry","yes","no",Long.toString(entry)}),"paired exact entry command");
    check(!f.isDone()&&Boolean.TRUE.equals(d.getPendingGpuOutput(true))&&d.getPendingGpuOutput(false)==null,"pending option only");
    pair(options(o,false),"gpu","opengl","android","no optimistic config");
    int count=q.count; failed(d.setGpuOutput(initial,false,true,o::onGpuOutputApplied),"concurrent rejected");
    check(q.count==count,"no concurrent native request");
    c.onCommandReply(id+77,0,0); check(!f.isDone(),"wrong receipt ignored");
    configure("gpu-next","android",true,true); c.onCommandReply(id,0,0); f.get();
    check(!d.isGpuOutputPending()&&!o.isVideoSharpnessSupported(),"successful commit and sharpness");
    pair(options(o,false),"gpu-next","opengl","android","confirmed app-owned pair");
    pair(options(o,true),"gpu-next","opengl","android","confirmed preinit pair");
    MpvPerFileOptions per=new MpvPerFileOptions();o.addPerFileOptions(Uri.parse("file:///local"),null,per);
    pair(per.values,"gpu-next","opengl","android","confirmed per-file pair");
    check("no".equals(per.values.get("hwdec"))&&"keep".equals(per.values.get("other")),"unrelated options preserved");
    f=d.setGpuOutput(o.getConfiguredGpuOutput(),false,true,o::onGpuOutputApplied); id=q.id;
    check(Boolean.TRUE.equals(d.getPendingGpuOutput(false)),"vulkan pending");c.onCommandReply(id,-12,0);failed(f,"failed receipt");
    pair(options(o,false),"gpu-next","opengl","android","failed switch retains confirmed pair");
    q.result=-12;failed(d.setGpuOutput(o.getConfiguredGpuOutput(),false,true,o::onGpuOutputApplied),"enqueue failure");q.result=0;
    check(!d.isGpuOutputPending(),"enqueue failure clears pending");
    f=d.setGpuOutput(o.getConfiguredGpuOutput(),false,true,o::onGpuOutputApplied);id=q.id;
    load(c,q,entry+1); check(f.isCancelled(),"replace cancels pending");c.onCommandReply(id,0,0);
    pair(options(o,false),"gpu-next","opengl","android","late receipt cannot commit");
    f=d.setGpuOutput(o.getConfiguredGpuOutput(),false,true,o::onGpuOutputApplied);id=q.id;
    event(c,MpvEvent.MPV_EVENT_END_FILE,entry+1,MpvEndFileReason.MPV_END_FILE_REASON_REDIRECT,entry+2,1);
    check(f.isCancelled(),"redirect cancels pending");c.onCommandReply(id,0,0);
    event(c,MpvEvent.MPV_EVENT_START_FILE,entry+2,0,0,0);event(c,MpvEvent.MPV_EVENT_FILE_LOADED,entry+2,0,0,0);
    f=d.setGpuOutput(o.getConfiguredGpuOutput(),false,true,o::onGpuOutputApplied);id=q.id;
    check(q.args[3].equals(Long.toString(entry+2)),"redirect child bound");c.clearPendingRequests();
    check(f.isCancelled()&&!d.isGpuOutputPending(),"shutdown cancels");c.onCommandReply(id,0,0);
    pair(options(o,false),"gpu-next","opengl","android","shutdown receipt ignored");
    o.onNativeSessionEnded();pair(options(o,true),"gpu-next","opengl","android","confirmed pair survives native recreation");
    System.out.println("PASS_MPV_GPU_OUTPUT_LOCAL checks="+checks);
  }
}
