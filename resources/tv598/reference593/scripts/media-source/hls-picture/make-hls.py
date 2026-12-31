"""Self-authored TV clear HLS picture; no external inputs, logs or network."""
from pathlib import Path
from hashlib import sha256
import subprocess,sys,os

WIDTH,HEIGHT,RATE=160,90,8
BITS=("1010011011010011","1100100100101011")
DECODE_BYTES=WIDTH*HEIGHT*3
CUT=32
DURATION=60
NAMES=[f"s{i:02d}.ts" for i in range(8)]

def authored():
    return tuple(bytes(228 if p[(4*y//HEIGHT)*4+(4*x//WIDTH)]=="1" else 24
                       for y in range(HEIGHT) for x in range(WIDTH) for _ in range(3)) for p in BITS)

def tool(args,*,data=None,stdout=subprocess.PIPE):
    return subprocess.run(["/usr/bin/ffmpeg","-hide_banner","-loglevel","error","-nostdin",
                           "-protocol_whitelist","pipe,file",*args],
                           input=data,check=True,timeout=45,stdout=stdout,stderr=subprocess.PIPE).stdout

def compile_fixture(out):
    if not out.is_absolute() or out.exists():raise ValueError("use new private output")
    out.mkdir(mode=0o700)
    first,second=authored()
    tool(["-f","rawvideo","-pix_fmt","rgb24","-video_size","160x90","-framerate","8","-i","pipe:0",
          "-f","lavfi","-i","sine=frequency=431:sample_rate=44100","-map","0:v","-map","1:a","-t","60",
          "-c:v","libx264","-preset","ultrafast","-threads","1","-pix_fmt","yuv420p","-g","64",
          "-keyint_min","64","-sc_threshold","0","-c:a","aac","-b:a","48k","-map_metadata","-1",
          "-f","hls","-hls_time","8","-hls_playlist_type","vod","-hls_flags","independent_segments",
          "-hls_segment_filename",str(out/"s%02d.ts"),str(out/"index.m3u8")],
        data=first*(CUT*RATE)+second*((DURATION-CUT)*RATE),stdout=subprocess.DEVNULL)
    index=(out/"index.m3u8").read_text(encoding="ascii")
    assert [s for s in index.splitlines() if s and not s.startswith("#")]==NAMES
    assert "#EXT-X-ENDLIST" in index and all((out/s).stat().st_size<350_000 for s in NAMES)
    assert {p.name for p in out.iterdir()}==set(NAMES)|{"index.m3u8"}
    for file in out.iterdir():file.chmod(0o600)

def decode_fixture(out):
    # Refuse before the decoder if any playlist entry is not the exact
    # self-generated local segment. Never ask FFmpeg to open external paths.
    assert out.is_absolute() and out.resolve(strict=True)==out and out.is_dir()
    index=out/"index.m3u8"
    assert index.is_file() and not index.is_symlink() and 100<=index.stat().st_size<=2000
    rows=index.read_text(encoding="ascii").splitlines()
    assert rows[:5]==["#EXTM3U","#EXT-X-VERSION:6","#EXT-X-TARGETDURATION:8",
                     "#EXT-X-MEDIA-SEQUENCE:0","#EXT-X-PLAYLIST-TYPE:VOD"]
    assert rows[5]=="#EXT-X-INDEPENDENT-SEGMENTS" and rows[-1]=="#EXT-X-ENDLIST"
    assert rows[6:-1]==[r for i,n in enumerate(NAMES)
                       for r in ("#EXTINF:"+("8.000000" if i<7 else "4.000000")+",",n)]
    for name in NAMES:
        f=out/name
        assert f.is_file() and not f.is_symlink() and 0<f.stat().st_size<=350_000
    d=tool(["-allowed_extensions","ts,m3u8","-i",str(out/"index.m3u8"),"-an","-f","rawvideo",
            "-pix_fmt","rgb24","pipe:1"])
    assert len(d)==DURATION*RATE*DECODE_BYTES
    return d

if __name__=="__main__":
    folder=Path(sys.argv[1]).absolute()
    compile_fixture(folder)
    decoded=decode_fixture(folder)
    print("P02_HLS_AUTHORED",(len(decoded)//DECODE_BYTES),"real decoded H.264 frames",
          sum(k.stat().st_size for k in folder.iterdir()),"bytes",sha256(decoded).hexdigest())
