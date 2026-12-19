"""Offline Leanback opening/ending labels through exact stock click methods and skip policy."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

A="app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java"
C="app/src/main/java/com/fongmi/android/tv/"
W="app/src/leanback/java/com/fongmi/android/tv/ui/custom/CustomUpDownView.java"
FLAGS=("canEditSkipBounds","onOpeningAdd","onOpeningSub","onOpeningReset","setOpening","openingText",
       "onEndingAdd","onEndingSub","onEndingReset","setEnding","endingText")
KEYS=("play_op","play_ed","setting_auto","setting_off")
PINS="96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d"
JAR="m2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar"

def method(raw,name):
    matches=list(re.finditer(r"(?m)^    (?:private|public|protected) [a-zA-Z ]+\s"+
                             re.escape(name)+r"\([^\n]*\{",raw))
    if len(matches)!=1:raise ValueError("METHOD "+name)
    a=matches[0]
    end=raw.index("\n    }",a.end())
    return raw[a.start():end+6]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument("--gson", type=Path)
    p.add_argument("--expect-baseline-defect", action="store_true")
    opt=p.parse_args();r=opt.root.resolve(strict=True)
    jar=(opt.gson or r/JAR).resolve(strict=True)
    if hashlib.sha256(jar.read_bytes()).hexdigest()!=PINS:raise ValueError("LOCKED_GSON")
    raw=(r/A).read_text()
    a=FLAGS if opt.expect_baseline_defect else (*FLAGS,"skipText")
    stock="\n".join(method(raw,k) for k in a)
    wiring=re.findall(r"(?m)^        mBinding[.]control[.]action[.](?:opening|ending)[.]set(?:UpListener|DownListener|OnLongClickListener)\([^\r\n]+;$",raw)
    if len(wiring)!=6:raise ValueError("STOCK_TV_BINDING")
    history=(r/(C+"bean/History.java")).read_text()
    if map_one(history,r"public static final long AUTO_SKIP\s*=\s*(-?[0-9]+)L;")!="-1":raise ValueError("SENTINEL")
    auto=method(history,"isAutoSkip")
    locales=[]
    for f in ("values","values-zh-rTW","values-zh-rCN"):
        texts=ElementTree.parse(r/f"app/src/main/res/{f}/strings.xml")
        table={x.get("name"):x.text for x in texts.findall("string")}
        locales.append([table[x] for x in KEYS])
    literals="{"+",".join("{"+",".join(json.dumps(x,ensure_ascii=False) for x in row)+"}" for row in locales)+"}"
    with TemporaryDirectory(prefix="tv-oped-contract-") as tmp:
        c=Path(tmp)
        def file(name,data):
            q=c/name;q.parent.mkdir(exist_ok=True,parents=True);q.write_text(data,encoding="utf-8")
        file("androidx/media3/common/C.java","package androidx.media3.common; public class C { public static final long TIME_UNSET=Long.MIN_VALUE+1; }")
        file("com/fongmi/android/tv/bean/History.java","""package com.fongmi.android.tv.bean;
import androidx.media3.common.C;
public class History {public static final long AUTO_SKIP=-1L; private long op=-1,ed=-1;
 public long getOpening(){return op;} public long getEnding(){return ed;}
 public void setOpening(long x){op=x;} public void setEnding(long x){ed=x;}
"""+auto+"\n}")
        file("com/fongmi/android/tv/bean/Result.java","""package com.fongmi.android.tv.bean; import java.util.List;
public class Result {private final List<SkipSegment> s;public Result(List<SkipSegment> s){this.s=s;}
 public List<SkipSegment> getSkipSegments(){return s;}public boolean hasPosition(){return false;}public long getPosition(){return 0;}
}""")
        for n in ("bean/SkipSegment.java","playback/vod/VodSkipPolicy.java"):
            file("com/fongmi/android/tv/"+n,(r/(C+n)).read_text())
        file("com/fongmi/android/tv/ui/custom/CustomUpDownView.java",(r/W).read_text())
        raw_keys=(r/(C+"utils/KeyUtil.java")).read_text()
        names=("isActionDown","isUpKey","isDownKey")
        file("com/fongmi/android/tv/utils/KeyUtil.java","package com.fongmi.android.tv.utils; import android.view.KeyEvent; public class KeyUtil {"+ "".join(method(raw_keys,k) for k in names)+"}")
        file("android/content/Context.java","package android.content; public class Context {}")
        file("android/util/AttributeSet.java","package android.util; public interface AttributeSet {}")
        for n in ("NonNull","Nullable"):
            file("androidx/annotation/"+n+".java","package androidx.annotation; public @interface "+n+" {}")
        file("android/view/KeyEvent.java",KEYS_JAVA)
        file("com/google/android/material/textview/MaterialTextView.java",MATERIAL_JAVA)
        java=HARNESS.replace("%PURE_STOCK_METHODS%",stock).replace("%STOCK_WIRING%","\n".join(wiring)).replace("%LOCALES%",literals)
        file("com/fongmi/android/tv/playback/vod/Check.java",java)
        out=c/"compiled";out.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8","-cp",str(jar),"-d",str(out),*map(str,sorted(c.rglob("*.java")))],check=True)
        subprocess.run(["java","-cp",f"{out}:{jar}","com.fongmi.android.tv.playback.vod.Check",
                        "legacy" if opt.expect_baseline_defect else "candidate"], check=True)

def map_one(raw,pattern):
    hits=re.findall(pattern,raw)
    if len(hits)!=1:raise ValueError("SOURCE SHAPE")
    return hits[0]

KEYS_JAVA='''package android.view;
public class KeyEvent {public static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_DPAD_UP=19,KEYCODE_DPAD_DOWN=20,
 KEYCODE_CHANNEL_UP=166,KEYCODE_CHANNEL_DOWN=167,KEYCODE_PAGE_UP=92,KEYCODE_PAGE_DOWN=93,
 KEYCODE_MEDIA_PREVIOUS=88,KEYCODE_MEDIA_NEXT=87;
 private final int action,key;
 public KeyEvent(int action,int key){this.action=action;this.key=key;}
 public int getAction(){return action;}public int getKeyCode(){return key;}
}
'''

MATERIAL_JAVA='''package com.google.android.material.textview;
import android.content.Context;
import android.util.AttributeSet;
import android.view.KeyEvent;
public class MaterialTextView {
 public MaterialTextView(Context c){} public MaterialTextView(Context c,AttributeSet a){}
 private String value; private LongClick listener;
 public boolean dispatchKeyEvent(KeyEvent e){return false;}
 public void setText(String text){value=text;}
 public String getText(){return value;}
 public interface LongClick {boolean onLongClick(MaterialTextView view);}
 public void setOnLongClickListener(LongClick l){listener=l;}
 public boolean performLongClick(){return listener!=null&&listener.onLongClick(this);}
}
'''

HARNESS=r'''package com.fongmi.android.tv.playback.vod;
import com.fongmi.android.tv.bean.*;
import androidx.media3.common.C;
import android.content.Context;
import android.view.KeyEvent;
import com.fongmi.android.tv.ui.custom.CustomUpDownView;
import com.google.gson.Gson;
import java.util.List;
class Check {
 static class R {static class string{static final int play_op=0,play_ed=1,setting_auto=2,setting_off=3;}}
 static class Util {static String timeMs(long n){return String.format(java.util.Locale.ROOT,"%02d:%02d",n/60000,n%60000/1000);}}
 static class Binding {final Control control=new Control();}
 static class Control {final Action action=new Action();}
 static class Action {final CustomUpDownView opening=new CustomUpDownView(new Context()),ending=new CustomUpDownView(new Context());}
 class Vod {boolean ownsHistory(History h){return h==mHistory;}void setOpening(long x){mHistory.setOpening(x);}void setEnding(long x){mHistory.setEnding(x);}}
 final History mHistory=new History();final Vod mVod=new Vod();final Binding mBinding=new Binding();
 boolean owner=true,web=false;final String[] l;
 Check(String[] l){this.l=l; bind();}
 void bind(){
 %STOCK_WIRING%
 }
 boolean isFinishing(){return false;}boolean isDestroyed(){return false;}boolean isBindingOwner(){return owner;}boolean isWebPlaybackActive(){return web;}
 String getString(int id){return l[id];}
 %PURE_STOCK_METHODS%
 void render(){mBinding.control.action.opening.setText(openingText(mHistory.getOpening()));mBinding.control.action.ending.setText(endingText(mHistory.getEnding()));}
 String op(){return mBinding.control.action.opening.getText();}String ed(){return mBinding.control.action.ending.getText();}
 void key(int key){
  for(CustomUpDownView view:new CustomUpDownView[]{mBinding.control.action.opening,mBinding.control.action.ending}){
   if(!view.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN,key)))throw new AssertionError("DPAD_NOT_HANDLED");
   if(view.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_UP,key)))throw new AssertionError("DPAD_UP_CHANGED");
  }
 }
 void longOk(){if(!mBinding.control.action.opening.performLongClick()||!mBinding.control.action.ending.performLongClick())throw new AssertionError("LONG_OK_NOT_HANDLED");}
 static int checked;
 static void assertThat(boolean v,String name){if(!v)throw new AssertionError(name);checked++;}
 public static void main(String[] args){
  String[][] choices=%LOCALES%;
  Result route=new Result(List.of(
   new Gson().fromJson("{\"type\":\"opening\",\"start\":0,\"end\":6000}",SkipSegment.class),
   new Gson().fromJson("{\"type\":\"ending\",\"start\":30000}",SkipSegment.class)));
  for(String[] words:choices){
   Check x=new Check(words);x.render();String a=x.op(),b=x.ed();
   assertThat(VodSkipPolicy.startPositionMs(x.mHistory,route,0)==6000&&VodSkipPolicy.activeSegment(x.mHistory,route,31000).isToEnd(),"AUTO_SOURCE_POLICY");
   x.key(KeyEvent.KEYCODE_DPAD_DOWN);
   assertThat(VodSkipPolicy.startPositionMs(x.mHistory,route,0)==0&&VodSkipPolicy.activeSegment(x.mHistory,route,31000)==null,"OFF_SOURCE_POLICY");
   if(args[0].equals("legacy")){
    assertThat(a.equals(x.op())&&b.equals(x.ed()),"BASELINE_LOSES_MODE");
    continue;
   }
   assertThat(a.equals(words[0]+" · "+words[2])&&b.equals(words[1]+" · "+words[2]),"AUTO_EXPLICIT");
   assertThat(x.op().equals(words[0]+" · "+words[3])&&x.ed().equals(words[1]+" · "+words[3]),"OFF_EXPLICIT");
   x.key(KeyEvent.KEYCODE_DPAD_UP);assertThat(x.op().equals("00:01")&&x.ed().equals("00:01"),"MANUAL_TIME");
   x.longOk();assertThat(a.equals(x.op())&&b.equals(x.ed()),"LONG_OK_TO_AUTO");
   x.mHistory.setOpening(C.TIME_UNSET);x.mHistory.setEnding(C.TIME_UNSET);x.render();
   assertThat(a.equals(x.op())&&b.equals(x.ed()),"UNSET_IS_AUTO");
   x.owner=false;x.key(KeyEvent.KEYCODE_DPAD_DOWN);assertThat(a.equals(x.op())&&b.equals(x.ed()),"OLD_OWNER_CANNOT_EDIT");
   x.owner=true;x.web=true;x.key(KeyEvent.KEYCODE_DPAD_DOWN);assertThat(a.equals(x.op())&&b.equals(x.ed()),"WEB_CANNOT_EDIT_NATIVE_SKIP");
  }
  System.out.println("OP_ED_STOCK_JAVA_CONTROLS "+checked+"/"+checked+" "+args[0]+" (host only)");
 }
}
'''

if __name__=="__main__":
    main()
