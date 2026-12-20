"""Make a private long running only H.264 aspect fixture for the normal TV player."""
from pathlib import Path
import sys, hashlib, json
import check as C

DURATION=144
RATE=8
SECONDS_PER_PHASE=8

def frame_at(f, at):
    return C.ff("-ss",str(at),"-i",str(f),"-frames:v","1","-f","rawvideo","-pix_fmt","gray","pipe:1")

def verify(f):
    inf=json.loads(C.tool(["/usr/bin/ffprobe","-v","error","-show_streams","-show_format","-of","json",str(f)]))
    [stream]=inf["streams"]
    assert (stream["codec_name"],stream["width"],stream["height"],stream["r_frame_rate"])==("h264",320,240,"8/1")
    assert 143.99<=float(inf["format"]["duration"])<=144.01
    assert stream["sample_aspect_ratio"]=="1:1"
    tests=0
    for seg in (0,1,2,3,4,7,11,17):
        for offset in (1,5,7):
            phase=seg%2
            img=frame_at(f,seg*SECONDS_PER_PHASE+offset)
            expected=C.predict(C.W,C.H,C.W,C.H,phase)
            assert len(img)==C.W*C.H
            assert all(abs(img[y*C.W+x]-v)<=9 for (x,y),v in expected.items())
            assert any(abs(img[y*C.W+x]-v)>9 for (x,y),v in C.predict(C.W,C.H,C.W,C.H,1-phase).items())
            tests+=1
    print(f"P05_LONG_VISUAL_FIXTURE {tests}/{tests} known phase timestamps / {tests} wrong phases rejected")
    print("P05_LONG_SHA",f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())

def create(f):
    if f.exists() or f.is_symlink():raise ValueError("fresh synthetic file required")
    pattern=tuple(bytes(C.clip((x+.5)/C.W,(y+.5)/C.H,phase) for y in range(C.H) for x in range(C.W))
                  for phase in (0,1))
    phases=b"".join(pattern[(i//(SECONDS_PER_PHASE*RATE))%2] for i in range(DURATION*RATE))
    C.ff("-n","-f","rawvideo","-pix_fmt","gray","-s",f"{C.W}x{C.H}","-r",str(RATE),"-i","pipe:0",
         "-vf","setsar=1/1","-c:v","libx264","-pix_fmt","yuv420p","-profile:v","baseline","-crf","12",
         "-threads:v","1","-fflags","+bitexact",str(f),stdin=phases)
    verify(f)

if __name__=="__main__":
    action,name=sys.argv[1:]
    f=Path(name)
    if action=="create":create(f)
    elif action=="validate":verify(f)
    else:raise ValueError("mode")
