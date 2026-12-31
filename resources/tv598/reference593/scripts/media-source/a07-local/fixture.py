"""Locally authored TV playback bytes; one M3U names one ordinary file URI."""
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess
import os
import stat

TITLE = "AtlasLocal593"
LEAVES = ("atlas-local.m3u", "atlas-local.mp4")
ROOT = "/storage/emulated/0"
A = "1010011011010011"
B = "1100100100101011"
DURATION = 84
BOUND = 30
W,H,RATE = 320,180,4


def reject(ok, code):
    if not ok:
        raise ValueError("A07_LOCAL_" + code)


def fixture_paths(nonce):
    reject(isinstance(nonce,str) and re.fullmatch("[a-f0-9]{16}",nonce), "NONCE")
    directory = ROOT + "/00-AtlasLocal593-" + nonce
    listing, movie = (directory + "/" + x for x in LEAVES)
    relative = "file://" + listing.removeprefix(ROOT + "/")
    playlist = ("#EXTM3U\n#EXTINF:-1 group-title=\"AtlasLocal\"," + TITLE +
                "\nfile://" + movie + "\n").encode("ascii")
    return directory, listing, movie, relative, playlist


def ff(*args, binary="/usr/bin/ffmpeg", data=None, timeout=24):
    x=subprocess.run((binary,*args),input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                     timeout=timeout,check=False)
    reject(x.returncode==0,"FIXTURE_TOOL_FAILED")
    return x.stdout


def grid(bits):
    return bytes(236 if bits[(4*y//H)*4+4*x//W]=="1" else 16
                 for y in range(H) for x in range(W))


def check_grid(frame, bits):
    return len(frame)==W*H and all(
        (frame[((2*j+1)*H//8+dy)*W+(2*i+1)*W//8+dx] >= 177 if bit=="1"
         else frame[((2*j+1)*H//8+dy)*W+(2*i+1)*W//8+dx] <= 72)
        for k,bit in enumerate(bits) for j,i in (divmod(k,4),)
        for dx in (-8,0,8) for dy in (-6,0,6))


def validate_movie(movie):
    info=json.loads(ff("-v","error","-show_streams","-show_format","-of","json",
                       str(movie),binary="/usr/bin/ffprobe"))
    streams=info["streams"]
    reject(len(streams)==1 and (streams[0]["codec_name"],streams[0]["width"],
            streams[0]["height"],streams[0]["r_frame_rate"],streams[0]["pix_fmt"])==
            ("h264",W,H,"4/1","yuv420p") and abs(float(info["format"]["duration"])-DURATION)<.05,
            "FIXTURE_FORMAT")
    for at,bits,wrong in ((3,A,B),(29,A,B),(31,B,A),(82,B,A)):
        frame=ff("-v","error","-ss",str(at),"-i",str(movie),"-frames:v","1","-f","rawvideo",
                 "-pix_fmt","gray","pipe:1")
        reject(check_grid(frame,bits) and not check_grid(frame,wrong),"FIXTURE_WRONG_PIXELS")
    data=movie.read_bytes()
    reject(0<len(data)<=524288,"FIXTURE_SIZE")
    return sha256(data).hexdigest()


def build_movie(movie):
    movie=Path(movie)
    reject(not movie.exists() and not movie.is_symlink(),"FIXTURE_NOT_FRESH")
    ff("-n","-v","error","-f","rawvideo","-pix_fmt","gray","-s",f"{W}x{H}","-r",str(RATE),
       "-i","pipe:0","-c:v","libx264","-threads:v","1","-crf","15","-pix_fmt","yuv420p",
       "-movflags","+faststart","-fflags","+bitexact",str(movie),
       data=grid(A)*(BOUND*RATE)+grid(B)*((DURATION-BOUND)*RATE))
    return validate_movie(movie)


def match_hash(output, path, digest):
    return isinstance(output,str) and re.fullmatch(
        re.escape(digest)+r"[ \t]+\*?"+re.escape(path),output) is not None

PIN="31efd920ec8163b3f23b1c63235ba4bb031d5ff68fcfcb09716f2a3afa84bb13"
SIZE=11949
ASSET=Path(__file__).resolve().with_name("local-a07-test.mp4")

def pinned_bytes(path=ASSET):
    reject(isinstance(path,Path),"PINNED_FIXTURE_TYPE")
    fd=os.open(path,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY)
    with os.fdopen(fd,"rb") as file:
        info=os.fstat(file.fileno())
        reject(stat.S_ISREG(info.st_mode) and info.st_size==SIZE,"PINNED_FIXTURE_SIZE")
        data=file.read(SIZE+1)
        reject(len(data)==SIZE and sha256(data).hexdigest()==PIN,"PINNED_FIXTURE_DIGEST")
        return data
