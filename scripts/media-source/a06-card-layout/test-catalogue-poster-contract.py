"""Real loopback fixture checks. No device, commercial art, or source credentials."""
import json,runpy,struct,urllib.error,urllib.parse,urllib.request,zlib
from pathlib import Path

C=runpy.run_path(str(Path(__file__).with_name("catalogue.py")))
http=urllib.request.build_opener(urllib.request.ProxyHandler({}))

def decode_rgb(data):
    assert data[:8]==b"\x89PNG\r\n\x1a\n"
    current=8;chunks={}
    while current<len(data):
        size,kind=struct.unpack_from("!I4s",data,current)
        value=data[current+8:current+8+size]
        crc,=struct.unpack_from("!I",data,current+8+size)
        assert crc==zlib.crc32(kind+value) and kind not in chunks
        chunks[kind]=value
        current+=size+12
    assert current==len(data) and tuple(chunks)==(b"IHDR",b"IDAT",b"IEND")
    assert struct.unpack("!IIBBBBB",chunks[b"IHDR"])==(24,32,8,2,0,0,0)
    rows=zlib.decompress(chunks[b"IDAT"])
    assert len(rows)==32*73 and all(rows[i*73]==0 for i in range(32))
    return rows

with C["fixture"]() as (origin,ledger):
    with http.open(origin+C["CONFIG"],timeout=3) as value:
        spec=json.load(value)["sites"][0]
        assert spec["type"]==1 and spec["api"]==origin+C["CAT"]
    with http.open(spec["api"],timeout=3) as value:
        assert value.headers.get_content_type()=="application/json"
        listing=json.load(value)["list"]
    assert tuple((v["vod_id"],v["vod_name"]) for v in listing)==tuple(
        ("layout-"+str(i),text) for i,text in enumerate(C["ITEMS"],1))
    pictures=tuple(v["vod_pic"] for v in listing)
    assert pictures==tuple(C["POSTERS"])
    frames=[]
    for pic in pictures:
        link=urllib.parse.urljoin(spec["api"],pic)
        assert link==origin+pic
        with http.open(link,timeout=3) as response:
            assert response.status==200 and response.headers.get_content_type()=="image/png"
            data=response.read()
            assert len(data)==int(response.headers["Content-Length"])<256
            frames.append(decode_rgb(data))
    assert len(set(frames))==2
    for path in ("/not-a-poster.png",pictures[0]+"?unrelated=1",
                 C["CAT"]+"?ac=detail&ids=layout-1%2Clayout-2"):
        try:
            http.open(origin+path,timeout=3)
        except urllib.error.HTTPError as e:
            with e:
                assert e.code==404 and e.read()==b""
        else:raise AssertionError("unexpected fixture route")
    with ledger.lock:
        assert not ledger.fault and [(e.kind,e.sha) for e in ledger.entries][1:]==[("CARDS",C["PIN"])]
        assert ledger.entries[0].kind=="CONFIG"
print("A06_NORMAL_TYPE1_POSTER_FIXTURE 7/7; two distinct real PNGs, normal loopback, no Android")
