"""Classify only authored wallpapers in a known, already owned TV Home frame."""
import struct
import zlib

PNG_SIGNATURE=b"\x89PNG\r\n\x1a\n"
MAX_PNG=8_000_000
ANCILLARY=frozenset((b"sRGB",b"gAMA",b"cHRM",b"pHYs",b"cICP",b"sBIT"))

def refuse(ok):
    if not ok:raise ValueError("A06_WALL_CAPTURE_SHAPE")

def paeth(a,b,c):
    p=a+b-c;pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
    return a if pa<=pb and pa<=pc else b if pb<=pc else c

def rgb_rows(png):
    refuse(type(png) is bytes and len(png)<=MAX_PNG and png.startswith(PNG_SIGNATURE))
    cursor=len(PNG_SIGNATURE); info=None; chunks=[]; stopped=False; seen=set()
    while cursor+12<=len(png):
        size=int.from_bytes(png[cursor:cursor+4],"big")
        typ=png[cursor+4:cursor+8];end=cursor+8+size
        refuse(end+4<=len(png))
        payload=png[cursor+8:end];crc=int.from_bytes(png[end:end+4],"big")
        refuse(zlib.crc32(payload,zlib.crc32(typ))==crc)
        if info is None:
            refuse(typ==b"IHDR" and size==13)
            width,height,depth,color,compression,filt,interlace=struct.unpack(">IIBBBBB",payload)
            refuse(8<=width<=1920 and 8<=height<=1920 and width*height<=2_500_000 and
                depth==8 and color in (2,6) and compression==filt==interlace==0)
            info=(width,height,3 if color==2 else 4)
        elif typ==b"IDAT":
            refuse(size>0 and not stopped and len(chunks)<1000)
            chunks.append(payload)
        elif typ==b"IEND":
            refuse(size==0 and end+4==len(png) and chunks)
            w,h,channels=info;n=w*channels;count=h*(n+1)
            normal=zlib.decompressobj()
            try:raw=normal.decompress(b"".join(chunks),count+1)
            except zlib.error:raise ValueError("A06_WALL_FRAME_UNWITNESSED") from None
            refuse(len(raw)==count and normal.eof and not normal.unused_data and not normal.unconsumed_tail)
            refuse(all(raw[y*(n+1)]<=4 for y in range(h)))
            return w,h,channels,raw
        else:
            refuse(typ in ANCILLARY and typ not in seen and size<=64)
            seen.add(typ)
            stopped|=bool(chunks)
        cursor=end+4
    raise ValueError("A06_WALL_FRAME_UNWITNESSED")

PAL=(
 ((219,45,45),(45,205,233),(226,183,40),(50,195,79)),
 ((40,202,203),(226,54,172),(53,74,212),(238,160,32)),
 ((191,81,46),(164,209,37),(70,87,192),(41,182,153)),
)
# An exact backdrop, under/far from focus widgets, must show four regions
# simultaneously; a GIF label, colour at one point or JPEG preview can't pass.
COLUMNS=((16,22,28),(72,78,84));ROWS=((22,28,34),(67,73,79))

def classify(png,geometry):
    w,h,d,raw=rgb_rows(png)
    if geometry!=(w,h) or w<h or w<120 or h<64:
        return None
    points={}
    for j,row in enumerate(ROWS):
        for i,col in enumerate(COLUMNS):
            for y in row:
                for x in col:
                    points.setdefault(y*h//100,[]).append((x*w//100,j*2+i))
    n=w*d;prev=bytearray(n);found=[[] for _ in range(4)]
    for y in range(max(points)+1):
        base=y*(n+1);kind=raw[base];row=bytearray(raw[base+1:base+1+n])
        if kind==1:
            for k in range(d,n):row[k]=(row[k]+row[k-d])&255
        elif kind==2:
            for k in range(n):row[k]=(row[k]+prev[k])&255
        elif kind==3:
            for k in range(n):row[k]=(row[k]+(((row[k-d] if k>=d else 0)+prev[k])>>1))&255
        elif kind==4:
            for k in range(n):row[k]=(row[k]+paeth(row[k-d] if k>=d else 0,prev[k],
                                                   prev[k-d] if k>=d else 0))&255
        prev=row
        for x,cell in points.get(y,()):
            v=row[x*d:x*d+d]
            if d==3 or v[3]>=250:found[cell].append(tuple(v[:3]))
    matches=[]
    for i,colors in enumerate(PAL):
        if all(sum(all(abs(x-y)<=16 for x,y in zip(s,colors[j])) for s in found[j])>=6
               for j in range(4)):
            matches.append(i)
    return matches[0] if len(matches)==1 else None

def ordered(samples,*,owner,gate,geometry,kind):
    if not (type(samples) is tuple and 2<=len(samples)<=6 and type(gate) is int and 0<gate
            and type(owner) is tuple and len(owner)==3 and owner[2]=="HomeActivity"
            and kind in ("original_motion","alternate_static")):
        return False
    seen=[]; prior=gate; first=None
    for row in samples:
        if type(row) is not tuple or len(row)!=3:return False
        at,who,raw=row
        if (type(at) is not int or who!=owner or at<gate or
            (first is not None and not 220<=at-prior<=1450)):
            return False
        if first is None:first=at
        if at-first>4000:return False
        prior=at
        t=classify(raw,geometry)
        allowed=(0,1) if kind=="original_motion" else (2,)
        if t not in allowed:return False
        seen.append(t)
    return (set(seen)=={0,1}) if kind=="original_motion" else (seen==[2]*len(samples))
