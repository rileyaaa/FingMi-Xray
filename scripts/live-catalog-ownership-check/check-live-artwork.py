# SPDX-License-Identifier: GPL-3.0-only
"""Real Leanback selection/adapter methods; deferred image callbacks and views are JVM doubles."""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
java = (root / 'app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java').read_text()
fields = re.findall(r"^    private (?:CustomTarget<Drawable> mArtworkTarget|String mArtworkLogo);", java, re.M)


def method(name):
    found = re.search(r"(?ms)^    (?:public|private) void " + name + r"\([^\n]*\) \{.*?^    \}", java)
    if not found:
        raise ValueError(name)
    return found[0]


names = ['renderChannelSelection', 'setArtwork', 'resetAdapter', 'renderLineSelection',
         'showInfo', 'setInfo', 'onXmlParsed']
if 'void clearArtwork(' in java:
    names.append('clearArtwork')
projection = """
import java.util.*;
class LiveArtwork {
    @interface NonNull {} @interface Nullable {}
    interface Transition<T> {}
    record Drawable(String id) {}
    static class Channel {
        String logo;
        Channel(String logo){this.logo=logo;}
        String getLogo(){return logo;}
        Group getGroup(){return null;} // The logo fixture has no open Favorites drawer.
        String getLine(){return "line";}
        String getNumber(){return "1";}
        String getShow(){return "Station";}
        int getLineVisible(){return View.VISIBLE;}
        void loadLogo(View widget){widget.logoValue=logo;}
    }
    static class CustomTarget<T> {
        public void onResourceReady(T d, Transition<? super T> t) {}
        public void onLoadFailed(Drawable d) {}
        public void onLoadCleared(Drawable d) {}
    }
    static class ImgUtil {
        static final List<CustomTarget<Drawable>> calls = new ArrayList<>();
        static final Map<CustomTarget<Drawable>,String> urls = new IdentityHashMap<>();
        static boolean inline;
        static void load(LiveArtwork host,String logo,CustomTarget<Drawable> target) {
            calls.add(target);
            urls.put(target,logo);
            if(inline) target.onResourceReady(new Drawable(logo),null);
        }
    }
    static class Glide {
        static Glide with(LiveArtwork host) { return new Glide(); }
        void clear(CustomTarget<Drawable> target) { target.onLoadCleared(null); }
    }
    static class App { static void post(Runnable r,int delay){} static void removeCallbacks(Runnable r){} }
    static class View {
        static final int GONE=8, VISIBLE=0;
        View logo=this, play=this, bottom=this, name=this, number=this;
        String logoValue;
        void setMaxEms(int i){}
        View control=this, action=this, line=this, widget=this, title=this, subtitle=this,player=this;
        Drawable artwork;
        void setDefaultArtwork(Drawable d) { artwork=d; }
        void setVisibility(int v){} void setText(String s){} void clear(){}
    }
    View mBinding=new View(),mGroupAdapter=new View(),mChannelAdapter=new View(),
        mEpgDataAdapter=new View(),mHides=new View();
    Channel mChannel;
    record Group() { boolean isKeep(){return false;} }
    Group mGroup;
    Runnable mR0;
    boolean destroyed, finishing;
    boolean isDestroyed() {return destroyed;}
    boolean isFinishing() {return finishing;}
    LiveArtwork mViewModel=this;
    int epgLoads;
    Object mParsedGuide,mRouteCatalog;
    boolean ownsGuide(){return true;}
    boolean allowLiveArtwork(){return true;}
    void refreshGuide(){epgLoads++;}
    void setR3Callback(){}
    void syncKeepLine(Channel c){}
    void setSelected(){throw new AssertionError("unrelated artwork must not repaint Favorites");}
    void cancelLiveInput(){}
""" + "\n".join(fields + [method(name) for name in names]) + """
    static int total, good;
    void expect(Drawable d) {
        total++;
        if(Objects.equals(mBinding.artwork,d)) good++;
    }
    static void deliver(CustomTarget<Drawable> target, Drawable d, int type) {
        if(type==0) target.onResourceReady(d,null);
        if(type==1) target.onLoadFailed(d);
        if(type==2) target.onLoadCleared(null);
    }
    static void exercise(int permutation, int priorType, int currentType) {
        LiveArtwork a=new LiveArtwork();
        ImgUtil.calls.clear();
        Channel first=new Channel("A"), second=new Channel("B");
        Drawable prior=new Drawable("stale"), now=new Drawable("active");
        a.renderChannelSelection(first);
        CustomTarget<Drawable> old=ImgUtil.calls.get(0);
        if(permutation==0) deliver(old,prior,0);
        a.renderChannelSelection(second);
        if(permutation==2) a.renderChannelSelection(first); // same object, new request
        CustomTarget<Drawable> target=ImgUtil.calls.get(ImgUtil.calls.size()-1);
        a.expect(null);
        deliver(target,now,currentType);
        a.expect(now);
        deliver(old,prior,priorType);
        a.expect(now);
        target.onLoadCleared(null);
        a.expect(null);
        target.onResourceReady(now,null); // same owner after lifecycle resume
        a.expect(now);
        a.resetAdapter();
        a.expect(null);
        deliver(target,now,priorType);
        a.expect(null);
    }
    static void assertThat(boolean value) {total++;if(value)good++;}
    static void changedLine(boolean show, int kind, boolean cached, boolean fromXml) {
        LiveArtwork a=new LiveArtwork();
        ImgUtil.inline=cached;
        ImgUtil.calls.clear();
        Channel row=new Channel(fromXml ? "" : "A");
        a.renderChannelSelection(row);
        CustomTarget<Drawable> old=ImgUtil.calls.get(0);
        Drawable stale=new Drawable("stale"), now=new Drawable("B");
        if(!cached) deliver(old,stale,0);
        // One merged Favorites object, but a different line owner or a late XML logo.
        row.logo="B";
        if(fromXml) a.onXmlParsed(true);
        else a.renderLineSelection(row,show);
        CustomTarget<Drawable> current=ImgUtil.calls.get(ImgUtil.calls.size()-1);
        assertThat(current!=old && "B".equals(ImgUtil.urls.get(current)));
        assertThat("B".equals(a.mBinding.logoValue) && a.epgLoads==2);
        a.expect(cached ? now : null);
        deliver(old,stale,kind);
        a.expect(cached ? now : null);
        if(!cached) deliver(current,now,0);
        deliver(old,stale,kind);
        a.expect(now);
        a.onXmlParsed(true);
        a.renderLineSelection(row,!show);
        assertThat(ImgUtil.calls.size()==2 && a.epgLoads==4); // same logo, no restart
        a.expect(now);
        row.logo=fromXml?"":"A";
        a.renderLineSelection(row,show);
        CustomTarget<Drawable> back=ImgUtil.calls.get(ImgUtil.calls.size()-1);
        assertThat(back!=old && back!=current && row.logo.equals(ImgUtil.urls.get(back)));
        deliver(back,new Drawable("returned"),0);
        deliver(old,stale,kind);
        deliver(current,now,kind);
        a.expect(new Drawable("returned"));
        a.resetAdapter();
        deliver(back,stale,kind);
        a.expect(null);
    }
    static void ignored(boolean finishing,boolean destroyed) {
        LiveArtwork a=new LiveArtwork();
        ImgUtil.inline=true;
        ImgUtil.calls.clear();
        Channel row=new Channel("current");
        a.renderChannelSelection(row);
        a.finishing=finishing;
        a.destroyed=destroyed;
        row.logo="changed";
        a.onXmlParsed(false);
        a.renderLineSelection(new Channel("other"),true);
        a.renderLineSelection(null,false);
        if(finishing||destroyed) {
            a.renderLineSelection(row,true);
            a.onXmlParsed(true);
        }
        assertThat(ImgUtil.calls.size()==1 && a.epgLoads==1 && "current".equals(a.mBinding.logoValue));
        a.expect(new Drawable("current"));
    }
    public static void main(String[] args) {
        for(int flow=0;flow<3;flow++) for(int old=0;old<3;old++) for(int now=0;now<2;now++)
            exercise(flow,old,now);
        for(boolean finishing : new boolean[]{false,true}) {
            LiveArtwork a=new LiveArtwork();
            ImgUtil.calls.clear();
            a.renderChannelSelection(new Channel("A"));
            a.finishing=finishing;
            a.destroyed=!finishing;
            for(int kind=0;kind<2;kind++) {
                deliver(ImgUtil.calls.get(0), new Drawable("late"), kind);
                a.expect(null);
            }
        }
        LiveArtwork a=new LiveArtwork();
        ImgUtil.inline=true;
        a.renderChannelSelection(new Channel("cached")); a.expect(new Drawable("cached"));
        a.renderChannelSelection(new Channel("other")); a.expect(new Drawable("other"));
        System.out.println("TV_LIVE_ARTWORK "+good+"/"+total+" JVM; deferred, cached, reset and ABA");
        int prior=good, before=total;
        boolean[] flags={false,true};
        for(boolean show:flags) for(int old=0;old<3;old++) for(boolean cached:flags)
            for(boolean xml:flags) changedLine(show,old,cached,xml);
        for(boolean finishing:flags) for(boolean destroyed:flags) ignored(finishing,destroyed);
        System.out.println("TV_LINE_ARTWORK "+(good-prior)+"/"+(total-before)+" JVM; line, late XML, retired owner and ABA");
        if(good!=total) System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    file = work / "LiveArtwork.java"
    file.write_text(projection)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-Xlint:all", "-Werror", "-d", temp, str(file)], check=True)
    subprocess.run(["java", "-cp", temp, "LiveArtwork"], check=True)
