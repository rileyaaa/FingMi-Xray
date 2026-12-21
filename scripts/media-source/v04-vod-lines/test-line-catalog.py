#!/usr/bin/env python3
from pathlib import Path
import json,runpy,sys,tempfile,time
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError

scope=runpy.run_path(str(Path(__file__).with_name("line-catalog.py")))
base=Path(sys.argv[1]);a,b,c,d=scope["PATHS"];test=scope["catalog"]
stable=scope["stock_seed"](base)
conn=build_opener(ProxyHandler({}))
def get(url,route,*,method="GET",bounds=None,code=200):
    msg=Request(url+route,method=method,headers={} if bounds is None else {"Range":bounds})
    try:
        with conn.open(msg,timeout=3) as o:
            assert o.status==code,(o.status,code)
            return o.read()
    except HTTPError as e:
        assert e.code==code,(e.code,code)
        return e.read()
def eventually(function):
    for i in range(100):
        if function():return True
        time.sleep(.007)
    return False
def raises(f):
    try:f()
    except scope["NotWitnessed"]:return
    raise AssertionError("bad case passed")

with tempfile.TemporaryDirectory(prefix="lines-") as td:
    media=scope["sealed_media"]()
    owned={}
    calls=[]
    def adb(*args,**kw):
        if args==("reverse","--list"):return "\n".join(f"(reverse) {x} {y}" for x,y in owned.items())
        if args[:2]==("reverse","--no-rebind"):
            x,y=args[2:];assert x==y and x not in owned;owned[x]=y;calls.append("establish")
        elif args[:2]==("reverse","--remove"):
            [x]=args[2:];assert x in owned;del owned[x];calls.append("remove")
        else:raise AssertionError(args[:2])
        return ""
    with test(base,media,stable,adb=adb) as (url,j):
        assert len(owned)==1
        dates=json.loads(get(url,"/atlas-api.json?ac=detail&ids=atlas-series"))["list"][0]
        assert dates["vod_play_from"].split("$$$")==list(scope["LABELS"])
        tracks=dates["vod_play_url"].split("$$$")
        assert all(track.split("#")[0].endswith(url+route) and len(track.split("#"))==3
                   for track,route in zip(tracks,(a,b,c,d)))
        raises(lambda:j.arm(b))
        j.arm(a)
        n=len(media[a]); mid=n//2
        assert get(url,a,method="HEAD")==b""
        assert not j.covered(a)
        assert get(url,a,bounds=f"bytes=0-{mid-1}",code=206)==media[a][:mid]
        assert not j.covered(a)
        raises(lambda:j.arm(b))
        assert get(url,a,bounds=f"bytes={mid}-",code=206)==media[a][mid:]
        assert eventually(lambda:j.covered(a))
        j.arm(b);assert get(url,b)==media[b];assert eventually(lambda:j.covered(b))
        j.arm(c);assert get(url,c,method="HEAD",code=404)==b"";assert not j.fallback()
        assert get(url,c,bounds="bytes=8-16",code=404)==b"";assert not j.fallback()
        assert c not in j.started
        get(url,d+"?alternate-episode=2",code=404)
        assert d not in j.started and not j.fallback()
        assert get(url,c,bounds="bytes=0-",code=404)==b"";assert eventually(lambda:c in j.started)
        assert not j.fallback()
        assert get(url,d)==media[d];assert eventually(j.fallback)
        assert j.errors==1
    assert not owned and calls==["establish","remove"]
    with test(base,media,stable) as (url,j):
        assert get(url,b)==media[b]
        assert eventually(lambda:j.contaminated)
        raises(lambda:j.arm(a));assert not j.fallback()
    with test(base,media,stable) as (url,j):
        j.arm(a);assert get(url,a)==media[a];assert eventually(lambda:j.covered(a))
        j.arm(b);assert get(url,b)==media[b];assert eventually(lambda:j.covered(b))
        j.arm(c);assert get(url,d)==media[d];assert eventually(lambda:j.contaminated)
        assert get(url,c,code=404)==b"";assert not j.fallback()
    bad={**media,b:media[a]}
    raises(lambda:scope["pin_bodies"](bad))
print("V04_WHOLE_LOOPBACK_CATALOG 4/4 real TCP cases: ordered range/body/404 and scoped cleanup, early alternate, early reserve, aliased bytes")
print("V04_APP_MEDIA_PLAYBACK AND ANDROID NOT_RUN")
