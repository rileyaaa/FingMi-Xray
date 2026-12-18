"""Generate the test-only X14 clock from the pinned project synthetic MKV. Offline."""
from hashlib import sha256
from pathlib import Path
from subprocess import run
from sys import argv
from tempfile import TemporaryDirectory
from zipfile import ZipFile

W,H,FPS=320,180,12
BASE_PACK="38c6c59fb01e9dfccecacdccb2f7153be1ab42ead0982910f737daea92d2a897"
BASE_CLIP="bff092590de7c8d0646f16d229ea60de322574fe7c1814959808f8c0bee0d706"
PREFIX=(1,0,1,1)
FRAME=W*H*3//2


def main(folder, output):
    archive=folder/"synthetic-media-v1.zip"
    if sha256(archive.read_bytes()).hexdigest()!=BASE_PACK or output.exists():
        raise ValueError("X14_OPTICAL_INPUT_OR_TARGET_CHANGED")
    with ZipFile(archive) as pack:
        original=pack.read("tracks.mkv")
    if sha256(original).hexdigest()!=BASE_CLIP:
        raise ValueError("X14_OPTICAL_INPUT_OR_TARGET_CHANGED")
    with TemporaryDirectory(dir=output.parent,prefix="x14-") as temp:
        original_file=Path(temp)/"base.mkv"
        original_file.write_bytes(original)
        decoded=run(["ffmpeg","-v","error","-nostdin","-threads","1","-i",str(original_file),
                     "-map","0:v:0","-pix_fmt","yuv420p","-f","rawvideo","pipe:1"],
                    capture_output=True,check=True,timeout=30).stdout
        if len(decoded)!=FRAME*FPS*66:
            raise ValueError("X14_OPTICAL_SOURCE_FRAME_COUNT")
        pixels=bytearray(decoded)
        for i in range(len(pixels)//FRAME):
            original_offset=FRAME*i
            tick=i//3
            bits=PREFIX+tuple((tick>>bit)&1 for bit in range(8,-1,-1))
            for j,d in enumerate(bits):
                for y0,bit in ((30,d),(104,1-d)):
                    x0=26+22*j
                    # Touch only the small clock tiles. Preserve the stock
                    # picture outside them and neutralize inside-tile chroma.
                    for y in range(y0,y0+24):
                        pos=original_offset+y*W+x0
                        pixels[pos:pos+16]=bytes([225 if bit else 25])*16
                    for offset in (W*H, W*H*5//4):
                        for y in range(y0//2,y0//2+12):
                            pos=original_offset+offset+y*W//2+x0//2
                            pixels[pos:pos+8]=bytes([128])*8
        candidate=Path(temp)/"candidate.mkv"
        run(["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","yuv420p",
             "-video_size",f"{W}x{H}","-framerate",str(FPS),"-i","pipe:0","-i",str(original_file),
             "-map","0:v:0","-map","1:a","-map","1:s","-map_metadata","-1","-copyts",
             "-avoid_negative_ts","disabled","-metadata:s:a:0","language=eng",
             "-metadata:s:a:1","language=fra","-metadata:s:s:0","language=eng",
             "-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-profile:v","high","-level:v","1.2",
             "-color_range","tv","-preset","medium","-bf","2","-crf","22","-c:a","copy","-c:s","copy",
             str(candidate)],input=pixels,check=True,timeout=45)
        data=candidate.read_bytes()
        if not 0<len(data)<5*1024**2:
            raise ValueError("X14_OPTICAL_SIZE")
        with output.open("xb") as stream:
            stream.write(data)
    print("X14_SYNTHETIC_ASSET",len(data),sha256(data).hexdigest())


if __name__=="__main__":
    main(*map(Path,argv[1:]))
