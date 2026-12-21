"""Authored synthetic VOD test. FFmpeg decodes actual frame bytes into JVM."""
from pathlib import Path
import argparse,hashlib,runpy,subprocess,tempfile

def call(argv,*,data=None,seconds=35):
    return subprocess.run(argv,input=data,stdout=subprocess.PIPE,check=True,timeout=seconds).stdout

Y=(34,67,102,138,175,209)
W,H=320,180
L=6
DURATION=72

def authored(line,phase):
    luma=bytearray(W*H)
    for py in range(H):
        for px in range(W):
            x,y=px*6//W,py*4//H
            luma[py*W+px]=Y[(x*3+y*5+x*y*2+line*(x+1)+phase*(y+2))%len(Y)]
    return bytes(luma)+bytes((128,))*(W*H//2)

def generate(target):
    for line in range(3):
        frames=b"".join(authored(line,phase)*(8*L) for phase in range(2))
        # Twelve authored seconds are repeated in one fixed-rate
        # 1x source. Each route has independently distinguishable two phases.
        out=Path(target)/f"atlas-v04-line-{line}.mp4"
        call(["/usr/bin/ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","yuv420p","-s","320x180",
              "-color_range","tv","-framerate","8","-i","pipe:0","-f","lavfi","-i",
              f"sine=frequency={440+220*line}:sample_rate=48000","-t",str(DURATION),"-vf",
              "loop=loop=5:size=96:start=0,setpts=N/8/TB","-c:v","libx264","-pix_fmt","yuv420p","-color_range","tv",
              "-crf","11","-g","48","-c:a","aac","-b:a","32k","-threads","1","-movflags","+faststart",str(out)],
             data=frames)
        yield out

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--sealed",action="store_true")
    sealed=cli.parse_args().sealed
    base=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="v04-pixels-") as tmp:
        p=Path(tmp)
        helper=Path(__file__).resolve().parent/"ui/LinePixels.java"
        java=p/"PixelCheck.java";java.write_text(JAVA)
        call(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",tmp,str(helper),str(java)])
        outcomes=[]
        if sealed:
            d=runpy.run_path(str(base/"line-catalog.py"))
            d["sealed_media"]()
            source=[base/"sealed"/row[0] for row in d["SEALED"]]
        else:
            source=generate(p)
        for line,file in enumerate(source):
            meta=call(["/usr/bin/ffprobe","-v","error","-select_streams","v:0","-show_entries",
                       "stream=duration,nb_frames","-of","csv=p=0",str(file)]).decode().strip()
            length,frames=meta.split(",");assert 71.8<=float(length)<=72.0 and frames=="576",meta
            for width,height in ((1280,640),(960,540)):
                for sec in (1,9,14,22,32,44,62,69):
                    frame=call(["/usr/bin/ffmpeg","-v","error","-ss",str(sec),"-i",str(file),"-vf",
                      f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=neighbor:in_range=tv,format=rgb24,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black",
                      "-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
                    assert len(frame)==width*height*3
                    out=call(["java","-cp",tmp,"org.fingmi593.wholeproof.PixelCheck",str(width),str(height),
                                  str(line),str(sec//6%2)],data=frame).decode()
                    assert out.strip()=="V04_FRAME_READY_WRONG_FROZEN_DARK_REFUSED",out
                    outcomes.append((line,width,sec))
            print("V04_PINNED_SYNTHETIC_LINE",line,file.stat().st_size,hashlib.sha256(file.read_bytes()).hexdigest())
        print(f"V04_REAL_H264_DECODED_NORMALIZED_PICTURES {len(outcomes)}/{len(outcomes)}; every wrong line, phase, occlusion and black discriminate")
        print("V04_ANDROID_PICTURES_OR_AUDIO_NOT_RUN")
JAVA=r"""
package org.fingmi593.wholeproof;
import java.io.*;
final class PixelCheck {
  public static void main(String[] args)throws IOException{
    int w=Integer.parseInt(args[0]),h=Integer.parseInt(args[1]),line=Integer.parseInt(args[2]),phase=Integer.parseInt(args[3]);
    byte[] raw=System.in.readAllBytes();
    if(raw.length!=w*h*3)throw new AssertionError("length");
    LinePixels.Pixels img=(x,y)->{
      int p=(y*w+x)*3;return ((raw[p]&255)<<16)|((raw[p+1]&255)<<8)|(raw[p+2]&255);
    };
    var seen=LinePixels.classify(img,0,0,w,h,w,h);
    if(seen==null||seen.line()!=line||seen.phase()!=phase)throw new AssertionError("frame "+seen+" "+line+"/"+phase);
    for(int g=0;g<3;g++)for(int t=0;t<2;t++)
      if((g!=line||t!=phase)&&seen.equals(new LinePixels.Match(g,t)))throw new AssertionError("wrong visual");
    if(LinePixels.classify((x,y)->0,0,0,w,h,w,h)!=null)throw new AssertionError("black");
    if(LinePixels.classify((x,y)->x>w/2?0:img.get(x,y),0,0,w,h,w,h)!=null)throw new AssertionError("overlay");
    System.out.println("V04_FRAME_READY_WRONG_FROZEN_DARK_REFUSED");
  }
}
"""
if __name__=="__main__":main()
