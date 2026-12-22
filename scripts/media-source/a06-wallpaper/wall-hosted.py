"""Stock-only Android11 QA launcher; no APK building, signing, or global Android changes."""
from contextlib import contextmanager
from hashlib import sha1
from pathlib import Path
from runpy import run_path
import math,os,re,selectors,socket,subprocess,time
D=Path(__file__).resolve().parent
J=run_path(str(D/"wall-journey.py"))
A=run_path(str(D/"wall-stock-settings.py"))
CASE="A06_WALLPAPER_ROLLBACK";ABI="arm64-v8a";PKG="com.fongmi.android.tv"
JOB="android-test";VERSION=99
SDK=("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed")
PLATFORM=("30","1","libndk_translation.so","1")
MEDIA_SVC=PKG+"/.service.PlaybackService"
PIN={"tv-ci-live-import.py":"121b610e4a35be588d940694c1d6350d1c0e3b0d",
     "tv-ci-source-storage.py":"fcbdbf4e575af0855982fe841a5784f4425327c6",
     "tv-ci-media-proof.py":"bc82f73cf90b7ae00e05805a3ece38f1eec51807",
     "tv-ci-background.py":"afb2d37be9534f30c14f7bc0cd70608fb8488604"}

def need(ok,why):
    if not ok:raise ValueError(why)

def checked_module(root,name):
    f=(root/name)
    need(f.is_file() and not f.is_symlink(),"A06_WALL_DRIVER_STOCK_PIN")
    raw=f.read_bytes()
    need(sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==PIN[name],
        "A06_WALL_DRIVER_STOCK_PIN")
    return run_path(str(f))

def stock_identity(sh,sha):
    raw=sh("pm","path",PKG,timeout=4)
    match=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_.~+=/-]{1,180}/base[.]apk)",raw) if type(raw) is str else None
    need(match is not None and all(x not in ("",".","..") for x in match[1].split("/")[1:]),
         "A06_WALL_PACKAGE_PATH")
    got=sh("sha256sum",match[1],timeout=7)
    need(type(got) is str and re.fullmatch(sha+r"[ \t]+\*?"+re.escape(match[1]),got),"A06_WALL_PACKAGE_HASH")
    pid=sh("pidof",PKG,timeout=3)
    need(type(pid) is str and re.fullmatch(r"[1-9][0-9]{0,9}",pid),"A06_WALL_PACKAGE_PID")
    return pid

@contextmanager
def owned_route(active,cleanup,port):
    need(type(port) is int and 1024<=port<=65535,"A06_WALL_ROUTE_PORT")
    key="tcp:"+str(port)
    def read(io):
        raw=io.adb("reverse","--list",timeout=4)
        need(type(raw) is str and len(raw)<=400 and raw.isascii(),"A06_WALL_ROUTE_PACKET")
        return tuple(tuple(line.split()) for line in raw.splitlines() if line.strip())
    def owns(rows):
        return len(rows)==1 and len(rows[0]) in (2,3) and rows[0][-2:]==(key,key)
    need(not read(active),"A06_WALL_ROUTE_PREEXISTING")
    acknowledged=False
    def ack(out):
        nonlocal acknowledged
        need(type(out) is str and out in ("",str(port)),"A06_WALL_ROUTE_ACK")
        acknowledged=True
    try:
        # Bound registers the genuine successful command before its post-op
        # timing check; a successful late install still gets its cleanup.
        active.adb("reverse","--no-rebind",key,key,timeout=6,ack=ack)
        need(acknowledged and owns(read(active)),"A06_WALL_ROUTE_UNPROVEN")
        yield
    finally:
        if acknowledged:
            seen=read(cleanup)
            if owns(seen):cleanup.adb("reverse","--remove",key,timeout=5)
            need(not read(cleanup),"A06_WALL_ROUTE_NOT_RETIRED")

def admitted(ci,tv,receipt,abi,sha,version,cut,*,clock,interfaces,identity):
    who=receipt.who;doc=receipt.load()
    need(type(version) is int and version==VERSION==ci.get("A06_WALL_VERSION")
        and type(who) is dict and set(who)=={"run","attempt","source","job"}
        and who["attempt"]=="1" and who["job"]==JOB and type(who["run"]) is str
        and re.fullmatch(r"[1-9][0-9]{2,20}",who["run"])
        and type(who["source"]) is str and re.fullmatch(r"[a-f0-9]{40}",who["source"])
        and doc.get("v")==version and doc.get("identity")==who and doc.get("phase")=="ANDROID_READY"
        and doc.get("final") is None and abi==ABI and type(sha) is str and re.fullmatch(r"[a-f0-9]{64}",sha)
        and ci.get("A06_WALL_STEPS")=={CASE:J["STEPS"]}
        and doc.get("tests")=={ABI:{"install":"VERIFIED","apk_sha256":sha,"cases":{CASE:"STARTED"},"proof":{}}}
        and tv.get("PKG")==PKG and {n for _,n in interfaces()}=={"lo"},"A06_WALL_STOCK_SCOPE")
    need(type(cut) is float and math.isfinite(cut) and 468<=cut-clock()<=1120,"A06_WALL_STOCK_TIME")
    sh=tv["shell"]
    need(tuple(sh("getprop",k,timeout=4) for k in SDK)==PLATFORM and
         tv["adb"]("reverse","--list",timeout=4)=="","A06_WALL_STOCK_ENVIRONMENT")
    return identity(sh,sha)

def geometry(raw):
    if type(raw) is not str or len(raw)>200:return None
    rows=raw.splitlines()
    if len(rows) not in (1,2):return None
    a=re.fullmatch(r"Physical size: ([1-9][0-9]{2,3})x([1-9][0-9]{2,3})",rows[0])
    if a is None:return None
    ref=re.fullmatch(r"Override size: ([1-9][0-9]{2,3})x([1-9][0-9]{2,3})",rows[1]) if len(rows)==2 else a
    if ref is None:return None
    h,w=sorted(map(int,ref.groups()))
    return (w,h) if 120<=h<w<=1920 and h*w<=2_500_000 else None

def camera(executable,cut,*,clock=time.monotonic):
    # Official stock screencap in this known disposable emulator. Bytes
    # exist only in Python memory and are never written or reported.
    need(isinstance(executable,Path) and executable.is_absolute() and
         executable.parts[-2:]==("platform-tools","adb"),"A06_WALL_FRAME_TRANSPORT_SCOPE")
    cap=J["P"]["MAX_PNG"]
    try:
        with subprocess.Popen((str(executable),"-s","emulator-5554","exec-out","screencap","-p"),
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
            try:
                out=bytearray()
                with selectors.DefaultSelector() as pick:
                    pick.register(p.stdout,selectors.EVENT_READ)
                    while True:
                        remain=cut-clock()
                        need(.01<remain<=2.0 and pick.select(remain),"A06_WALL_FRAME_TIME")
                        b=os.read(p.stdout.fileno(),min(64*1024,cap+1-len(out)))
                        if not b:break
                        out.extend(b);need(len(out)<=cap,"A06_WALL_FRAME_BOUND")
                remain=cut-clock()
                need(remain>0 and p.wait(timeout=remain)==0 and clock()<cut and
                    out.startswith(J["P"]["PNG_SIGNATURE"]),"A06_WALL_FRAME_UNWITNESSED")
                return bytes(out)
            finally:
                if p.poll() is None:
                    p.kill();p.wait(timeout=1)
    except subprocess.TimeoutExpired:raise ValueError("A06_WALL_FRAME_TIME") from None
    except OSError:raise ValueError("A06_WALL_FRAME_UNWITNESSED") from None

def home_owner(sh,bg,pid):
    activity=PKG+"/.ui.activity.HomeActivity"
    def window():return bg["window_owner"](sh("dumpsys","window","displays",timeout=4))
    a=window()
    if not a or a[1]!=bg["component"](activity) or sh("pidof",PKG,timeout=4)!=pid:return None
    now,hist=bg["activity_records"](sh("dumpsys","activity","activities",timeout=4))
    if not now or now.component!=bg["component"](activity) or sum(r==now for r in hist)!=1:return None
    if window()!=a or sh("pidof",PKG,timeout=4)!=pid:return None
    dims=geometry(sh("wm","size",timeout=4))
    return ((int(pid),a[0]+":"+now.token,"HomeActivity"),dims) if dims and window()==a else None

def run_ready(ci,tv,receipt,*,abi,sha,version,deadline,emit,root,clock=time.monotonic,sleep=time.sleep,
              interfaces=socket.if_nameindex,capture=camera):
    # root is the known checked-out scripts/media-source directory of this
    # current hosted job. No injected packages or signing responsibilities.
    root=Path(root)
    live=checked_module(root,"tv-ci-live-import.py")
    storage=checked_module(root,"tv-ci-source-storage.py")
    proof=checked_module(root,"tv-ci-media-proof.py")
    bg=checked_module(root,"tv-ci-background.py")
    pid=admitted(ci,tv,receipt,abi,sha,version,deadline,clock=clock,interfaces=interfaces,identity=stock_identity)
    active=live["Bound"](tv,deadline-42.,clock,sleep)
    clean=live["Bound"](tv,deadline-15.,clock,sleep)
    require_home=lambda:home_owner(clean.sh,bg,pid)
    initial=require_home()
    need(initial is not None,"A06_WALL_START_HOME_UNWITNESSED")
    sdk=Path(os.environ["ANDROID_HOME"])/"platform-tools"/"adb"
    need(sdk.is_file() and not sdk.is_symlink(),"A06_WALL_FRAME_TRANSPORT_SCOPE")
    # No use of live import's media exercise; only the existing TV focus and ConfigDialog reader.
    d=live["driver"](storage,proof,active,clean,"0000000000000000")
    d.pid=pid

    def now_ms():return round(clock()*1000)
    def quiet(owner,cut):
        cur=require_home()
        if cur is None or cur[0]!=owner or now_ms()+900>cut:return False
        raw=clean.sh("dumpsys","media_session",timeout=4)
        services=clean.sh("dumpsys","activity","services",MEDIA_SVC,timeout=4)
        return (type(raw) is str and raw.startswith("MEDIA SESSION SERVICE (dumpsys media_session)") and
                raw.splitlines().count("User Records:")==1 and
                proof["parse"](raw,"Atlas593").status=="SESSION_MISSING" and
                bg["service_state"](services)==bg["ABSENT"] and require_home()==cur and now_ms()<cut)

    adapter=A["Ordinary"](d,pid=pid,home_token=require_home,
        photo=lambda t:capture(sdk,t/1000.,clock=clock),clean=quiet,route_clear=lambda:tv["adb"](
        "reverse","--list",timeout=4)=="",ms=now_ms,contract=J,sleep=sleep)
    seen=[]
    def local(fact):
        need(len(seen)<len(J["STEPS"]) and fact==J["STEPS"][len(seen)],"A06_WALL_EVIDENCE_ORDER")
        seen.append(fact)
        if len(seen)<len(J["STEPS"]):receipt.local_phase(ABI,CASE,fact);emit(fact)
    need(J["run"](adapter,local,ms=now_ms,deadline=int((deadline-20)*1000),reverse=lambda port:owned_route(active,clean,port))
         and tuple(seen)==J["STEPS"] and clock()<deadline-8. and stock_identity(clean.sh,sha)==pid,
         "A06_WALL_FINAL_SCOPE")
    receipt.local_phase(ABI,CASE,seen[-1]);emit(seen[-1])
    return True
