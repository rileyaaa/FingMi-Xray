"""Validate a stock clear synthetic HLS picture; the optional frames stay in process."""
from dataclasses import dataclass
from pathlib import Path
import runpy
import math
import re

COMMON=Path(__file__).resolve().parents[1]
PNG=runpy.run_path(str(COMMON/"l06-logo-visible/logo_pixels.py"))
BITS={"1010011011010011":"FIRST", "1100100100101011":"SECOND"}
TITLE="AtlasAdaptiveH"
FOCUS="com.fongmi.android.tv/com.fongmi.android.tv.ui.activity.VideoActivity"
EPOCHS={"FIRST":(6000,27000),"SECOND":(38500,54000)}
ID=re.compile(r"[0-9a-f]{1,16}\Z")
PIN=re.compile(r"[0-9a-f]{64}\Z")

@dataclass(frozen=True)
class Reading:
    fd:str
    task:int
    activity:str
    window:str
    app:str
    pid:int
    uid:int
    record:str
    title:str
    at:float
    published:int
    position:int
    playing:bool
    display:tuple

@dataclass(frozen=True)
class Frame:
    start:float
    end:float
    bytes:bytes
class Refused(ValueError):pass

def stop(ok,why):
    if not ok: raise Refused(why)

def cells(data,screen):
    # A non-photo synthetic scene has exactly two eight-white/eight-dark grids.
    try:w,h,bpp,raw=PNG["rgb_rows"](data)
    except ValueError:raise Refused("HLS_PICTURE_PNG") from None
    stop((w,h)==screen and type(w) is int and type(h) is int and 320<=w<=1920 and 180<=h<w
         and w*h<=2_500_000,"HLS_PICTURE_DISPLAY")
    scale=min(w//16,h//9)
    rw,rh=16*scale,9*scale
    l,t=(w-rw)//2,(h-rh)//2
    coords={}
    for y in range(4):
      for x in range(4):
        pos=4*y+x
        for dy in (-3,0,3):
          for dx in (-4,0,4):
            px=l+(((2*x+1)*160//8+dx)*rw)//160
            py=t+(((2*y+1)*90//8+dy)*rh)//90
            coords.setdefault(py,[]).append((px,pos))
    dark=[0]*16;light=[0]*16;prev=bytearray(w*bpp)
    for y in range(max(coords)+1):
        off=y*(w*bpp+1);kind=raw[off];line=bytearray(raw[off+1:off+1+w*bpp])
        if kind==1:
            for i in range(bpp,len(line)):line[i]=(line[i]+line[i-bpp])&255
        elif kind==2:
            for i in range(len(line)):line[i]=(line[i]+prev[i])&255
        elif kind==3:
            for i in range(len(line)):line[i]=(line[i]+((prev[i]+(line[i-bpp] if i>=bpp else 0))//2))&255
        elif kind==4:
            for i in range(len(line)):
                line[i]=(line[i]+PNG["paeth"](line[i-bpp] if i>=bpp else 0,prev[i],
                                             prev[i-bpp] if i>=bpp else 0))&255
        for x,pos in coords.get(y,()):
            q=x*bpp
            if bpp==4 and line[q+3]!=255:continue
            lo,hi=min(line[q:q+3]),max(line[q:q+3])
            if hi-lo>22:continue
            if hi<=72:dark[pos]+=1
            if lo>=177:light[pos]+=1
        prev=line
    s="".join("1" if a>=8 else "0" if b>=8 else "?" for a,b in zip(light,dark))
    stop(s in BITS,"HLS_PICTURE_OFF_PATTERN")
    return BITS[s]

def seconds(s):return type(s) is float and math.isfinite(s) and s>=0

def owner(x):
    if (type(x)is not Reading or type(x.fd)is not str or PIN.fullmatch(x.fd) is None
      or type(x.task)is not int or x.task<=0 or x.app!=FOCUS or type(x.title)is not str or x.title!=TITLE
      or any(type(y)is not str or ID.fullmatch(y) is None for y in (x.activity,x.window))
      or type(x.record)is not str or PIN.fullmatch(x.record) is None
      or type(x.pid)is not int or x.pid<=0 or type(x.uid)is not int or not 10000<=x.uid<=99999
      or type(x.position)is not int or not 0<=x.position<=60000 or not seconds(x.at)
      or type(x.published)is not int or x.published<=0 or x.playing is not True
      or type(x.display)is not tuple or len(x.display)!=2 or any(type(z)is not int for z in x.display)):
        return None
    return (x.fd,x.task,x.activity,x.window,x.app,x.pid,x.uid,x.record,x.title,x.display)

def phase(x,f,y,tag,completed):
    k=owner(x)
    stop(k is not None and owner(y)==k,"HLS_PICTURE_OWNER")
    a,b=EPOCHS[tag]
    stop(type(f)is Frame and seconds(f.start) and seconds(f.end)
         and x.at<=f.start<f.end<=y.at and 0<y.at-x.at<=3.5 and 0<f.end-f.start<=2.0
         and a<=x.position<y.position<=b and 160<=y.position-x.position<=2200
         and 140<=y.published-x.published<=2400
         and abs((y.published-x.published)-(y.position-x.position))<=390,
         "HLS_PICTURE_CLOCK")
    stop(type(completed)is frozenset and "/index.m3u8" in completed and
         all(f"/s{i:02d}.ts" in completed for i in range(x.position//8000,y.position//8000+1)),
         "HLS_PICTURE_SEGMENT")
    stop(cells(f.bytes,x.display)==tag,"HLS_PICTURE_WRONG_PHASE")
    # Only finite identity/clock values returned, not raw screen bytes.
    return (k,x.position,y.position,x.published,y.published,f.start,f.end)

def complete_pair(p,q):
    stop(type(p) is tuple and type(q)is tuple and len(p)==len(q)==7 and p[0]==q[0],
         "HLS_PICTURE_PAIR_OWNER")
    stop(p[6]<q[5] and 9<=q[5]-p[6]<=48 and p[2]<q[1] and p[4]<q[3]
         and abs((q[3]-p[4])-(q[1]-p[2]))<=480,"HLS_PICTURE_PAIR_TIMELINE")
    return "HLS_PICTURE_TWO_PHASES_VERIFIED"
