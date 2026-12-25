#!/usr/bin/env python3
"""Exercise actual emitted ordinary output-panel methods at the Java UI boundary.
View/Player capability results are doubles; no decoder, device, native or protected stream.
"""
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
MAIN=ROOT/"app/src/main/java/com/fongmi/android/tv"

def method(src, signature, optional=False):
    if signature not in src:
        if optional: return ""
        raise AssertionError(signature)
    start=src.index(signature); opening=src.index("{",start); end=opening+1; depth=1
    while depth:
        depth+=(src[end]=="{")-(src[end]=="}")
        end+=1
    return src[start:end]

def main():
    gen=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))
    src=(MAIN/"ui/dialog/VideoSettingPanel.java").read_text()
    if "tv_video_output_panel_owner" in gen:
        src=gen["tv_video_output_panel_owner"](src)
    methods=(
        "void release()", "public void onEvents(", "private void bindTunneling(",
        "private void onTunnelChanged(", "private int getDisplayedDolbyVisionPolicy(",
        "private void onDolbyVisionChecked(", "private void onDolbyVisionFinished(",
        "private void updateMpvControls(", "private void updateDolbyVision(",
        "private void updateMpvOutputSwitch(", "private boolean canChangeMpvOutput(",
        "private void onMpvGpuNextClicked(", "private void onMpvVulkanClicked(",
        "private void setMpvVideoOutput(", "private void onMpvOutputFinished(",
        "private void onPresetChecked(", "private boolean onResetLong(", "private void onReset(",
        "private void setupSlider(", "private void apply()", "private boolean isPlayerAvailable()",
        "private void previewOriginal(", "private String format(",
    )
    code="\n".join(method(src,n) for n in methods)
    code+="\n"+method(src,"private boolean ownsPanel(",True)+"\n"+method(src,"private static boolean usable(",True)
    fields="private final java.util.IdentityHashMap<Slider,Object> sliderOwners=new java.util.IdentityHashMap<>();" if "sliderOwners" in src else ""
    model=(HERE/"VideoProjection.java.in").read_text().replace("/*FIELDS*/",fields).replace("/*METHODS*/",code)
    with tempfile.TemporaryDirectory(prefix="593-output-controls-") as td:
        p=Path(td)/"VideoProjection.java"
        p.write_text(model)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                        "-d",td,str(p),str(HERE/"OutputHarness.java")],check=True)
        subprocess.run(["java","-cp",td,"OutputHarness"],check=True)

if __name__=="__main__":
    main()
