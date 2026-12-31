#!/usr/bin/env python3
"""Exact subtitle request owner logic, with inert Media3 value-type doubles only."""
from pathlib import Path
import subprocess, tempfile
ROOT=Path(__file__).resolve().parents[2]
DUMMY_ITEM="""package androidx.media3.common; public final class MediaItem {
 public static final class SubtitleConfiguration {} }"""
DUMMY_SELECTION="""package androidx.media3.common; public final class TrackSelectionOverride {}"""
HARNESS=r"""
import androidx.media3.common.MediaItem.SubtitleConfiguration;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.exoplayer.text.SideloadedSubtitleRequests;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;
public class RequestOwners {
 static int checks;
 static void yes(boolean value) { checks++; if(!value) throw new AssertionError(checks); }
 record Reply(Object owner, TrackSelectionOverride value, boolean current) {}
 public static void main(String[] unused) {
  Object a=new Object(), b=new Object();
  Object[] current={a};
  var replies=new ArrayList<Reply>();
  var pending=new ArrayList<Consumer<TrackSelectionOverride>>();
  var requests=new SideloadedSubtitleRequests<Object>(owner->owner==current[0]);
  var config=new SubtitleConfiguration();
  var selected=new TrackSelectionOverride();
  SideloadedSubtitleRequests.Completion<Object> complete=(input,owner,value,active)->replies.add(new Reply(owner,value,active));
  yes(requests.add(config,true,a,(input,select,done)->{done.accept(selected); done.accept(null); return true;},complete));
  yes(replies.size()==1 && replies.get(0).value()==selected && replies.get(0).current());
  yes(!requests.add(config,true,b,(input,select,done)->{throw new AssertionError("stale admitted");},complete));
  yes(!requests.add(config,true,a,(input,select,done)->{done.accept(selected);return false;},complete));
  yes(replies.size()==1);
  yes(requests.add(config,false,a,(input,select,done)->{pending.add(done);return true;},complete));
  current[0]=b;
  pending.get(0).accept(selected);
  yes(replies.size()==2 && !replies.get(1).current());
  current[0]=a;
  yes(requests.add(config,false,a,(input,select,done)->{pending.add(done);return true;},complete));
  requests.clear();
  yes(replies.size()==3 && !replies.get(2).current() && replies.get(2).value()==null);
  pending.get(1).accept(selected);
  yes(replies.size()==3);
  yes(requests.add(config,true,a,(input,select,done)->{requests.clear();done.accept(selected);return true;},complete));
  yes(replies.size()==4 && !replies.get(3).current());
  try { requests.add(config,true,a,(input,select,done)->{pending.add(done);throw new IllegalStateException("synthetic");},complete); throw new AssertionError(); }
  catch(IllegalStateException expected){checks++;}
  pending.get(2).accept(selected);
  yes(replies.size()==4);
  // Returning from B to the original owner does not revive a cleared request.
  yes(requests.add(config,true,a,(input,select,done)->{pending.add(done);return true;},complete));
  current[0]=b; requests.clear(); current[0]=a;
  pending.get(3).accept(selected);
  yes(replies.size()==5 && !replies.get(4).current());
  System.out.println("TV598_SUBTITLE_REQUEST_HOST "+checks+" checks passed; inert value doubles, not Android");
 }
}
"""
with tempfile.TemporaryDirectory(prefix="tv598-requests-") as folder:
 root=Path(folder)
 sources=[]
 for name,body in {"androidx/media3/common/MediaItem.java":DUMMY_ITEM,
                   "androidx/media3/common/TrackSelectionOverride.java":DUMMY_SELECTION,
                   "RequestOwners.java":HARNESS}.items():
  target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(body);sources.append(target)
 sources.append(ROOT/"tv/overrides/app/src/main/java/androidx/media3/exoplayer/text/SideloadedSubtitleRequests.java")
 out=root/"classes"
 subprocess.run(["javac","--release","21","-proc:none","-d",str(out),*[str(p) for p in sources]],check=True)
 subprocess.run(["java","-cp",str(out),"RequestOwners"],check=True)
