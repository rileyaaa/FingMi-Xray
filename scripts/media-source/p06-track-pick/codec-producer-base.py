"""Generate and verify an ordinary TV codec/track fixture; no app or network."""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import subprocess as sp
import sys

FFMPEG="/usr/bin/ffmpeg"
FFPROBE="/usr/bin/ffprobe"
RATE=48000
TRACKS=(
    ("aac","Atlas AAC Stereo","stereo",(223,349)),
    ("ac3","Atlas AC-3 5.1","5.1",(271,367,479,61,569,677)),
    ("eac3","Atlas E-AC-3 5.1","5.1",(293,389,503,79,593,701)),
)
ALL=tuple(n for _,_,_,tones in TRACKS for n in tones)
VIDEO=("h264",640,360)
LENGTH=74
CHECK_SEC=11
FRAME_COUNT=RATE


def proc(argv,timeout=55):
    return sp.run(argv,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,
                  timeout=timeout,check=True).stdout


def ff(*args,timeout=55):
    return proc([FFMPEG,"-nostdin","-v","error","-threads","1","-filter_threads","1",*args],timeout)


def fixture(target):
    if target.exists() or target.is_symlink():
        raise ValueError("CHOOSE_FRESH_FIXTURE")
    # Primary colors mark true requested media; audio frequencies distinguish codec,
    # channel and silence rather than inferring decoding from metadata alone.
    args=["-n","-f","lavfi","-i",f"testsrc2=size=640x360:rate=8:duration={LENGTH}"]
    for _,_,layout,tones in TRACKS:
        # The first 3 seconds are deliberately silent; then low-amplitude signs
        # are distinct per channel, safely below full scale in the synthetic file.
        expressions="|".join(f"if(gte(t\\,3)\\,0.10*sin(2*PI*{freq}*t)\\,0)" for freq in tones)
        args.extend(("-f","lavfi","-i",f"aevalsrc={expressions}:s={RATE}:d={LENGTH}:c={layout}"))
    args.extend(("-map","0:v:0","-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p",
                 "-profile:v","baseline","-g","32","-threads:v","1","-crf","29",
                 "-map_metadata","-1","-fflags","+bitexact"))
    for i,(codec,label,_,tones) in enumerate(TRACKS):
        args.extend(("-map",f"{i+1}:a:0",f"-c:a:{i}",codec,f"-ac:a:{i}",str(len(tones)),
                     f"-b:a:{i}","128k" if i==0 else "384k",
                     f"-metadata:s:a:{i}","title="+label,f"-disposition:a:{i}","default" if i==0 else "0"))
    ff(*args,str(target))


def streams(target):
    r=json.loads(proc([FFPROBE,"-v","error","-show_streams","-show_format","-of","json",str(target)]))
    v,*a=r["streams"]
    assert (v["codec_name"],v["width"],v["height"])==VIDEO
    assert 73.5 <= float(r["format"]["duration"]) <= 74.2
    assert len(a)==len(TRACKS)
    for i,((codec,title,layout,tones),s) in enumerate(zip(TRACKS,a)):
        assert s["codec_type"]=="audio" and (s["codec_name"],s["channels"],s["tags"]["title"])==(codec,len(tones),title)
        assert int(s["sample_rate"])==RATE and s["disposition"]["default"]==int(i==0)
        assert s["channel_layout"] in (layout,"5.1(side)") if len(tones)==6 else s["channel_layout"]==layout
    return a


def pcm(target, index, start, n):
    raw=ff("-ss",str(start),"-i",str(target),"-map",f"0:a:{index}","-t","1",
           "-c:a","pcm_s16le","-f","s16le","pipe:1",timeout=15)
    data=array("h",raw)
    if sys.byteorder!="little":data.byteswap()
    if len(data)!=n*FRAME_COUNT:raise ValueError("AUDIO_FRAME_LENGTH")
    return [data[i::n] for i in range(n)]


def signal(channel, tone):
    # Quarter-rate sample, still unaliased for all 14 low-frequency tones.
    x=channel[::4]
    s=c=0.0
    for i,value in enumerate(x):
        p=2*math.pi*tone*i/(RATE//4)
        s+=value*math.sin(p)
        c+=value*math.cos(p)
    return 2*math.hypot(s,c)/(len(x)*32768)


def compare(channels, tones):
    if len(channels)!=len(tones) or any(len(x)!=FRAME_COUNT for x in channels):
        return False
    for channel, target in zip(channels,tones):
        marker=signal(channel,target)
        foreign=max(signal(channel,f) for f in ALL if f!=target)
        if not 0.030 <= marker <= 0.19 or foreign*3 >= marker:
            return False
    return True


def audit(target):
    streams(target)
    tested=0
    decoded=[]
    for i,(_,_,_,tones) in enumerate(TRACKS):
        data=pcm(target,i,CHECK_SEC,len(tones))
        assert compare(data,tones),(i,"TRACK_TONE")
        assert all(max(abs(p) for p in x)<100 for x in pcm(target,i,1,len(tones))),(i,"WRONG_TIME")
        decoded.append(data)
        tested+=len(tones)
    rejects=0
    for data,tones in ((decoded[1],TRACKS[2][3]),
                       (decoded[2],TRACKS[1][3]),
                       (decoded[1][::-1],TRACKS[1][3]),
                       (decoded[2][::-1],TRACKS[2][3]),
                       ([decoded[0][0]]*2,TRACKS[0][3]),
                       ([decoded[1][0]]*6,TRACKS[1][3]),
                       ([array("h",[0])*FRAME_COUNT]*6,TRACKS[2][3])):
        assert not compare(data,tones),"WRONG_TRACK_OR_SILENCE_ACCEPTED"
        rejects+=1
    print("P06_NORMAL_CODEC_HOST",len(TRACKS),"sample routes",tested,"distinct calibrated channels;",
          len(TRACKS),"silent-time controls;",rejects,"wrong-track/channel controls refused")
    print("P06_FORMAT_FIXTURE",target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest())
    print("P06_ANDROID_DEVICE_OUTPUT_NOT_RUN")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("make","check"))
    cli.add_argument("target",type=Path)
    args=cli.parse_args()
    if args.action=="make":fixture(args.target)
    audit(args.target)
