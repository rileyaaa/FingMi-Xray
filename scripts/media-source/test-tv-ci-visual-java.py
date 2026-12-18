"""Normal synthetic screen/remote projections; no device or host fonts required."""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import subprocess

D=Path(__file__).resolve().parent
P=D/"media-proof-helper"
CONTROL=("TestLiveLineFacts","TestLiveLineNav","TestStorageHint","CommentTintProbe")
STATIC=("LiveLineFacts","LiveLineNav","CommentTint","StorageHint")

def colours(case):
    data=bytearray([112,112,112]*(208*52))
    def spot(x,y,col):
        p=(y*208+x)*3;data[p:p+3]=bytes(col)
    red=(240,20,20)
    green=(20,240,20)
    def glyphs(x,y,col):
        for j in range(6):
            for i in range(5):
                for v in range(7):
                    if i in (0,4) or v in (0,3,6):
                        spot(x+j*7+i,y+v,col)
    if case in ("OLD","MIXED_OR_OVERSIZED"):
        glyphs(32,5,red)
    if case in ("NEW","MIXED_OR_OVERSIZED"):
        glyphs(42,24,green)
    return bytes(data)

with TemporaryDirectory(prefix="tv-visual-proof-") as tmp:
    q=Path(tmp)
    files=[P/(name+".java") for name in STATIC]
    for name in CONTROL:
        path=q/(name+".java")
        copyfile(P/(name+".fixture"),path)
        files.append(path)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",q,*files],check=True,timeout=13)
    def java(name,*args,data=None):
        subprocess.run(["java","-cp",q,"org.fingmi593.wholeproof."+name,*args],input=data,check=True,timeout=7)
    for name in CONTROL[:3]:
        java(name)
    for k in ("OLD","NEW","EMPTY","MIXED_OR_OVERSIZED"):
        java("CommentTintProbe",k,data=colours(k))
    print("LOCAL_VISUAL_JAVA_PRIVATE_FIXED_COLOURS; NO EMULATOR PROOF")
