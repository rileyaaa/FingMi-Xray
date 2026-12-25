"""TV audio panel's normal queued remote controls. Requires JDK21+ (the actual
product AudioEffectBands uses Math.clamp); uses current generated Java methods,
not installed Android, MPV or devices. No network and no audio data.
"""
from pathlib import Path
import runpy, shutil, subprocess, sys, tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
MAIN=ROOT/"app/src/main/java/com/fongmi/android/tv"
def main():
    gen=runpy.run_path(str(ROOT/"scripts/media-source/tv-source.py"))
    with tempfile.TemporaryDirectory(prefix="tv-audio-control-owner-") as tmp:
        work=Path(tmp);candidate=work/"candidate";candidate.mkdir()
        generated=gen["panel"]((MAIN/"ui/dialog/AudioSettingPanel.java").read_text())
        if "tv_audio_output_active_view" in gen:
            generated=gen["tv_audio_output_active_view"](generated)
        (candidate/"AudioSettingPanel.generated.java").write_text(generated)
        subprocess.run([sys.executable,"-I","-B",str(HERE/"project.py"),"candidate"],cwd=work,check=True)
        out=work/"classes";out.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8",
                        "-d",str(out),str(MAIN/"player/effect/audio/AudioEffectBands.java"),
                        str(work/"AudioProjection.java"),str(HERE/"AudioHarness.java")],cwd=work,check=True)
        subprocess.run(["java","-cp",str(out),"AudioHarness"],cwd=work,check=True)
    print("TV_AUDIO_CONTROL_OWNER_HOST_COMPLETE")
if __name__=="__main__":
    main()
