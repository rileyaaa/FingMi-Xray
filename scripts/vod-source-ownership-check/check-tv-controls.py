# SPDX-License-Identifier: GPL-3.0-only
"""Real TV VOD row bindings and Leanback focus callbacks with stale holder fixtures."""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
base = root / "app/src/main/java/com/fongmi/android/tv"
lean = root / "app/src/leanback/java/com/fongmi/android/tv/ui"
video = (lean / "activity/VideoActivity.java").read_text()
control = (base / "playback/vod/VodPlaybackController.java").read_text()


def methods(source, *names):
    result = []
    for name in names:
        found = re.findall(r"(?ms)^    (?:public |private |protected |static )*[\w<>]+ "
                           + re.escape(name) + r"\([^\n]*?\) \{.*?^    \}", source)
        if not found:
            raise ValueError(name)
        result.extend(found)
    return "\n".join(result)


def selected(name):
    start = video.index("mBinding." + name + ".addOnChildViewHolderSelectedListener")
    src = video[start:video.index("\n        });", start)]
    return src[src.index("public void onChild"):].replace("onChildViewHolderSelected", name)


def adapter(name, *extra):
    src = (lean / "adapter" / (name + "Adapter.java")).read_text()
    return methods(src, "addAll", "getItemCount", "onBindViewHolder", *extra)


def click(type_name):
    start = video.index("    public void onItemClick(" + type_name + " ")
    return video[start:video.index("\n    }",start)+6]


source = """
import java.util.*;
import java.util.function.*;
class Controls {
    @interface NonNull {}
    @interface Nullable {}
    record Flag(String getShow){boolean isSelected(){return false;}}
    record Episode(String getName){
        boolean isSelected(){return false;}
        String getDesc(){return "";}
    }
    record Result(Url getUrl){}
    static class Url {
        final List<String> values;
        int position;
        Url(int size){values=Collections.nCopies(size,"quality");}
        int getPosition(){return position;}
        void set(int value){position=Math.min(value,values.size()-1);}
        List<String> getValues(){return values;}
        String n(int pos){return values.get(pos);}
    }
    static class RecyclerView {
        static class ViewHolder {
            int index;
            int getBindingAdapterPosition(){return index;}
        }
    }
    static class ViewHolder extends RecyclerView.ViewHolder {
        final ViewHolder binding=this,text=this;
        Consumer<ViewHolder> click;
        ViewHolder(int index){this.index=index;}
        ViewHolder getRoot(){return this;}
        void setOnClickListener(Consumer<ViewHolder> action){click=action;}
        void setSelected(boolean on){} void setText(String text){} void setMaxWidth(int max){}
        void setNextFocusUpId(int id){} void setNextFocusDownId(int id){}
    }
    static class Adapter {
        final Controls listener,mListener;
        Adapter(Controls screen){listener=mListener=screen;}
        int nextFocusUp,nextFocusDown,maxWidth;
        void notifyDataSetChanged(){} void notifyItemRangeChanged(int start,int size){}
    }
    static class Flags extends Adapter {
        final List<Flag> mItems=new ArrayList<>();
        Flags(Controls screen){super(screen);}
""" + adapter("Flag","get") + """
    }
    static class Episodes extends Adapter {
        final List<Episode> mItems=new ArrayList<>();
        Episodes(Controls screen){super(screen);}
""" + adapter("Episode") + """
    }
    static class Quality extends Adapter {
        Result result;
        int position;
        Quality(Controls screen){super(screen);}
""" + adapter("Quality","onItemClick") + """
    }
    final Flags mFlagAdapter=new Flags(this);
    final Episodes mEpisodeAdapter=new Episodes(this);
    final Quality quality=new Quality(this);
    final Controls mBinding=this,episode=this,mVod=this,state=this,host=this;
    int page=-1;
    Object chosen;
    Result current;
    boolean pending;
    void setSelectedPosition(int pos){page=pos;}
    boolean isHostFinishing(){return false;}
    Result getQuality(){return current;}
    Object getPendingRequest(){return pending?this:null;}
    void selectFlag(Flag item){chosen=item;}
    void selectEpisode(Episode item){chosen=item;}
    void selectQuality(Result item){chosen=item;}
    boolean shouldEnterFullscreen(Episode item){return false;}
""" + selected("flag") + selected("array") + methods(control,"isCurrentResult") + """
""" + click("Flag") + click("Episode") + click("Result") + methods(video,"canSelectQuality") + """
    static boolean focus(int size,int pos,int adapter,boolean child){
        var c=new Controls();
        c.mFlagAdapter.addAll(Collections.nCopies(size,new Flag("source")));
        c.mEpisodeAdapter.addAll(Collections.nCopies(size,new Episode("episode")));
        var row=child?new ViewHolder(adapter):null;
        try {
            c.flag(null,row,pos,0);
            c.array(null,row,pos,0);
        } catch(IndexOutOfBoundsException crash){return false;}
        boolean focused=child&&pos==adapter;
        boolean validFlag=focused&&pos>=0&&pos<size;
        boolean validPage=focused&&size>20&&pos>=2&&(long)(pos-2)*20<size;
        return (c.chosen!=null)==validFlag&&c.page==(validPage?(pos-2)*20:-1);
    }
    static boolean click(String row,String event){
        var c=new Controls();
        var holder=new ViewHolder(1);
        var flag=new Flag("same");
        var episode=new Episode("same");
        c.current=new Result(new Url(2));
        c.quality.addAll(c.current);
        c.mFlagAdapter.addAll(List.of(flag,flag));
        c.mEpisodeAdapter.addAll(List.of(episode,episode));
        switch(row){
            case "flag"->c.mFlagAdapter.onBindViewHolder(holder,1);
            case "episode"->c.mEpisodeAdapter.onBindViewHolder(holder,1);
            case "quality"->c.quality.onBindViewHolder(holder,1);
        }
        switch(event){
            case "sameLabel","shorter"->{
                int count=event.equals("shorter")?1:2;
                c.mFlagAdapter.addAll(Collections.nCopies(count,new Flag("same")));
                c.mEpisodeAdapter.addAll(Collections.nCopies(count,new Episode("same")));
                c.current=new Result(new Url(count));
                c.quality.addAll(c.current);
            }
            case "detached"->holder.index=-1;
            case "out"->holder.index=2;
            case "pending"->c.pending=true;
            case "retired"->c.current=new Result(new Url(2));
        }
        holder.click.accept(holder);
        if(event.equals("normal"))return c.chosen==switch(row){
            case "flag"->flag;
            case "episode"->episode;
            default->c.current;
        };
        return c.chosen==null && c.current.getUrl().position==0 && c.quality.result.getUrl().position==0;
    }
    public static void main(String[] args) {
        int total=0,ok=0,clicks=0,passed=0;
        for(int count:List.of(0,1,2,20,21,40,41,120))
            for(int pos:List.of(-1,0,1,2,3,4,8,count,count-1,Integer.MAX_VALUE))
                for(int adapter:List.of(-1,pos,1))for(boolean child:List.of(true,false)){
                    total++;
                    if(focus(count,pos,adapter,child))ok++;
                }
        for(String row:List.of("flag","episode","quality"))
            for(String event:List.of("normal","sameLabel","shorter","detached","out","pending","retired")){
                if(!row.equals("quality")&&(event.equals("pending")||event.equals("retired")))continue;
                clicks++;
                if(click(row,event))passed++;else System.err.println("STALE_ROW "+row+" "+event);
            }
        System.out.printf("TV_VOD_ROWS focus=%d/%d click=%d/%d JVM%n",ok,total,passed,clicks);
        if(ok!=total||passed!=clicks)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Controls.java"
    path.write_text(source)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "Controls"], check=True)
