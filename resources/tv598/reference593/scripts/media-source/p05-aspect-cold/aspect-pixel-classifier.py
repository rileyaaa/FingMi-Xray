"""Pure host classifier for the same authored raw API30 frame and TV scale modes.

Production App and guest helper are unrelated. No shell or fetching is called here.
"""
import struct

ANCHORS=(.056,.151,.278,.399,.523,.644,.748,.852,.944)
LEVELS=(34,73,116,164,213)
MODES=("Original","Fill","Zoom")
NO="P05_STOCK_CAPTURE_UNWITNESSED"

def f32(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]

ASPECT=f32(320/240)

def _match(light,l,t,vw,vh,mode,phase):
    width,height=vw,vh
    deform=f32(f32(ASPECT/f32(vw/vh))-1)
    if mode=="Original":
        if deform>0:height=int(f32(vw/ASPECT))
        else:width=int(f32(vh*ASPECT))
    if mode=="Zoom":
        if deform>0:width=int(f32(vh*ASPECT))
        else:height=int(f32(vw/ASPECT))
    dx,dy=(vw-width)/2,(vh-height)/2
    good=0
    for ay in ANCHORS:
        y=int(vh*ay)
        b=(y-dy)/height
        for ax in ANCHORS:
            x=int(vw*ax)
            a=(x-dx)/width
            if 0<a<1 and 0<b<1:
                rx,ry=a*8%1,b*6%1
                if min(rx,1-rx,ry,1-ry)<.095:continue
                col,row=int(a*8),int(b*6)
                target=LEVELS[(3*col+2*row+col*row%3+phase*(2+col%2))%len(LEVELS)]
            else:
                if min(abs(a),abs(1-a),abs(b),abs(1-b))<=.025:continue
                target=-1
            s=sorted(light(l+u,t+v) for v in range(y-3,y+4) for u in range(x-3,x+4))
            if (s[24]>20 if target<0 else abs(s[24]-target)>9) or s[44]-s[4]>16:
                return False
            good+=1
    return good>=30

def recognize(data,g,box):
    if (type(g) is not tuple or len(g)!=2 or any(type(q) is not int for q in g)
        or not 640<=g[0]<=1920 or not 360<=g[1]<g[0] or 16+4*g[0]*g[1]>8_000_000
        or type(data) is not bytes or len(data)!=16+4*g[0]*g[1]
        or struct.unpack_from("<4I",data)!=(*g,1,1)
        or type(box) is not tuple or len(box)!=4 or any(type(i) is not int for i in box)):
        raise ValueError(NO)
    w,h=g;l,t,r,b=box
    if not (0<=l<r<=w and 0<=t<b<=h):return None
    vw,vh=r-l,b-t
    if vw<640 or vh<360 or abs(f32(f32(ASPECT/f32(vw/vh))-1))<.09:return None
    def light(x,y):
        off=16+4*(y*w+x)
        red,green,blue,alpha=data[off:off+4]
        if alpha<250:raise ArithmeticError
        return (red*54+green*183+blue*19+128)>>8
    answer=None
    try:
        for mode in MODES:
            for phase in (0,1):
                if _match(light,l,t,vw,vh,mode,phase):
                    if answer is not None:return None
                    answer=(mode,phase)
    except ArithmeticError:return None
    return answer
