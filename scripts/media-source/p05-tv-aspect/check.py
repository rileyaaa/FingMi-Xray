"""Validate virtual FIT/FILL/ZOOM samples, not stock Android execution."""
from pathlib import Path
import hashlib, subprocess, sys, tempfile

F="/usr/bin/ffmpeg"
W,H=320,240
# Deliberately distinguish outer/inner horizontal and vertical zones.
LEVEL=(34,73,116,164,213)
BW,BH=(8,6)
MODES=("FIT","FILL","ZOOM")
BARS=16  # digital black in the fixture's explicitly limited BT.601 luma

def clip(px,py,phase):
    x,y=min(BW-1,int(px*BW)),min(BH-1,int(py*BH))
    return LEVEL[(3*x+2*y+(x*y)%3+phase*(2+x%2))%len(LEVEL)]

def tool(args, stdin=None):
    return subprocess.run(args,input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          timeout=15,check=True).stdout

def ff(*args,stdin=None):
    return tool([F,"-v","error","-nostdin","-threads","1","-filter_threads","1",*args],stdin)

def input_clip(file):
    # Author Y directly. Gray-to-YUV and YUV-to-gray negotiate range differently
    # across FFmpeg versions; neither conversion belongs in a geometry test.
    uv=bytes([128])*(W*H//2)
    frames=[bytes(clip((x+.5)/W,(y+.5)/H,i) for y in range(H) for x in range(W))+uv
            for i in (0,1)]
    ff("-n","-f","rawvideo","-pix_fmt","yuv420p","-s",f"{W}x{H}","-r","8",
       "-color_range","tv","-i","pipe:0",
       "-c:v","libx264","-profile:v","baseline","-pix_fmt","yuv420p","-color_range","tv",
       "-crf","12","-threads:v","1","-fflags","+bitexact",str(file),
       stdin=8*frames[0]+8*frames[1])

def dimensions(cp, vw,vh,aspect):
    vals=tool(["java","-cp",str(cp),"P05Measure",str(vw),str(vh),str(aspect)]).splitlines()
    return {MODES[int(i)]:(int(w),int(h)) for i,w,h in (r.split() for r in vals)}

def realistic(file,vw,vh,mw,mh):
    # YUV420 strides require even pixel origins and sizes. For host rendering only,
    # extend measure by at most one pixel; evidence samples are far from boundaries.
    mw,mh=(mw//2)*2,(mh//2)*2
    filters=[f"scale={mw}:{mh}:flags=neighbor:in_range=tv:out_range=tv"]
    if mw>vw or mh>vh:
        filters.append(f"crop={min(mw,vw)}:{min(mh,vh)}:max(0\\,(iw-{vw})/2):max(0\\,(ih-{vh})/2)")
    if mw<vw or mh<vh:
        filters.append(f"pad={vw}:{vh}:(ow-iw)/2:(oh-ih)/2:black")
    raw=ff("-i",str(file),"-vf",",".join(filters),"-frames:v","9",
           "-pix_fmt","yuv420p","-color_range","tv","-f","rawvideo","pipe:1")
    n=vw*vh
    frame=n+n//2
    assert len(raw)==9*frame
    assert raw[n:frame]==bytes([128])*(frame-n)
    return raw[:n],raw[-frame:-frame+n]

ANCHORS=(.056,.151,.278,.399,.523,.644,.748,.852,.944)

def predict(vw,vh,mw,mh,phase):
    out={}
    left,top=(vw-mw)/2,(vh-mh)/2
    for ay in ANCHORS:
        y=int(ay*vh)
        for ax in ANCHORS:
            x=int(ax*vw)
            a,b=(x-left)/mw,(y-top)/mh
            # Ignore authored cell edges and compositor/decode rounding uncertainty.
            if .0<a<1.0 and .0<b<1.0:
                if min(a*BW%1,1-a*BW%1,b*BH%1,1-b*BH%1)<.095:continue
                out[(x,y)]=clip(a,b,phase)
            elif min(abs(a),abs(1-a),abs(b),abs(1-b))>.025:
                out[(x,y)]=BARS
    assert len(out)>=30
    return out

def pass_frame(raw,vw,vh,shape,phase):
    if len(raw)!=vw*vh:return False
    for (x,y),target in predict(vw,vh,*shape,phase).items():
        patch=sorted(raw[(y+dy)*vw+x+dx] for dy in range(-3,4) for dx in range(-3,4))
        if abs(patch[24]-target)>9 or patch[-5]-patch[4]>16:return False
    return True

def audit(cp,folder):
    clipfile=folder/"scale-test.mkv"
    input_clip(clipfile)
    # Same wide TV and 16:9 shapes; no 4:3 viewport where modes are visually equivalent.
    scores=[0,0]
    for vw,vh,candidates in [
        (1280,640,{"FIT":(853,640),"FILL":(1280,640),"ZOOM":(1280,960)}),
        (960,540,{"FIT":(720,540),"FILL":(960,540),"ZOOM":(960,720)}),
    ]:
        got=dimensions(cp,vw,vh,W/H)
        assert got==candidates,(vw,vh,got)
        print("P05_MODE_DIMENSIONS",vw,vh,*got.items(),flush=True)
        for primary, active in got.items():
            pair=realistic(clipfile,vw,vh,*active)
            for i,frame in enumerate(pair):
                assert pass_frame(frame,vw,vh,active,i),(vw,vh,primary,i)
                scores[0]+=1
                # A conversion to full-range gray is not an admissible shortcut.
                to_full=bytes(min(255,max(0,(v-16)*255//219)) for v in range(256))
                assert not pass_frame(frame.translate(to_full),vw,vh,active,i),("range",vw,vh,primary,i)
                scores[1]+=1
                for other,shape in got.items():
                    if other==primary:continue
                    assert not pass_frame(frame,vw,vh,shape,i),(vw,vh,primary,other,i)
                    scores[1]+=1
                assert not pass_frame(frame,vw,vh,active,1-i)
                assert not pass_frame(bytes(len(frame)),vw,vh,active,i)
                bad=bytearray(frame)
                x,y=next(iter(predict(vw,vh,*active,i)))
                for yy in range(y-5,y+6):bad[yy*vw+x-5:yy*vw+x+6]=b"\0"*11
                assert not pass_frame(bad,vw,vh,active,i)
                scores[1]+=3
    print("P05_ASPECT_HOST",scores[0],"valid /",scores[1],"wrong mode, range, frozen phase, black or obscured rejected")
    print("P05_SYNTHETIC_ASPECT_FIXTURE",clipfile.stat().st_size,hashlib.sha256(clipfile.read_bytes()).hexdigest())
    print("P05_ACTUAL_APP_LAYOUT_COMPOSITOR_NOT_RUN")

if __name__=="__main__":
    folder=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=folder,prefix="check-") as temp:
        build=Path(temp)
        tool(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(build),str(folder/"P05Measure.java")])
        audit(build,build)
