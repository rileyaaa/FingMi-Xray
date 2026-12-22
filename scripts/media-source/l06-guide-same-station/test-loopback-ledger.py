from datetime import datetime,timezone
from http.client import HTTPConnection
from pathlib import Path
import json
import runpy
import subprocess
import threading
import time

D=Path(__file__).resolve().parent
E=runpy.run_path(str(D/"same_channel_proof.py"))
R=runpy.run_path(str(D/"owned_range.py"))
e=R["old"]()
a=runpy.run_path(str(D/"loopback_ledger.py"))
now=time.monotonic
clip=lambda colour:subprocess.check_output(["/usr/bin/ffmpeg","-v","error","-nostdin",
    "-f","lavfi","-i",f"color=c={colour}:s=96x64:r=8:d=2","-c:v","libx264","-pix_fmt","yuv420p",
    "-movflags","empty_moov+frag_keyframe","-f","mp4","pipe:1"],timeout=12)
assets=clip("red"),clip("blue")
chosen=int(datetime(2026,12,22,13,30,tzinfo=timezone.utc).timestamp())
day=a["programme_day"](chosen,480)
l=a["Ledger"]("0987654321abcdef",assets,day,evidence=E,engine=e,deadline=now()+95.)
def request(port,path,method="GET",headers=None):
    c=HTTPConnection("127.0.0.1",port,timeout=4.)
    try:
        c.request(method,path,headers=headers or {})
        r=c.getresponse()
        return r.status,r.read()
    finally:c.close()
def wait(fn):
    cap=now()+1.4
    while not fn():
        assert now()<cap
        time.sleep(.01)
def segment(port,kind,lo,hi):
    code,part=request(port,l.media[kind],headers={"Range":f"bytes={lo}-{hi-1}"})
    assert code==206 and part==assets[kind][lo:hi]
def half(port,i):
    size=len(assets[i]);half=size//2
    segment(port,i,0,half);segment(port,i,half,size)
with a["only_loopback"](l) as (origin,port):
    before=now()
    code,playlist=request(port,l.m3u)
    assert code==200 and ("tvg-name=\"Fixture0\"" in playlist.decode()) and origin.encode() in playlist
    wait(lambda:l.m3u_ready(before))
    assert request(port,l.m3u+"?unexpected=1")[0]==404
    assert request(port,l.epg_paths[0],"HEAD")[0]==405 and not l.old_pending()
    assert request(port,l.media[0],headers={"Range":"bytes=7-2,0-2"})[0]==416
    before=now();half(port,0);wait(lambda:l.full("A_MEDIA_1",before))
    old=HTTPConnection("127.0.0.1",port,timeout=4.)
    try:
        old.request("GET",l.epg_paths[0])
        wait(l.old_pending)
        assert l.no_b_or_returned_a() and not l.release_old()
        edge=now()
        half(port,1);wait(lambda:l.full("B_MEDIA_1",edge))
        code,body=request(port,l.epg_paths[1]);assert code==200 and json.loads(body)["epg_data"][0]["title"]=="Atlas Two Current"
        wait(lambda:l.full("B_GUIDE_1",edge))
        assert not l.release_old() and not l.no_b_or_returned_a()
        returning=now()
        half(port,0);wait(lambda:l.full("A_MEDIA_2",returning))
        code,body=request(port,l.epg_paths[0]);assert code==200 and json.loads(body)["epg_data"][0]["title"]=="Atlas One Current"
        wait(lambda:l.full("A_GUIDE_2",returning))
        assert l.release_old() and not l.release_old()
        stalled=old.getresponse()
        assert stalled.status==200 and json.loads(stalled.read())["epg_data"][0]["title"]=="Atlas One Retired"
        wait(l.old_outcome)
        assert l.old_outcome().outcome=="COMPLETE" and len(l.ranges())==6 and len(l.guides())==3
        assert request(port,l.epg_paths[0])[0]==409
        assert l.guides()==() and l.ranges()==()  # duplicate never silently trimmed
    finally:old.close()
try:
    near=int(datetime(2026,12,22,15,53,tzinfo=timezone.utc).timestamp())
    a["programme_day"](near,480)
except ValueError as ex:assert str(ex)=="L06_SAME_CHANNEL_PROVIDER_TRANSITION_NOT_RUN"
else:raise AssertionError("unsafe midnight fixture accepted")
print("L06_SAME_CHANNEL_OWNED_HTTP 11/11; genuine H.264 FFmpeg fixtures and independent six-range localhost transfer, no device")
