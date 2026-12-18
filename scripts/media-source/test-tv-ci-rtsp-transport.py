"""Normal TCP and standards-specified 461 transport fallback; localhost only."""
from hashlib import sha256
import json
import subprocess
from pathlib import Path
import runpy
C=runpy.run_path(str(Path(__file__).with_name("tv-ci-rtsp-fixture.py")))
FFMPEG,ENV,PATH,clip,serve=(C[n] for n in ("FFMPEG","ENV","PATH","clip","serve"))

DECODE=["-map","0:v:0","-an","-frames:v","24","-f","framemd5","pipe:1"]

def invoke(*args,body=None):
    x=subprocess.run(FFMPEG+list(args)+DECODE,input=body,timeout=14,stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL,env=ENV)
    got=tuple(line.rsplit(",",1)[-1].strip() for line in x.stdout.decode("ascii").splitlines() if line and not line.startswith("#"))
    return x.returncode,got

raw=clip()
status,original=invoke("-f","h264","-i","pipe:0",body=raw)
assert status==0 and len(original)==len(set(original))==24 and 0<len(raw)<600_000
print("LOCAL_AUTHORED_FRAME_BODY",len(raw),sha256(raw).hexdigest(),len(original))
for option,refusals in (("tcp",0),("udp+tcp",1)):
    with serve(raw,("tcp",)) as (host,j):
        status,played=invoke("-rtsp_transport",option,"-i",host+PATH)
    assert status==0 and played==original and (j.setup,j.played,j.playback_closed,j.refused_udp)==(1,1,1,refusals)
    print("FFMPEG_LOOPBACK_RTSP",option,"24_IDENTICAL_DECODED_FRAMES",refusals,"NORMAL_TRANSPORT_REFUSALS", "PLAY_FLOW_CLOSED")
with serve(raw,("tcp",)) as (host,j):
    status,played=invoke("-rtsp_transport","udp","-i",host+PATH)
assert status!=0 and not played and (j.setup,j.played,j.playback_closed,j.refused_udp)==(0,0,0,1)
print("FFMPEG_LOOPBACK_RTSP","UDP_ONLY_CORRECTLY_REFUSED","NO_FRAMES_NO_SESSION; host, not Android")
