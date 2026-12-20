"""Actual bounded localhost body witnesses with the existing VOD handler; no ADB."""
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit
import runpy
import time

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent
P=runpy.run_path(str(HERE/"offset-case.py"))
V=runpy.run_path(str(SOURCE/"tv-ci-vod.py"))
mkv=P["fixture"](HERE/"data/timed.mkv",P["MOVIE"])
intro=P["fixture"](SOURCE/"fixtures/synthetic-sidecar-intro.mp4",P["MP4"])
target=P["REQUEST"]
logical_map=[]
def simulated_reverse(*args,**kw):
    if args[:2]==("reverse","--no-rebind"):
        assert len(args)==4 and args[2]==args[3] and not logical_map
        logical_map.append(args[2])
    else:
        assert args==("reverse","--remove",logical_map[0]) and kw=={"check":False}
        logical_map.pop()
def req(origin,method,path,headers=None):
    uri=urlsplit(origin)
    assert uri.scheme=="http" and uri.hostname=="127.0.0.1" and uri.port
    client=HTTPConnection(uri.hostname,uri.port,timeout=3)
    try:
        client.request(method,path,headers=headers or {})
        response=client.getresponse()
        return response.status,response.read()
    finally:
        client.close()
def wait(cond):
    for _ in range(100):
        if cond():return
        time.sleep(.01)
    raise AssertionError("loopback witness not settled")

tv={"adb":simulated_reverse}
with V["catalog_server"](tv,intro,mkv) as (url,journal):
    gate=journal.untouched_media_gate(target)
    assert req(url,"HEAD",target)==(200,b"")
    assert not journal.full_file_after(target,gate) and not journal.has(target)
    assert req(url,"GET",V["MEDIA"][0])==(200,intro)
    wait(lambda:journal.full_file_after(V["MEDIA"][0],gate))
    assert not journal.full_file_after(target,gate)
    assert req(url,"GET",target,{"Range":"bytes=8-31"})==(206,mkv[8:32])
    wait(lambda:journal.has(target))
    assert not journal.full_file_after(target,gate)
    assert req(url,"GET",target)==(200,mkv)
    wait(lambda:journal.full_file_after(target,gate))
    try:journal.untouched_media_gate(target)
    except ValueError as e:assert str(e)=="VOD_MEDIA_ALREADY_REQUESTED"
    else:raise AssertionError("old playback reused")
assert not logical_map
print("P08_REAL_LOOPBACK 6/6; exact complete MKV body after arming, HEAD/partial/other/old refused; reverse mock retired")
