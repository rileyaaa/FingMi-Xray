#!/usr/bin/env python3
"""Make the smaller P06 source that stays under the EXISTING six-MiB stock TV fixture limit."""
from pathlib import Path
import subprocess as sp
import runpy,sys,json,hashlib
D=Path(__file__).resolve().parent
G=runpy.run_path(str(D/"codec-producer-base.py"))
p=Path(sys.argv[1]).absolute()
if p.exists() or p.is_symlink():raise ValueError("P06_SMALL_FIXTURE_SCOPE")
# No content besides authored bars and fourteen calibrated pure quiet channels.
opts=["-n","-f","lavfi","-i",
      "color=c=0x232253:s=640x360:r=8:d=155,drawbox=x=16:y=24:w=270:h=118:c=0xD5C24C:t=fill"]
for _,_,layout,tones in G["TRACKS"]:
    f="|".join(f"if(gte(t\\,3)\\,0.10*sin(2*PI*{x}*t)\\,0)" for x in tones)
    opts.extend(("-f","lavfi","-i",f"aevalsrc={f}:s=48000:d=155:c={layout}"))
opts.extend(("-map","0:v:0","-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p",
             "-profile:v","baseline","-g","32","-threads:v","1","-crf","28","-map_metadata","-1","-fflags","+bitexact"))
for i,(codec,label,_,tones) in enumerate(G["TRACKS"]):
    opts.extend(("-map",f"{i+1}:a:0",f"-c:a:{i}",codec,f"-ac:a:{i}",str(len(tones)),
                 f"-b:a:{i}","32k" if i==0 else "64k",f"-metadata:s:a:{i}","title="+label,
                 f"-disposition:a:{i}","default" if i==0 else "0"))
G["ff"](*opts,str(p))
v,*a=(probe:=json.loads(sp.check_output([
    G["FFPROBE"],"-v","error","-show_format","-show_streams","-of","json",str(p)],timeout=20)))["streams"]
assert (v["codec_name"],v["width"],v["height"])==("h264",640,360)
assert 154.9<=float(probe["format"]["duration"])<155.2
assert 2*1024*1024<p.stat().st_size<=6*1024*1024
assert len(a)==3
r=0
for i,(codec,label,layout,channels) in enumerate(G["TRACKS"]):
    t=a[i]
    assert (t["codec_name"],t["tags"]["title"],t["channels"])==(codec,label,len(channels))
    assert (int(t["sample_rate"]),t["disposition"]["default"])==(G["RATE"],int(i==0))
    for sec in (11,37,82,130):
        got=G["pcm"](p,i,sec,len(channels))
        assert G["compare"](got,channels),(codec,sec,"signal")
        if i:assert not G["compare"](got,G["TRACKS"][1 if i==2 else 2][3])
        r+=len(channels)
    assert all(max(abs(x) for x in samples)<100 for samples in G["pcm"](p,i,1,len(channels)))
print("P06_STOCK_LIMIT_AUDIO 56/56 marker channel-times, 8/8 wrong six-channel controls, 3/3 silence")
print("P06_STOCK_LIMIT_MEDIA",p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest())
