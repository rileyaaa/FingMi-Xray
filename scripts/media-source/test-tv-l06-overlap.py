"""Actual ordinary Leanback guide click, same Java product state and pinned Gson.
No Android/package, network, native execution or privileged probes.
"""
from pathlib import Path
import re, runpy, subprocess
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
APP=ROOT/"app/src/main/java/com/fongmi/android/tv"
LEAN=ROOT/"app/src/leanback/java/com/fongmi/android/tv"
EXPECTED_BOUNDARY_OLD={
 "EXPIRED_SELECTED_ON_LIVE_ONLY_DOES_NOT_REQUEST FAIL",
 "EXPIRED_VISIBLE_HIGHLIGHT_CORRECTED FAIL",
 "NEW_CURRENT_LIVE_ONLY_REUSES_CURRENT_POSITION FAIL",
 "EXPIRED_OTHER_REPLAY_STARTS_NEW_POSITION FAIL",
 "NEW_CURRENT_WITH_REPLAY_CAPABILITY_REUSES_POSITION FAIL",
 "RETIRED_ROW_BETWEEN_ENTRY_AND_DISPATCH_REFUSED FAIL",
 "FUTURE_ROW_CONTROLLER_REFUSED FAIL",
 "NO_CURRENT_DOES_NOT_REUSE_EXPIRED_AIRING FAIL",
}

EXPECTED_OVERLAP_OLD={"ONLY_ONE_CURRENT_HIGHLIGHT FAIL","OVERLAP_REMAINS_VISIBLE_NOT_SELECTED FAIL",
              "NO_CATCHUP_DOES_NOT_ADMIT_OTHER_AIRING FAIL","OTHER_AIRING_OPENS_NEW_POSITION FAIL",
              "EXPLICIT_OTHER_HIGHLIGHTS_ONLY_ACTUAL_ROW FAIL","STABLE_PROVIDER_ORDER_FOR_TIE FAIL"}

def methods(source, signatures):
    projected=[]
    for signature in signatures:
        matches=re.findall(r"(?ms)^    "+re.escape(signature)+r" \{.*?^    \}",source)
        assert len(matches)==1, "Missing or ambiguous production projection: "+signature
        projected.append(matches[0])
    return "\n".join(projected)


def run(variant, env, generator, jar):
    with TemporaryDirectory(prefix="tv593-guide-click-") as scratch:
        root=Path(scratch); sources=dict(env["STUBS"])
        for rel in env["TARGETS"]:
            raw=(ROOT/"app/src/main/java"/rel).read_text()
            if rel==env["TARGETS"][0]:
                raw=generator["live_empty_guide_retry_data"](generator["live_guide_gap_times"](raw))
                if variant!="overlap_baseline":raw=generator["live_guide_single_airing"](raw)
            sources[rel]=raw
        fixture=(HERE/"l06-guide/overlap.java.in").read_text()
        channel=(APP/"bean/Channel.java").read_text()
        controller=(APP/"playback/live/LivePlaybackController.java").read_text()
        activity=(LEAN/"ui/activity/LiveActivity.java").read_text()
        adapter=(LEAN/"ui/adapter/EpgDataAdapter.java").read_text()
        fixture=fixture.replace("// CHANNEL_METHODS",methods(channel,("public void setData(Epg data)",
            "public Epg getData(ZoneId zoneId)","Epg getData(ZoneId zoneId, LocalDate day)","public List<Epg> getDataList()")))
        fixture=fixture.replace("// ADAPTER_METHODS",methods(adapter,("public void setSelected(EpgData selected)",
            "private void updateSelection(int position, EpgData selected)")))
        fixture=fixture.replace("// ACTIVITY_METHODS",methods(activity,("private Epg schedule(Channel channel)","public void onItemClick(EpgData item)")))
        signatures=("public void restoreCatchupSelection(Channel channel)","public boolean canResumePosition()",
            "public void selectGuideItem(Channel channel, EpgData item, long position)",
            "public boolean selectEpg(EpgData data, long startPositionMs)")
        if variant=="candidate":
            controller=generator["live_guide_click_airing"](controller)
            signatures+=("private boolean selectEpg(EpgData data, long startPositionMs, boolean sameAiring)",)
        fixture=fixture.replace("// CONTROLLER_METHODS",methods(controller,signatures))
        sources["com/fongmi/android/tv/bean/SyntheticOverlapChecks.java"]=fixture
        for rel,body in sources.items():
            path=root/rel; path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body)
        classes=root/"classes";classes.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
            "-Xlint:-options","-proc:none","-cp",str(jar),"-d",str(classes),*[str(root/x) for x in sources]],check=True,timeout=25)
        result=subprocess.run(["java","-cp",f"{classes}:{jar}","com.fongmi.android.tv.bean.SyntheticOverlapChecks",
                               *([] if variant=="overlap_baseline" else ["boundary"])],
                              capture_output=True,text=True,check=False,timeout=15)
        print(variant,flush=True)
        print(result.stdout,end="")
        if result.stderr:print(result.stderr,end="")
        failures={line for line in result.stdout.splitlines() if line.endswith(" FAIL")}
        if variant=="overlap_baseline":assert result.returncode==2 and failures==EXPECTED_OVERLAP_OLD,failures
        elif variant=="boundary_baseline":assert result.returncode==2 and failures==EXPECTED_BOUNDARY_OLD,failures
        else:assert result.returncode==0 and not failures,failures

if __name__=="__main__":
    env=runpy.run_path(str(HERE/"test-tv-l06-provider-timezone.py"))
    gen=runpy.run_path(str(HERE/"tv-source.py"))
    jar=env["pinned_gson"]()
    for mode in ("overlap_baseline","boundary_baseline","candidate"):run(mode,env,gen,jar)
