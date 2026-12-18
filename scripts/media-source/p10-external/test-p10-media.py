"""Real local H.264 decode and the existing VOD HTTP fixture's entity/route control."""
from hashlib import sha256
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import subprocess
import sys
from threading import Thread

HERE=Path(__file__).resolve().parent
case=runpy.run_path(str(HERE/"tv-ci-external-player.py"))
base=Path(sys.argv[1]).resolve()
vod=runpy.run_path(str(base/"tv-ci-vod.py"))
movie=case["film"]()
file=HERE/"res/raw/p10_control.mp4"

def command(*a):
    return subprocess.check_output(tuple(map(str,a)),timeout=15,stdin=subprocess.DEVNULL)
d=json.loads(command("ffprobe","-v","error","-protocol_whitelist","file","-show_streams","-show_format","-of","json",file))
assert len(d["streams"])==1
v=d["streams"][0]
assert (v["codec_name"],v["width"],v["height"],v["pix_fmt"])==("h264",320,180,"yuv420p")
assert 84.9<float(d["format"]["duration"])<85.1
seen=[]
for time in (0,3,6.2,20):
    frame=command("ffmpeg","-nostdin","-v","error","-protocol_whitelist","file","-ss",time,"-i",file,
                  "-frames:v","1","-vf","scale=160:90","-f","rawvideo","-pix_fmt","rgb24","pipe:1")
    assert len(frame)==160*90*3
    seen.append(sha256(frame).hexdigest())
assert seen[0]!=seen[1] and seen[1]!=seen[2]
print("P10 authored H.264, one silent 85 s track; decoded four ordered positions with actual FFmpeg")
with ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as server:
    port=server.server_port
    origin=f"http://127.0.0.1:{port}"
    server.fixture=vod["Fixture"](origin,movie,case["catalog_control"](),vod["synthetic_poster"]())
    server.journal=vod["Journal"]()
    gate=server.journal.untouched_media_gate(case["MEDIA"])
    t=Thread(target=server.serve_forever,kwargs={"poll_interval":0.03},daemon=True);t.start()
    try:
        c=HTTPConnection("127.0.0.1",port,timeout=3)
        c.request("GET",case["MEDIA"])
        r=c.getresponse()
        assert r.status==200 and r.getheader("Content-Type")=="video/mp4" and r.read()==movie
        c.close()
        for _ in range(20):
            if server.journal.full_file_after(case["MEDIA"],gate):break
            t.join(.01)
        assert server.journal.full_file_after(case["MEDIA"],gate)
        c=HTTPConnection("127.0.0.1",port,timeout=3)
        c.request("GET","/not-the-selected-asset")
        r=c.getresponse()
        assert r.status==404;r.read();c.close()
    finally:
        server.shutdown();t.join(timeout=1)
print("P10 real localhost body pin and exact VOD post-selection receipt; unknown path refused; not Android")
