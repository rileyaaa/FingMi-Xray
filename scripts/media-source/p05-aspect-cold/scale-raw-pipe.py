"""Only the stock isolated emulator's normal raw screenshot, memory-only.
Nothing raw is returned to the workflow log, written, or attached.
"""
from pathlib import Path
from hashlib import sha256
import math,os,re,selectors,socket,struct,subprocess,time

SERIAL="emulator-5554"
APK="com.fongmi.android.tv"
MODE={"FIT":"Original","FILL":"Fill","ZOOM":"Zoom"}
NO="P05_STOCK_CAPTURE_UNWITNESSED"

def need(x,y):
    if not x:raise ValueError(y)

def dimension(g):
    return (type(g) is tuple and len(g)==2 and all(type(k) is int for k in g)
            and 640<=g[0]<=1920 and 360<=g[1]<g[0] and 16+4*g[0]*g[1]<=8_000_000)

def valid_header(raw,g):
    return len(raw)>=16 and struct.unpack_from("<4I",raw)==(*g,1,1)

def pipe(command,g,cut,*,clock=time.monotonic):
    need(dimension(g) and type(cut) is float and math.isfinite(cut) and 0.02<cut-clock()<=1.1,NO)
    expected=16+4*g[0]*g[1]
    try:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
            try:
                have=bytearray();accepted=False
                with selectors.DefaultSelector() as s:
                    s.register(p.stdout,selectors.EVENT_READ)
                    while True:
                        left=cut-clock()
                        need(left>0 and s.select(left),NO)
                        x=os.read(p.stdout.fileno(),min(65536,expected+1-len(have)))
                        if not x:break
                        have.extend(x)
                        need(len(have)<=expected,NO)
                        if not accepted and len(have)>=16:
                            need(valid_header(have,g),NO)
                            accepted=True
                need(accepted and len(have)==expected,NO)
                left=cut-clock()
                need(left>0 and p.wait(timeout=left)==0 and clock()<cut,NO)
                return bytes(have)
            finally:
                if p.poll() is None:p.kill();p.wait(timeout=1)
    except (OSError,subprocess.TimeoutExpired):raise ValueError(NO) from None

def camera(tv,sdk,installed,approved,*,host_serial,now=time.monotonic):
    def safe():
        return {name for _,name in socket.if_nameindex()}=={"lo"}
    sha,abi,attempt,accepted=approved
    sdk=Path(sdk)
    need(safe() and accepted is True and abi=="arm64-v8a" and attempt=="1"
         and type(sha) is str and re.fullmatch(r"[0-9a-f]{64}",sha) and sdk.is_absolute()
         and host_serial==SERIAL,
         "P05_STOCK_CAPTURE_SCOPE")
    adb=sdk/"platform-tools/adb"
    need(adb.is_file() and not adb.is_symlink() and os.access(adb,os.X_OK),"P05_STOCK_CAPTURE_ADB")
    sh=tv["shell"]
    need(tuple(sh("getprop",item,timeout=3) for item in
           ("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))==
           ("30","1","libndk_translation.so","1")
         and installed(sh,APK)==sha,"P05_STOCK_CAPTURE_IDENTITY")
    def capture(g,end):
        need(safe() and dimension(g),"P05_STOCK_CAPTURE_SCOPE")
        return pipe((str(adb),"-s",SERIAL,"exec-out","screencap"),g,end,clock=now)
    return capture

def classifier(java,classes):
    root=Path(classes)
    package=root/"org/fingmi593/wholeproof/RawScaleFrame.class"
    need(root.is_dir() and not root.is_symlink() and package.is_file() and not package.is_symlink(),
         "P05_STOCK_CAPTURE_DECODER")
    def recognize(data,g,box):
        need(dimension(g) and type(data) is bytes and len(data)==16+4*g[0]*g[1] and valid_header(data,g)
             and type(box) is tuple and len(box)==4 and all(type(i) is int for i in box),NO)
        try:
            p=subprocess.run((str(java),"-cp",str(root),"org.fingmi593.wholeproof.RawScaleFrame",
               *map(str,(*g,*box))),input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=1.8,check=True)
        except (OSError,subprocess.SubprocessError):raise ValueError(NO) from None
        s=re.fullmatch(rb"RAW_ASPECT_(FIT|FILL|ZOOM)_([01])\n",p.stdout) if len(p.stdout)<=40 else None
        return (MODE[s[1].decode("ascii")],int(s[2])) if s is not None else None
    return recognize
