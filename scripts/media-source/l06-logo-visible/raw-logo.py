"""Optional bounded host-memory Android11 screencap variant, local tests only."""
from pathlib import Path
import math,os,selectors,socket,struct,subprocess,time
from runpy import run_path
D=Path(__file__).resolve().parent
O=run_path(str(D/"owned_frame.py"))
L=O["L"]
MAX=8_000_000

def need(ok,why):
    if not ok:raise ValueError(why)

def geometry(g):
    return (type(g) is tuple and len(g)==2 and all(type(n) is int and 120<=n<=1920 for n in g)
            and g[0]!=g[1] and 16+4*g[0]*g[1]<=MAX)

def header(raw,g):
    need(geometry(g) and type(raw) in (bytes,bytearray) and 16<=len(raw)<=MAX,"L06_LOGO_RAW_HEADER")
    w,h,fmt,colors=struct.unpack_from("<4I",raw)
    # The exact API30 AOSP uncompressed header on the attested x86-64 guest:
    # one RGBA_8888 raster, sRGB, no stride in the pipe and no tail bytes.
    need((w,h)==g and fmt==colors==1,"L06_LOGO_RAW_FORMAT")
    return 16+4*w*h

def classify(raw,box,index,g):
    end=header(raw,g)
    need(type(raw) is bytes and len(raw)==end,"L06_LOGO_RAW_SIZE")
    w,h=g
    need(type(box) is tuple and len(box)==4 and all(type(n) is int for n in box)
         and type(index) is int and index in (0,1),"L06_LOGO_RAW_ROLE")
    x,y,right,bottom=box
    bw,bh=right-x,bottom-y
    need(0<=x<right<=w and 0<=y<bottom<=h and 24<=bw<=240 and 18<=bh<=180
         and abs(bw*3-bh*4)<=max(4,bh//14),"L06_LOGO_RAW_ROI")
    for j in range(3):
        for i in range(4):
            rgb=L["PATTERNS"][index][j*4+i]
            hits=0
            for v in (3,5,7):
                for u in (3,5,7):
                    xx=x+((10*i+u)*bw)//40; yy=y+((10*j+v)*bh)//30
                    p=16+4*(w*yy+xx)
                    hits+=raw[p+3]>=250 and all(abs(raw[p+k]-rgb[k])<=15 for k in range(3))
            if hits<8:return False
    return True

def packet(command,g,stop,*,clock=time.monotonic):
    need(geometry(g) and type(stop) is float and math.isfinite(stop)
         and .025<stop-clock()<=2,"L06_LOGO_RAW_TIME")
    expected=16+4*g[0]*g[1]
    why="L06_LOGO_RAW_NO_FIRST_BYTE"
    try:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
            try:
                val=bytearray();checked=False
                with selectors.DefaultSelector() as select:
                    select.register(p.stdout,selectors.EVENT_READ)
                    while True:
                        left=stop-clock()
                        need(left>0 and select.select(left),why)
                        data=os.read(p.stdout.fileno(),min(65536,expected+1-len(val)))
                        if not data:break
                        val.extend(data)
                        need(len(val)<=expected,"L06_LOGO_RAW_SIZE")
                        if not checked and len(val)>=16:
                            need(header(val,g)==expected,"L06_LOGO_RAW_FORMAT")
                            checked=True
                        why="L06_LOGO_RAW_INCOMPLETE"
                need(checked and len(val)==expected,"L06_LOGO_RAW_SIZE")
                why="L06_LOGO_RAW_EXIT_TIMEOUT"
                left=stop-clock()
                need(left>0,why)
                need(p.wait(timeout=left)==0,"L06_LOGO_RAW_EXIT")
                need(clock()<stop,why)
                return bytes(val)
            finally:
                if p.poll() is None:p.kill();p.wait(timeout=1)
    except subprocess.TimeoutExpired:raise ValueError(why) from None
    except OSError:raise ValueError("L06_LOGO_RAW_TRANSPORT") from None

def camera(scope,serial,platform,g,outer,*,clock=time.monotonic,
           interfaces=lambda:tuple(n for _,n in socket.if_nameindex()),read=packet):
    exe=O["admitted"](scope,serial,platform,interfaces())
    need(geometry(g) and type(outer) is float and math.isfinite(outer),"L06_LOGO_RAW_ROLE")
    return read((str(exe),"-s",O["SERIAL"],"exec-out","screencap"),g,min(outer,clock()+2.0),clock=clock)

def pair(first,second,*,owner,index,served,g):
    need(type(first) is type(second) is tuple and len(first)==len(second)==4,"L06_LOGO_RAW_ROLE")
    a,w,box,frame=first; b,other,another_box,other_frame=second
    if not (type(a) is type(b) is type(served) is int and 1<=served<=a and 250<=b-a<=3400
            and owner is not None and w==other==owner and box==another_box):
        return False
    return classify(frame,box,index,g) and classify(other_frame,box,index,g)

def owned_raw_pair(scope,serial,platform,expected,served,deadline,*,owner,frame,layout,
                   interfaces=lambda:tuple(n for _,n in socket.if_nameindex()),clock=time.monotonic,sleep=time.sleep):
    # 'layout' comes from the separately admitted stock display read. A
    # raster must never establish its own orientation or window identity.
    O["admitted"](scope,serial,platform,interfaces())
    need(type(deadline) is float and 4.0<=deadline-clock()<=65.0 and
         type(expected) is tuple and len(expected)==5 and expected[-1] in ("Fixture0","Fixture1")
         and type(served) is int and served>0,"L06_LOGO_RAW_ROLE")
    g=layout()
    need(geometry(g),"L06_LOGO_RAW_ROLE")
    def take():
        start=clock()
        need(deadline-start>.8,"L06_LOGO_RAW_TIME")
        a=owner()
        need(O["identity"](a)==expected and layout()==g,"L06_LOGO_OWNER_CHANGED")
        region=L["owned_logo_roi"](a.xml,expected[-1])
        before=round(clock()*1000)
        need(before>=served,"L06_LOGO_BODY_NOT_COMPLETE")
        raw=frame(scope,serial,platform,g,min(deadline-.2,clock()+2.),clock=clock,interfaces=interfaces)
        b=owner()
        need(O["identity"](b)==expected and layout()==g and L["owned_logo_roi"](b.xml,expected[-1])==region,
             "L06_LOGO_OWNER_CHANGED")
        need(clock()<deadline and clock()-start<=3.5,"L06_LOGO_RAW_TIME")
        return before,expected,region,raw
    a=take();sleep(.3);b=take()
    return pair(a,b,owner=expected,index=("Fixture0","Fixture1").index(expected[-1]),served=served,g=g)

