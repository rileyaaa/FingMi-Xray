"""Real FFmpeg MP4 and authored glyphs; positive and negative Java pixel decoding."""
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen,Request
from urllib.error import HTTPError
import hashlib
import json
import runpy
import subprocess
import tempfile
import sys

HERE=Path(__file__).resolve().parent
F=runpy.run_path(str(HERE/"fixture.py"))
MAIN="""package org.fingmi593.wholeproof;
public class P09FixturePixel {
 public static void main(String[] args)throws Exception{
  byte[] f=System.in.readNBytes(172801);
  if (f.length!=172800)throw new AssertionError("wrong frame size");
  var s=P09Optics.read((x,y)->{
   int i=(y*320+x)*3;return 0xff000000|((f[i]&255)<<16)|((f[i+1]&255)<<8)|(f[i+2]&255);
  });
  String result=s==null?"NO_MATCH":s.second()+"_"+s.kind().name();
  if(!args[0].equals(result))throw new AssertionError(args[0]+" vs "+result);
  var a=P09Optics.assess((x,y)->{int i=(y*320+x)*3;
   return 0xff000000|((f[i]&255)<<16)|((f[i+1]&255)<<8)|(f[i+2]&255);});
  if (!java.util.Objects.equals(s,a.sample()))throw new AssertionError("acceptance changed");
  if(args.length==2&&!args[1].equals(a.refusal().name()))throw new AssertionError("wrong finite refusal");

 }
}"""
BASE=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
def actual(d,sec,wants,*,misplaced=False):
    filt=[]
    for c in wants:
        y=(4,20,37,160)[c] if not misplaced else (110,111,113,1)[c]
        filt.append(f"drawtext=fontfile={BASE}:text='{F['TEXT'][c]}':fontsize=10:fontcolor=0x{F['COLOURS'][c]:06x}:x=(w-tw)/2:y={y}")
    cmd=["ffmpeg","-v","error","-nostdin","-ss",str(sec+.45),"-i",str(d),"-map","0:v:0","-frames:v","1"]
    if filt:cmd.extend(("-vf",",".join(filt)))
    cmd.extend(("-pix_fmt","rgb24","-f","rawvideo","pipe:1"))
    return subprocess.run(cmd,capture_output=True,check=True,timeout=15).stdout

def http(vod,p):
    mkv=subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","color=gray:s=32x18:r=2",
          "-t","1","-c:v","libx264","-f","matroska","pipe:1"],capture_output=True,check=True,timeout=10).stdout
    with F["catalogue"](vod,mkv,p) as (origin,_,media,j):
        def get(path,h=None):
            with urlopen(Request(origin+path,headers=h or {}),timeout=4) as r:return r.read()
        def receives_error(path,expected):
            try:get(path)
            except HTTPError as e:
                validate=e.code==expected;e.close();assert validate
            else:raise AssertionError((path,expected))
        assert set(json.loads(get(vod["CONFIG"])))=={"sites","danmaku"}
        lookup="/atlas-p09/"+quote(vod["SHOW"],safe="")+"/"+quote(vod["EPISODES"][0],safe="")
        receives_error(lookup,409)
        j.arm()
        assert len(get(vod["MEDIA"][0],{"Range":"bytes=0-3"}))==4
        assert get(F["XML_PATHS"][1])==F["xml"]();assert not j.passed(1)
        assert json.loads(get(lookup))[0]["url"]==origin+F["XML_PATHS"][1]
        assert get(vod["MEDIA"][0])==p and not j.passed(1) # XML preceded lookup in this deliberately invalid round
        receives_error(vod["MEDIA"][1],404);receives_error(lookup+"?extra=1",404)
        old=j.ticket()
        j.arm()
        j.complete("media",old);assert not j.passed(2)
        assert json.loads(get(lookup))[0]["url"]==origin+F["XML_PATHS"][2]
        receives_error(F["XML_PATHS"][1],409)
        assert get(F["XML_PATHS"][2])==F["xml"]() and not j.passed(2)
        assert get(vod["MEDIA"][0],{"Range":"bytes=0-"})==p and j.passed(2)
        assert not j.passed(1)
    print("P09_REAL_LOOPBACK 10 named positive/negative boundaries; late first epoch cannot attest repeat")

def main(vod):
    mp4=F["movie"]()
    if (HERE/"atlas-p09-comment-clock.mp4").exists():assert F["sealed_movie"]()==mp4
    with tempfile.TemporaryDirectory() as t:
        d=Path(t); clip=d/"synthetic.mp4";clip.write_bytes(mp4)
        probe=d/"P09FixturePixel.java";probe.write_text(MAIN)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",t,str(HERE/"P09Optics.java"),str(probe)],check=True,timeout=25)
        meta=json.loads(subprocess.run(["ffprobe","-v","error","-show_streams","-of","json",str(clip)],capture_output=True,check=True,timeout=12).stdout)
        assert {(i["codec_type"],i["codec_name"]) for i in meta["streams"]}=={("video","h264"),("audio","aac")}
        def check(b,want,*why):
            subprocess.run(["java","-cp",t,"org.fingmi593.wholeproof.P09FixturePixel",want,*why],input=b,check=True,timeout=8)
        cases=((4,(),"4_CLEAR"),(6,(0,1,2,3),"6_FULL"),(7,(0,3),"7_ONE"),(8,(3,),"8_TOP_OFF"),
               (11,(0,1,2,3),"11_FULL"),(16,(3,),"16_TOP_OFF"),(23,(),"23_CLEAR"),
               (27,(0,1,3),"NO_MATCH"),(28,(0,1,2),"NO_MATCH"))
        for sec,choices,want in cases:check(actual(clip,sec,choices),want)
        check(actual(clip,6,(0,1,2,3),misplaced=True),"NO_MATCH","GLYPH")
        b=bytearray(actual(clip,6,()))
        for y in range(130,140):
            for x in range(70,85):b[(y*320+x)*3:(y*320+x)*3+3]=b"\x2c"*3
        check(b,"NO_MATCH","CLOCK")
        b=bytearray(actual(clip,6,(3,)))
        b[3*(4*320+150):3*(4*320+150)+3]=bytes((30,233,64))
        check(b,"6_TOP_OFF") # 1 pixel cannot produce a band or wrong density
        print("P09_REAL_FFMPEG_AND_JAVA_OPTICS 12/12; two exact finite refusals; accepts original set",len(mp4),hashlib.sha256(mp4).hexdigest())
    http(vod,mp4)
if __name__=="__main__":main(runpy.run_path(sys.argv[1]))
