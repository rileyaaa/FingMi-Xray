from dataclasses import replace
import sys
from pathlib import Path
import runpy,struct,zlib
D=Path(__file__).resolve().parent
F=runpy.run_path(str(D/"make-hls.py"))
C=runpy.run_path(str(D/"composed-proof.py"))
R,B,P,Q=C["Reading"],C["Frame"],C["phase"],C["complete_pair"]
raw=F["decode_fixture"](Path(sys.argv[1]).resolve() if len(sys.argv)>1 else D/"fixture");n=F["DECODE_BYTES"]
chunk=C["PNG"]["png_chunk"]
def png(image,scale=1,black=False):
    w,h=160*scale,90*scale
    out=bytearray()
    for y in range(h):
        out.append(0)
        for x in range(w):
            s=((y//scale)*160+x//scale)*3
            out.extend(b"\x00"*3 if black else image[s:s+3])
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(out))+chunk(b"IEND",b"")
def rgb(frame):
    return raw[n*frame:n*(frame+1)]
def all_tiles(image,expected):
    bits=""
    for y in range(4):
      for x in range(4):
        k=(((2*y+1)*90//8)*160+(2*x+1)*160//8)*3
        lo,hi=min(image[k:k+3]),max(image[k:k+3])
        if hi<72:bits+="0"
        elif lo>177:bits+="1"
        else:bits+="?"
    assert C["BITS"].get(bits)==expected
for frame in range(480):all_tiles(rgb(frame),"FIRST" if frame<256 else "SECOND")
print("HLS_STOCK_VISUAL_PIXEL_HOST 480/480 real decoded frames")
dismiss="/index.m3u8"
base=R("0"*64,9,"abc","fed",C["FOCUS"],564,10092,"7"*64,C["TITLE"],12.,101200,12000,True,(640,360))
first=B(12.1,12.7,png(rgb(96),4)); next=replace(base,at=13.,position=13300,published=102500)
b=replace(base,at=42.,position=41650,published=130850);z=replace(b,at=43.4,position=42850,published=132050)
late=B(42.15,42.7,png(rgb(340),4))
ready=frozenset((dismiss,"/s01.ts","/s05.ts"))
p=P(base,first,next,"FIRST",ready); q=P(b,late,z,"SECOND",ready)
assert Q(p,q)=="HLS_PICTURE_TWO_PHASES_VERIFIED"
for x,y,bad,tag,done,why in (
  (base,next,replace(first,bytes=png(rgb(96),4,True)),"FIRST",ready,"OFF_PATTERN"),
  (base,next,replace(first,bytes=late.bytes),"FIRST",ready,"WRONG_PHASE"),
  (base,next,replace(first,bytes=first.bytes[:-2]),"FIRST",ready,"PNG"),
  (base,next,replace(first,end=next.at+.2),"FIRST",ready,"CLOCK"),
  (base,replace(next,playing=False),first,"FIRST",ready,"OWNER"),
  (base,replace(next,record="8"*64),first,"FIRST",ready,"OWNER"),
  (base,replace(next,title="decoy"),first,"FIRST",ready,"OWNER"),
  (replace(base,window="ace"),next,first,"FIRST",ready,"OWNER"),
  (replace(base,at=1.),next,first,"FIRST",ready,"CLOCK"),
  (base,replace(next,position=base.position),first,"FIRST",ready,"CLOCK"),
  (base,replace(next,published=base.published),first,"FIRST",ready,"CLOCK"),
  (base,next,first,"FIRST",frozenset(("/s01.ts",)),"SEGMENT"),
  (base,next,first,"FIRST",frozenset((dismiss,"/s05.ts")),"SEGMENT"),
 ):
    try:P(x,bad,y,tag,done)
    except C["Refused"] as e:assert str(e)=="HLS_PICTURE_"+why,(why,e)
    else:raise AssertionError(why)
print("HLS_STOCK_VISUAL_HOST 14/14; two true local transport-stream patterns and 13 bounded fake-ADB fact negatives; not Android")
