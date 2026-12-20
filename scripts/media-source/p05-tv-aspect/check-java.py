from pathlib import Path
import sys, tempfile, struct
import check as C

here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=here,prefix="java-scale-") as tmp:
    path=Path(tmp)
    C.tool(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-Xlint:all","-Werror",
            "-d",tmp,str(here/"ScalePixels.java"),str(here/"ScalePixelsHost.java"),str(here/"P05Measure.java")])
    f=path/"real.mkv";C.input_clip(f)
    for w,h in ((1280,640),(960,540)):
        pos=0; wire=[struct.pack(">ii",w,h)]
        for mode,(mw,mh) in enumerate(C.dimensions(path,w,h,C.W/C.H).values()):
            for phase,picture in enumerate(C.realistic(f,w,h,mw,mh)):
                wire.extend((struct.pack(">bb",mode,phase),picture))
                # Output of a real decoder in wrong projection/incorrect root crop.
                for x in range(3):
                    if x==0:
                        alt=bytes(w*h)
                    elif x==1:
                        alt=bytearray(picture)
                        points=C.predict(w,h,mw,mh,phase)
                        px,py=next(iter(points))
                        for j in range(py-5,py+6):alt[j*w+px-5:j*w+px+6]=b"\xff"*11
                    else:
                        # Horizontal mirror is not an authorized layout reinterpretation.
                        alt=b"".join(picture[k:k+w][::-1] for k in range(0,len(picture),w))
                    wire.extend((struct.pack(">bb",-1,phase),alt))
                    pos+=1
        assert pos==18
        result=C.tool(["java","-cp",tmp,"org.fingmi593.wholeproof.ScalePixelsHost"],b"".join(wire))
        print(f"{w}x{h}",result.decode().rstrip(),flush=True)
print("P05_STOCK_REMOTE_AND_ANDROID_NOT_RUN")
