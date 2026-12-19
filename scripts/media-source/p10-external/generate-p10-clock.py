"""Deterministic TV-only synthesized H.264 clock, 320x180, 8fps, 85s; no inputs."""
from pathlib import Path
import hashlib
import subprocess
import sys

W,H,FPS,COUNT=320,180,8,680

def frame(tick):
    if type(tick) is not int or not 0<=tick<340:raise ValueError("P10_TEST_TICK_SCOPE")
    canvas=bytearray(bytes((41,54,66))*(W*H))
    def box(x,y,value):
        line=bytes((value,)*3)*18
        for r in range(2*y-12,2*y+12):
            first=3*(r*W+2*x-9)
            canvas[first:first+len(line)]=line
    tag=(13<<9)|tick
    for i in range(13):
        bit=(tag>>(12-i))&1
        box(17+11*i,21,239 if bit else 12)
        box(17+11*i,58,12 if bit else 239)
    return canvas

def generate(output):
    if output.exists():raise FileExistsError("choose a new synthetic output filename")
    if output.name!="p10_control.mp4":raise ValueError("P10_FIXED_OUTPUT_NAME")
    with subprocess.Popen(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n",
          "-f","rawvideo","-pix_fmt","rgb24","-video_size","320x180","-framerate","8",
          "-i","pipe:0","-an","-map_metadata","-1","-map_chapters","-1",
          "-pix_fmt","yuv420p","-c:v","libx264","-profile:v","high","-level:v","3.0",
          "-preset","medium","-crf","19","-threads","1","-g","16","-keyint_min","16",
          "-sc_threshold","0","-movflags","+faststart","-f","mp4",str(output)],
          stdin=subprocess.PIPE) as child:
        try:
            for i in range(COUNT):child.stdin.write(frame(i//2))
            child.stdin.close()
            if child.wait(timeout=25)!=0:raise ValueError("P10_FFMPEG_NONZERO")
        except BaseException:
            if child.poll() is None:child.kill()
            raise
    b=output.read_bytes()
    if not 0<len(b)<512000 or b[4:8]!=b"ftyp":raise ValueError("P10_FILM_FORMAT")
    print(len(b),hashlib.sha256(b).hexdigest())

if __name__=="__main__":generate(Path(sys.argv[1]))
