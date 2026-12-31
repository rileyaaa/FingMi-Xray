"""TV ordinary source selection and wallpaper regressions.
Run: python3 -I -B scripts/media-source/source-settings-owner/check.py
Requires JDK17+ and Python 3.10+, no Android SDK, credentials or network.
It is a JVM/source/file-state contract; not an Android rendering or permission receipt.
"""
from pathlib import Path
import re, runpy, shutil, subprocess, tempfile
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LEAN = ROOT / "app/src/leanback/java/com/fongmi/android/tv"
MAIN = ROOT / "app/src/main/java/com/fongmi/android/tv"

def method(source, name):
    match = re.search(r'^    (?:public|private) (?:void|boolean) '+name+r'\(', source, re.M)
    assert match, name
    start = source.index('{',match.start()); i=start+1; depth=1
    while depth:
        depth+=(source[i]=='{')-(source[i]=='}'); i+=1
    return source[match.start():i]

def write_tree(folder, files):
    for name, body in files.items():
        p=folder/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(body)

def run(out, sources, harness):
    classes=out/"classes"; classes.mkdir()
    sources=[str(p) for p in sources]+[str(HERE/(harness+".java"))]
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-encoding","UTF-8","-d",str(classes),*sources],check=True,cwd=out)
    subprocess.run(["java","-cp",str(classes),harness],check=True,cwd=out)

def project_settings(source, view):
    choose=re.search(r'    private boolean isBuiltIn\([^\n]+\) \{[^}]+\}',view)
    assert choose
    call="isBuiltIn(mode,type)" if "int type" in choose.group() else "isBuiltIn(mode)"
    return """package test;
import android.view.View;import com.fongmi.android.tv.R;import com.fongmi.android.tv.api.config.*;
import com.fongmi.android.tv.bean.Config;import com.fongmi.android.tv.bean.History;import com.fongmi.android.tv.impl.Callback;import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.event.ConfigEvent;import com.fongmi.android.tv.utils.*;
public class WallSettings {
 private final Object[] fileConfigOwner=new Object[3];
 private int sourceUiType=-1; private void retireSourceProgress(){sourceUiType=-1;}
 public int ok,errors; public boolean isFinishing(){return false;} public boolean isDestroyed(){return false;}
 private Callback getCallback(int type){return new Callback(){public void success(){ok++;} public void error(String msg){errors++;}};}
 public void normalDefault(){setWallDefault(null);} public void refresh(){setWallRefresh(null);}
 private static final int[] WALL_PAPERS={0,1,2,3,4}; private static final int TYPE_RES=0;
 public boolean builtIn(int mode,int type){return """+call+""";}
"""+choose.group()+"\n"+"\n".join(method(source,n) for n in ("setConfig","load","setWallDefault","setWallRefresh"))+"\n}"

def project_lifecycle(s):
    field="private boolean resumed;" if "private boolean resumed;" in s else ""
    return '''
import java.io.File;
class Playback {
 static final int VISIBLE=1,GONE=2;
 interface NonNull {}
 interface LifecycleOwner{}
 static class Uri {static Uri fromFile(File f){return new Uri();}}
 static class MediaItem{static MediaItem fromUri(Uri u){return new MediaItem();}}
 static class Player{static final int REPEAT_MODE_ALL=3;}
 static class ExoPlayer {
  int count, stops, clears, prepares, plays;boolean playing, intent, released;
  static class Builder{Builder(Object context){}ExoPlayer build(){return new ExoPlayer();}}
  void setRepeatMode(int value){}void mute(){}
  boolean isPlaying(){return playing;}int getMediaItemCount(){return count;}
  void stop(){stops++;playing=false;}void clearMediaItems(){clears++;count=0;}
  void setMediaItem(MediaItem m){count=1;}void setPlayWhenReady(boolean v){intent=v;}void prepare(){prepares++;}
  void play(){plays++;intent=true;}void pause(){intent=false;playing=false;}
 }
 static class PlayerView{ExoPlayer player;int visibility;void setPlayer(ExoPlayer p){player=p;}void setVisibility(int n){visibility=n;}int getVisibility(){return visibility;}}
 static class GifDrawable{boolean active=true,recycled;void pause(){active=false;}void start(){active=true;}void stop(){active=false;}void recycle(){recycled=true;}}
 static class Image {void setImageDrawable(Object d){}}
 static class Binding{Image image=new Image();}
 Binding binding=new Binding();GifDrawable drawable;PlayerView video;ExoPlayer player;
 '''+field+'''
 Object getContext(){return this;}Object cache(){return null;}void loadImage(){}
 void ensureVideoView(){if(video==null)video=new PlayerView();}
 GifDrawable gif(File f){return new GifDrawable();}
 void loadTestVideo(){loadVideo(new File("test"));}
 void loadTestGif(){loadGif(new File("test"));}
 void reset(){stop();}
'''+ '\n'.join(method(s,n).replace('@NonNull ','') for n in ('stop','loadVideo','loadGif','ensurePlayer','hasVideo','onResume','onPause'))+'\n}'

def main():
    data=runpy.run_path(str(HERE/"fixtures.py"))
    stage=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))
    settings=(LEAN/"ui/activity/SettingActivity.java").read_text()
    wall=stage["tv_wallpaper_view"]((MAIN/"ui/custom/CustomWallView.java").read_text())
    with tempfile.TemporaryDirectory(prefix="tv-source-settings-owner-") as tmp:
        work=Path(tmp)
        pick=work/"picker"; pick.mkdir()
        fixtures=data["PICKER"]
        key="com/fongmi/android/tv/ui/activity/SettingActivity.java"
        fixtures[key]=fixtures[key] % "\n".join(method(settings,f"on{t}{e}") for t in ("Vod","Live","Wall") for e in ("","Edit"))
        fixtures["com/fongmi/android/tv/ui/dialog/BaseAlertDialog.java"]=(MAIN/"ui/dialog/BaseAlertDialog.java").read_text()
        write_tree(pick,fixtures)
        run(pick,list(pick.rglob("*.java"))+[LEAN/"ui/dialog/ConfigDialog.java"],"PickerHarness")

        wallpaper=work/"wallpaper";wallpaper.mkdir()
        fixtures=data["WALL"]
        fixtures["test/WallSettings.java"]=project_settings(settings,wall)
        fixtures["com/fongmi/android/tv/bean/History.java"]=runpy.run_path(str(HERE/"store-fixture.py"))["history_class"](ROOT,"com.fongmi.android.tv.bean")
        src=MAIN/"api/config"
        fixtures["com/fongmi/android/tv/api/config/WallConfig.java"]=stage["wall_config"]((src/"WallConfig.java").read_text())
        fixtures["com/fongmi/android/tv/api/config/BaseConfig.java"]=stage["tv_live_station_base"](stage["tv_backup_source_base"](stage["vod_commit_base"]((src/"BaseConfig.java").read_text())))
        write_tree(wallpaper,fixtures)
        run(wallpaper,list(wallpaper.rglob("*.java")),"WallHarness")

        life=work/"lifecycle";life.mkdir()
        (life/"Playback.java").write_text(project_lifecycle(wall))
        run(life,[life/"Playback.java"],"LifecycleHarness")
    subprocess.run(["python3","-I","-B",str(HERE/"wall-row-check.py")],check=True,timeout=15)
    subprocess.run(["python3","-I","-B",str(HERE/"progress-check.py")],check=True,timeout=15)
    print("TV_SOURCE_SETTINGS_OWNER_HOST_COMPLETE")
if __name__=="__main__":
    main()
