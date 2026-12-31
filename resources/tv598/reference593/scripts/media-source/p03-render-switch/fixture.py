"""Repeat the checked two-pattern H264 film; no audio, external inputs or decoding claim."""
import hashlib,json,os,runpy,subprocess as sp
from pathlib import Path
from tempfile import TemporaryDirectory
D=Path(__file__).resolve().parent.parent
LENGTH=216
PERIOD=36000
SOURCE=(16654,"76c8677936fb2065b68946bb03000706a1e43c343a5a031afe5dda8be2f3e41f")
def need(ok,out):
    if not ok:raise ValueError(out)
def tool(exe,*args):
    tool=Path("/usr/bin")/exe
    need(exe in ("ffmpeg","ffprobe") and tool.resolve()==tool and tool.is_file()
         and os.access(tool,os.X_OK),"P03_RENDER_TOOLS")
    return sp.run((str(tool),*map(str,args)),stdin=sp.DEVNULL,capture_output=True,
                  env={"PATH":"/usr/bin:/bin","LC_ALL":"C"},timeout=25,check=True).stdout
def render(original):
    need(type(original) is bytes and (len(original),hashlib.sha256(original).hexdigest())==SOURCE,
         "P03_RENDER_FIXTURE_PIN")
    with TemporaryDirectory(prefix="p03-render-owned-") as tmp:
        a=Path(tmp)/"input.mkv";b=Path(tmp)/"output.mkv";a.write_bytes(original)
        tool("ffmpeg","-v","error","-nostdin","-protocol_whitelist","file","-stream_loop","5","-i",a,
             "-t",LENGTH,"-map","0:v:0","-map_metadata","-1","-c:v","copy","-threads","1",
             "-fflags","+bitexact","-n",b)
        need(b.is_file() and not b.is_symlink() and 25000<=b.stat().st_size<=256*1024,"P03_RENDER_FIXTURE_SIZE")
        val=tool("ffprobe","-v","error","-show_entries","stream=codec_name,width,height:format=duration","-of","json",b)
        need(len(val)<=1024,"P03_RENDER_FIXTURE_METADATA")
        j=json.loads(val)
        need(j["streams"]==[{"codec_name":"h264","width":320,"height":180}]
             and LENGTH-.1<=float(j["format"]["duration"])<=LENGTH+.1,"P03_RENDER_FIXTURE_METADATA")
        return b.read_bytes()
def generate():
    f=runpy.run_path(str(D/"tv-ci-format-pin.py"))
    return render(f["load"](D/"fixtures","H264"))
