"""Generate three bounded, original synthetic clips, with a genuinely indexed seekable archive."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
from tempfile import TemporaryDirectory

RATE=8
PRIMARY=104
ALTERNATE=64
ARCHIVE=74

def cli(program,args,timeout):
    return subprocess.run([program,*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,check=True,timeout=timeout).stdout

def checked(ffmpeg="ffmpeg",ffprobe="ffprobe",*,deadline=None,clock=time.monotonic):
    bound=clock()+55.0 if deadline is None else min(deadline,clock()+55.0)
    def run(program,args,timeout):
        left=bound-clock()
        if left<.8:raise ValueError("L07_EDGE_ASSET_DEADLINE")
        result=cli(program,args,min(timeout,left-.2))
        if clock()>=bound:raise ValueError("L07_EDGE_ASSET_DEADLINE")
        return result
    output=[]
    with TemporaryDirectory(prefix="l07-author-") as scratch:
        base=Path(scratch)
        assets=(("main","color=c=0x3b77a5:s=160x90:r=8",PRIMARY),
                ("backup","color=c=0x477f2d:s=160x90:r=8",ALTERNATE),
                ("archive","testsrc2=size=160x90:rate=8",ARCHIVE))
        for slot,recipe,duration in assets:
            dest=base/(slot+".mp4")
            run(ffmpeg,["-hide_banner","-loglevel","error","-nostdin","-f","lavfi","-i",recipe,
                        "-t",str(duration),"-c:v","libx264","-crf","29","-threads","1","-g",str(RATE),
                        "-keyint_min",str(RATE),"-sc_threshold","0","-pix_fmt","yuv420p","-movflags","+faststart",str(dest)],18)
            blob=dest.read_bytes()
            if not 1000<=len(blob)<=1048576 or blob[4:8]!=b"ftyp" or b"moov" not in blob[:65536]:
                raise ValueError("L07_EDGE_ASSET_MUX")
            raw=run(ffprobe,["-v","error","-count_frames","-show_entries",
                    "stream=codec_name,nb_read_frames,r_frame_rate,duration","-of","json",str(dest)],10)
            streams=json.loads(raw)["streams"]
            if (len(streams)!=1 or streams[0].get("codec_name")!="h264" or streams[0].get("r_frame_rate")!="8/1"
                or float(streams[0].get("duration",0))!=duration or int(streams[0].get("nb_read_frames",0))!=duration*RATE):
                raise ValueError("L07_EDGE_ASSET_PROBE")
            if slot=="archive":
                stamps=[]
                for value in ("2","12","42"):
                    frame=run(ffmpeg,["-hide_banner","-v","error","-nostdin","-ss",value,"-i",str(dest),
                                      "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],7)
                    if len(frame)!=160*90*3:raise ValueError("L07_EDGE_ASSET_SEEK_FRAME")
                    stamps.append(hashlib.sha256(frame).digest())
                if len(set(stamps))!=3:raise ValueError("L07_EDGE_ASSET_UNCHANGED")
            output.append(blob)
    if len(set(output))!=3:raise ValueError("L07_EDGE_ASSET_UNIQUE")
    return tuple(output)

if __name__=="__main__":
    for label,n,result in zip(("MAIN","BACKUP","ARCHIVE"),(PRIMARY,ALTERNATE,ARCHIVE),checked(),strict=True):
        print("L07_INDEXED_FIXTURE",label,n,len(result),hashlib.sha256(result).hexdigest())
