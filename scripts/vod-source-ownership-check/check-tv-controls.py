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
url = (base / "bean/Url.java").read_text()
value = (base / "bean/Value.java").read_text()
adapter_src = (base / "gson/UrlAdapter.java").read_text()
request = (base / "playback/vod/VodPlayRequest.java").read_text()
playback = (base / "playback/PlaybackResult.java").read_text()
result = (base / "bean/Result.java").read_text()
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
    record Flag(String getShow){
        String getFlag(){return getShow;} boolean isSelected(){return false;}
    }
    record Episode(String getName){
        boolean isSelected(){return false;}
        String getDesc(){return "";}
        String getUrl(){return getName;}
    }
    static class TextUtils {
        static boolean isEmpty(String s){return s==null||s.isEmpty();}
        static boolean equals(String a,String b){return Objects.equals(a,b);}
    }
    static class C {static final long TIME_UNSET=-1;}
    static class Source {static boolean isPush(String value){return value.startsWith("push://");}}
    static class Result {
        String flag,msg;
        Url url;
        List<Episode> resolvedEpisodes;
        Result(Url url){this.url=url;}
        int getCode(){return 0;}
""" + methods(result,"getFlag","getUrl","getResolvedEpisodes","hasMsg","getMsg","setUrl") + """
    }
    static class Value {
        String n,v;
        Value(String value){this("",value);}
        Value(String name,String value){n=name;v=value;}
        Value trans(){return this;}
""" + methods(value,"create","getN","getV","setV") + """
    }
    static class Url {
        List<Value> values;
        int position;
        Url(){}
        Url(int size){for(int i=0;i<size;i++)add("q"+i,"item"+i);}
""" + methods(url,"create","getValues","getPosition") + url[url.index("    public String v()"):] + """
    record Cell(String getAsString){}
    static class JsonArray extends ArrayList<Cell>{}
""" + methods(adapter_src,"convert") + """
""" + playback[playback.index("public record PlaybackResult"):] + """
    static """ + request[request.index("public final class VodPlayRequest"):] + """
    static class Delivery {
        Delivery state=this,host=this;
        VodPlayRequest request;
        Episode episode=new Episode("test");
        String delivered;
        boolean isHostFinishing(){return false;}
        VodPlayRequest getPendingRequest(){return request;}
        Episode findEpisode(VodPlayRequest req){return episode;}
        void redirectPush(String target){delivered="redirect";}
        void resolveEpisodes(Result result,VodPlayRequest req){delivered="episodes";}
        void applyPlaybackState(Result r,VodPlayRequest req){}
        void renderPlaybackResult(Result r,Episode ep){}
        long startPositionMs(){return 0;}
        void startPlayback(Result r,long start,Episode ep){delivered=r.getUrl().v();}
        final Delivery preloader=this;
        void update(Result result){}
""" + methods(control,"onPlaybackResult","cannotApply","applyPlaybackResult") + """
""" + control[control.index("    private boolean redirectPush(Result"):control.index("    public void redirectPush(String")] + """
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
    static boolean resolved(int cells,int pos,boolean episodes){
        var c=new Controls();
        var data=new JsonArray();
        for(int i=0;i<cells;i++)data.add(new Cell((i%2==0?"q":"item")+(i/2)));
        var delivery=new Delivery();
        var item=new Result(c.convert(data));
        if(episodes)item.resolvedEpisodes=List.of(delivery.episode);
        var req=VodPlayRequest.create("site",new Flag("test"),delivery.episode,false,pos,C.TIME_UNSET);
        delivery.request=req;
        try{
            delivery.onPlaybackResult(new PlaybackResult<>(req,item));
            int index=Math.max(0,Math.min(pos,cells/2-1));
            String expected=episodes?"episodes":cells<2?"":"item"+index;
            return expected.equals(delivery.delivered)&&item.getUrl().getPosition()==index;
        }catch(IndexOutOfBoundsException error){return false;}
    }
    static boolean invalid(int pos,boolean missing){
        var item=new Result(new Url(2));
        var url=item.getUrl();
        if(missing)url.getValues().set(1,null);
        url.position=pos;
        try{
            if(!url.v().isEmpty()||!url.n(pos).isEmpty())return false;
            item.setUrl("updated");
            return item.getUrl().v().equals("updated")&&url.v(0).equals("item0")
                    &&(missing||url.v(1).equals("item1"));
        }catch(IndexOutOfBoundsException|NullPointerException error){return false;}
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
        int checks=0,matches=0;
        for(int cells=0;cells<=9;cells++)for(int position:List.of(Integer.MIN_VALUE,-1,0,1,2,6,Integer.MAX_VALUE))
            for(boolean episodes:List.of(false,true)){
                checks++;
                if(resolved(cells,position,episodes))matches++;
            }
        for(int pos:List.of(Integer.MIN_VALUE,-1,1,2,Integer.MAX_VALUE)){
            checks++;
            if(invalid(pos,pos==1))matches++;
        }
        System.out.printf("TV_VOD_URLS %d/%d JVM; empty, odd, resolved and malformed quality rows%n",matches,checks);
        if(ok!=total||passed!=clicks||matches!=checks)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Controls.java"
    path.write_text(source)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "Controls"], check=True)
