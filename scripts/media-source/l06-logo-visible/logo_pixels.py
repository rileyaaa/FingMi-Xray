"""Local finite classifier for a generated TV channel logo; no capture or device calls."""
import re
import struct
from xml.etree import ElementTree as ET
import zlib

PNG=b"\x89PNG\r\n\x1a\n"
PATTERNS=(
    ((246,39,28),(23,187,224),(249,191,21),(139,52,231),(32,193,85),(23,187,224),
     (139,52,231),(246,39,28),(249,191,21),(139,52,231),(32,193,85),(246,39,28)),
    ((139,52,231),(32,193,85),(139,52,231),(249,191,21),(246,39,28),(249,191,21),
     (23,187,224),(139,52,231),(32,193,85),(23,187,224),(246,39,28),(23,187,224)),
)
MAX_PNG=8_000_000
ANCILLARY=frozenset((b"sRGB",b"gAMA",b"cHRM",b"pHYs",b"cICP",b"sBIT"))
PKG="com.fongmi.android.tv"

def refuse(ok):
    if not ok:raise ValueError("L06_LOGO_FRAME_UNWITNESSED")

def png_chunk(kind,payload):
    return struct.pack(">I",len(payload))+kind+payload+struct.pack(">I",zlib.crc32(kind+payload))

def authored_logo(index):
    refuse(type(index) is int and index in (0,1))
    palette=PATTERNS[index]; data=b"".join(b"\0"+b"".join(bytes(palette[(y//4)*4+x//4]) for x in range(16)) for y in range(12))
    return PNG+png_chunk(b"IHDR",struct.pack(">IIBBBBB",16,12,8,2,0,0,0))+png_chunk(b"IDAT",zlib.compress(data))+png_chunk(b"IEND",b"")

def paeth(a,b,c):
    p=a+b-c;pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
    return a if pa<=pb and pa<=pc else b if pb<=pc else c

def rgb_rows(png):
    refuse(type(png) is bytes and len(png)<=MAX_PNG and png.startswith(PNG))
    cursor=len(PNG); info=None; chunks=[]; stopped=False; seen=set()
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
            except zlib.error:raise ValueError("L06_LOGO_FRAME_UNWITNESSED") from None
            refuse(len(raw)==count and normal.eof and not normal.unused_data and not normal.unconsumed_tail)
            refuse(all(raw[y*(n+1)]<=4 for y in range(h)))
            return w,h,channels,raw
        else:
            refuse(typ in ANCILLARY and typ not in seen and size<=64)
            seen.add(typ)
            stopped|=bool(chunks)
        cursor=end+4
    raise ValueError("L06_LOGO_FRAME_UNWITNESSED")

def owned_logo_roi(xml,station):
    # This parses a fixture/quiet same-window drawer tree only. The future
    # caller must bind this independently to a current stock Activity/PID
    # and capture both owned snapshots; a tree never proves those by itself.
    refuse(type(xml) is str and 20<=len(xml)<=180000 and "<!" not in xml and
        station in ("Fixture0","Fixture1"))
    try:root=ET.fromstring(xml)
    except ET.ParseError:raise ValueError("L06_LOGO_FRAME_UNWITNESSED") from None
    refuse(root.tag=="hierarchy" and len(root)==1 and root[0].tag=="node")
    nodes=tuple(root.iter("node"))
    refuse(1<=len(nodes)<=1350 and all(x.get("package")==PKG for x in nodes))
    def ident(node,key):
        return node.get("resource-id")==PKG+":id/"+key
    def single(items):
        hits=tuple(items);refuse(len(hits)==1);return hits[0]
    def bounds(node):
        m=re.fullmatch(r"\[([0-9]{1,4}),([0-9]{1,4})\]\[([0-9]{1,4}),([0-9]{1,4})\]",node.get("bounds",""))
        refuse(m is not None)
        v=tuple(map(int,m.groups()));refuse(v[0]<v[2] and v[1]<v[3]);return v
    def within(outer,inner):
        return outer[0]<=inner[0]<inner[2]<=outer[2] and outer[1]<=inner[1]<inner[3]<=outer[3]
    drawer=single(n for n in nodes if ident(n,"recycler"))
    pane=single(n for n in drawer.iter("node") if ident(n,"channel"))
    row=single(n for n in pane if n.get("focusable")==n.get("focused")==n.get("clickable")==n.get("enabled")=="true")
    refuse(single(n for n in nodes if n.get("focused")=="true") is row)
    name=single(n for n in row if ident(n,"name"))
    icon=single(n for n in row if ident(n,"logo"))
    refuse(name.get("text")==station and icon.get("class") in
        ("android.widget.ImageView","androidx.appcompat.widget.AppCompatImageView") and icon.get("enabled")=="true")
    r,n,i=map(bounds,(row,name,icon))
    refuse(within(bounds(drawer),bounds(pane)) and within(bounds(pane),r) and
        within(r,n) and within(r,i) and i[2]<=n[0])
    return i

def qualification(frame,box,index):
    refuse(type(box) is tuple and len(box)==4 and all(type(n) is int for n in box))
    refuse(type(index) is int and index in (0,1))
    w,h,d,raw=rgb_rows(frame); x,y,right,bottom=box
    bw,bh=right-x,bottom-y
    refuse(0<=x<right<=w and 0<=y<bottom<=h and 24<=bw<=240 and 18<=bh<=180 and
        abs(bw*3-bh*4)<=max(4,bh//14))
    # Sample nine insets per tile in each of the three rows and four columns.
    # A matching color elsewhere on the screen never counts.
    points={}
    for j in range(3):
        for i in range(4):
            rgb=PATTERNS[index][j*4+i]
            for v in (3,5,7):
                for u in (3,5,7):
                    xx=x+((10*i+u)*bw)//40; yy=y+((10*j+v)*bh)//30
                    points.setdefault(yy,[]).append((xx,rgb,j*4+i))
    expected_y=max(points)
    n=w*d; prev=bytearray(n); votes=[0]*12
    for yy in range(expected_y+1):
        base=yy*(n+1); method=raw[base]; a=bytearray(raw[base+1:base+1+n])
        refuse(method<=4)
        if method==1:
            for k in range(d,n):a[k]=(a[k]+a[k-d])&255
        elif method==2:
            for k in range(n):a[k]=(a[k]+prev[k])&255
        elif method==3:
            for k in range(n):a[k]=(a[k]+(((a[k-d] if k>=d else 0)+prev[k])>>1))&255
        elif method==4:
            for k in range(n):a[k]=(a[k]+paeth(a[k-d] if k>=d else 0,prev[k],prev[k-d] if k>=d else 0))&255
        prev=a
        for xx,rgb,cell in points.get(yy,()):
            v=a[xx*d:xx*d+d]
            if (d==3 or v[3]>=250) and all(abs(v[z]-rgb[z])<=15 for z in range(3)):votes[cell]+=1
    return all(v>=8 for v in votes)

def pair(first,second,*,owner,index,served):
    # Device owner binding is supplied by a future adapter and is deliberately not
    # inferred from pixels. No HTTP completion or one frame suffices by itself.
    refuse(type(first) is type(second) is tuple and len(first)==len(second)==4)
    a,w,box,frame=first; b,other,another_box,other_frame=second
    if not (type(a) is type(b) is type(served) is int and 1<=served<=a and 250<=b-a<=3400
            and owner is not None and w==other==owner and box==another_box):
        return False
    return qualification(frame,box,index) and qualification(other_frame,box,index)
