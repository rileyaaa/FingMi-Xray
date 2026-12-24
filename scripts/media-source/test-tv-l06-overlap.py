"""Ordinary TV EPG overlap and replay selection with real generated Java and
publisher-locked Gson. Media and UI boundaries are local doubles; no Android,
network, Xray or protected playback is executed.
"""
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
APP=ROOT/"app/src/main/java/com/fongmi/android/tv"
EXPECTED_OLD={"ONLY_ONE_CURRENT_HIGHLIGHT FAIL","OVERLAP_REMAINS_VISIBLE_NOT_SELECTED FAIL",
              "NO_CATCHUP_DOES_NOT_ADMIT_OTHER_AIRING FAIL","OTHER_AIRING_OPENS_NEW_POSITION FAIL",
              "EXPLICIT_OTHER_HIGHLIGHTS_ONLY_ACTUAL_ROW FAIL","STABLE_PROVIDER_ORDER_FOR_TIE FAIL"}

def methods(source, signatures):
    projected=[]
    for signature in signatures:
        matches=re.findall(r"(?ms)^    "+re.escape(signature)+r" \{.*?^    \}",source)
        assert len(matches)==1, "Missing or ambiguous production projection: "+signature
        projected.append(matches[0])
    return "\n".join(projected)

def run(variant, env, projection, jar):
    with TemporaryDirectory(prefix="tv593-guide-overlap-") as scratch:
        root=Path(scratch)
        sources=dict(env["STUBS"])
        for rel in env["TARGETS"]:
            text=(ROOT/"app/src/main/java"/rel).read_text()
            if rel==env["TARGETS"][0]:
                text=projection(text)
            sources[rel]=text
        fixture=(HERE/"l06-guide/overlap.java.in").read_text()
        channel=(APP/"bean/Channel.java").read_text()
        controller=(APP/"playback/live/LivePlaybackController.java").read_text()
        adapter=(ROOT/"app/src/leanback/java/com/fongmi/android/tv/ui/adapter/EpgDataAdapter.java").read_text()
        fixture=fixture.replace("// CHANNEL_METHODS",methods(channel,("public void setData(Epg data)",
            "Epg getData(ZoneId zoneId, LocalDate day)","public List<Epg> getDataList()")))
        fixture=fixture.replace("// ADAPTER_METHODS",methods(adapter,("public void setSelected(EpgData selected)",
            "private void updateSelection(int position, EpgData selected)")))
        fixture=fixture.replace("// CONTROLLER_METHODS",methods(controller,("public void restoreCatchupSelection(Channel channel)",
            "public boolean canResumePosition()","public void selectGuideItem(Channel channel, EpgData item, long position)",
            "public boolean selectEpg(EpgData data, long startPositionMs)")))
        sources["com/fongmi/android/tv/bean/SyntheticOverlapChecks.java"]=fixture
        for rel,text in sources.items():
            file=root/rel; file.parent.mkdir(parents=True,exist_ok=True);file.write_text(text)
        classes=root/"classes";classes.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                        "-Xlint:-options","-proc:none","-cp",str(jar),"-d",str(classes),
                        *[str(root/x) for x in sources]],check=True,timeout=25)
        result=subprocess.run(["java","-cp",f"{classes}:{jar}","com.fongmi.android.tv.bean.SyntheticOverlapChecks"],
                              check=False,capture_output=True,text=True,timeout=15)
        print(variant)
        print(result.stdout,end="")
        if result.stderr: print(result.stderr,end="")
        failures={line for line in result.stdout.splitlines() if line.endswith(" FAIL")}
        if variant=="baseline":
            assert result.returncode==2 and failures==EXPECTED_OLD,failures
        else:
            assert result.returncode==0 and not failures,failures

if __name__=="__main__":
    env=runpy.run_path(str(HERE/"test-tv-l06-provider-timezone.py"))
    generator=runpy.run_path(str(HERE/"tv-source.py"))
    base=lambda source:generator["live_empty_guide_retry_data"](generator["live_guide_gap_times"](source))
    jar=env["pinned_gson"]()
    run("baseline",env,base,jar)
    run("candidate",env,lambda source:generator["live_guide_single_airing"](base(source)),jar)
