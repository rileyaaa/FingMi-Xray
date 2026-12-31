# SPDX-License-Identifier: GPL-3.0-only
# Extract the real host method bodies; no Android UI or pointer transfer runs.
import pathlib,re,sys
repo,out=sys.argv[1:]
out=pathlib.Path(out)
def read(path):
    return (pathlib.Path(repo) / path).read_text()
def method(text,name):
    rg=rf"(?ms)^    (?:public|protected|private) [^\n]*?\b{name}\([^\n]*\) \{{.*?^    \}}"
    found=list(re.finditer(rg,text))
    if len(found)!=1: raise ValueError((name,len(found)))
    return found[0].group()
tv="app/src/leanback/java/com/fingmi593/tv/"
pipe=read(tv+"TvPlaybackPipe.java")
activity=read("app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java")
pipeSrc="\n".join(method(pipe,n) for n in ["clearManualSelection","prefers","toggle","automaticLive"])
(out/"CatalogPipe.java").write_text("""package com.fingmi593.tv;
import android.content.Context;
final class CatalogPipe {
    private final Context host;
    int stops;
    private Object overrideOwner;
    private Boolean overrideEnabled;
    CatalogPipe(Context host){this.host=host;}
    private void stop(){stops++;}
"""+pipeSrc+"\n}\n")
def one(text):
    need=f"    private {text}"
    return next(x for x in activity.splitlines() if x.startswith(need))
fingmi_group=method(activity,"fingmiGroup")
activitySrc="\n".join([fingmi_group,method(activity,"fingmiIdentity"),one("Object fingmiLiveIdentity()"),method(activity,"retireLiveSource"),method(activity,"captureLiveSource"),method(activity,"fingmiLiveAuto")])
activitySrc=activitySrc.replace("        fingmiPipe.discardUncommittedPointer();", "        // Off-JVM runtime seam: no pointer has been started in this fixture.")
(out/"CatalogActivity.java").write_text("""package com.fingmi593.tv;
import com.fongmi.android.tv.bean.*;
import com.fongmi.android.tv.playback.live.*;
final class CatalogActivity {
    record LiveState(boolean isResolvedCatchup){}
    Group mGroup;
    Channel mChannel;
    LiveState mLive=new LiveState(false);
    final CatalogPipe fingmiPipe;
    final LiveSourceAdmission.Owner liveSources=new LiveSourceAdmission.Owner();
    CatalogActivity(CatalogPipe p){fingmiPipe=p;}
    void hideGuide(){}
    boolean effectiveChoice(){return fingmiPipe.prefers(fingmiLiveIdentity(),fingmiLiveAuto());}
    void manualToggle(){retireLiveSource();fingmiPipe.toggle(fingmiLiveIdentity(),fingmiLiveAuto());}
    LiveSourceAdmission.Ticket capture(Channel channel,boolean catchup){
        return capture(catchup?LivePlayRequest.catchup(channel,new EpgData(),0):LivePlayRequest.live(channel,0));
    }
    LiveSourceAdmission.Ticket capture(LivePlayRequest request){return captureLiveSource(request);}
"""+activitySrc+"\n}\n")
settings=read(tv+"TvXraySettings.java")
line=re.search(r"(?s)snapshot=new TvXrayStore.Value\(DraftInput.singleShare\(link.getText\(\)\),.*?fragment.isChecked\(\)\);",settings)[0]
(out/"DraftProjection.java").write_text("""package com.fingmi593.tv;
import com.fingmi593.policy.DraftInput;
final class DraftProjection {
    record Edit(String getText){}
    record Option(boolean isChecked){}
    static TvXrayStore.Value capture(Edit link,Edit pin,Edit groups,Edit channels,Option builtin,Option udp,Option fragment){
        TvXrayStore.Value snapshot;
        """+line+"""
        return snapshot;
    }
}
""")
