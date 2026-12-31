"""Narrow stock API30 V04 adapter. Not a workflow or a mode trigger."""
from pathlib import Path
from dataclasses import replace
import hashlib,re,runpy,socket,time

here=Path(__file__).resolve().parent
ORDER=runpy.run_path(str(here/"stock-line-order.py"))
CAT=runpy.run_path(str(here/"line-catalog.py"))
PINS={
 "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
 "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
 "tv-ci-av1-engine-ab.py":"99907c4e03d37f52c6269643b101d0b1ac8ad439",
 "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
}
APP="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof"
INSTRUMENT=HELPER+"/.WholeProof"
SCOPE="tv-vod-line-fallback"
TAIL_SCOPE="tv-vod-line-tail"
ABI="arm64-v8a"
SHA=re.compile("[0-9a-f]{64}")
FLAGS=re.compile(r"V04_LINE_STRIP_READY;([1-4]);([0-4])\Z")
FLAG_READ_REFUSALS=frozenset("V04_FLAG_READ_"+x for x in (
    "ROOT","ROOT_NOT_RETURNED","ROOT_LOST_ON_READBACK","ROOT_WINDOW_ID","ROOT_PACKAGE",
    "ROOT_NOT_VISIBLE","ROOT_DISABLED","WINDOW","OUTER_BOUNDS","OCCLUDED","BODY","TITLE_OR_ROW","ROW_BOUNDS",
    "INPUT_FOCUS","CELL_SET","CELL_EVIDENCE","ROW_FOCUS","UNSTABLE"))

def must(ok,why):
    if not ok:raise ORDER["Stop"](why)

def load(base,rel,pin=None):
    p=base/rel
    must(p.is_file() and not p.is_symlink() and p.stat().st_size<=96000,"V04_STOCK_FILE_SCOPE")
    data=p.read_bytes()
    sha=hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
    must(sha==(pin or PINS[rel]),"V04_STOCK_FILE_PIN")
    return runpy.run_path(str(p))

def helper_payload(raw, mode):
    if mode not in ("V04_LINE_FLAGS","V04_LINE_PICTURE") or type(getattr(raw,"stdout",None)) is not str \
            or raw.returncode!=0 or len(raw.stdout)>512 or not raw.stdout.isascii():
        return None
    head,tail="INSTRUMENTATION_STATUS: probe=",("INSTRUMENTATION_STATUS_CODE: 1",
                 "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1")
    fields=tuple(x.strip() for x in raw.stdout.splitlines() if x.strip())
    if len(fields)!=4 or fields[1:]!=tail or not fields[0].startswith(head):return None
    seen=fields[0][len(head):]
    return seen if (FLAGS.fullmatch(seen) if mode=="V04_LINE_FLAGS" else ORDER["parse_packet"](seen)) else None

def flag_payload(raw):
    hit=helper_payload(raw,"V04_LINE_FLAGS")
    if hit is not None:return hit
    # Only authenticated instrumentation control grammar and finite codes.
    # Failure never produces a shape/selection and never publishes raw text.
    data=getattr(raw,"stdout",None)
    if getattr(raw,"returncode",None)==0 and type(data) is str and len(data)<=512 and data.isascii():
        field=tuple(x.strip() for x in data.splitlines() if x.strip())
        prefix="INSTRUMENTATION_STATUS: probe="
        if len(field)==4 and field[0].startswith(prefix) and field[1:]==(
                "INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"):
            hit=field[0][len(prefix):]
            if hit in FLAG_READ_REFUSALS:raise ORDER["Stop"](hit)
    raise ORDER["Stop"]("V04_FLAG_READ_WIRE_UNWITNESSED")


class Driver:
    def __init__(self,tv,vod,codec,engine,controls,session,observe,proof,origin,journal,uid,deadline,verify_install):
        self.tv,self.vod,self.codec,self.eng,self.controls=tv,vod,codec,engine,controls
        self.session,self.observe,self.proof,self.origin,self.journal=session,observe,proof,origin,journal
        self.uid,self.deadline,self.verify_install=uid,deadline,verify_install
        self.sh=tv["shell"];self.identity=None;self._owner=None;self.in_full=False
    def now(self):return time.monotonic()
    def pause(self,s):time.sleep(s)
    def signed_identity(self):return self.verify_install()
    def isolated(self):
        return {n for _,n in socket.if_nameindex()}=={"lo"} and self.sh("getprop","sys.boot_completed",timeout=3)=="1"
    def owner(self):
        w=self.vod["current_window"](self.tv,"VideoActivity")
        p=self.sh("pidof",APP,timeout=3)
        return ORDER["Owner"](int(p),"VideoActivity",w,APP) if w is not None and re.fullmatch("[1-9][0-9]{0,8}",p) else None
    def check(self,label="V04_STOCK_OWNER_CHANGED"):
        must(self.identity is not None and self.owner()==self.identity and self.now()<self.deadline-40.,label)
    def wait(self,fn,budget,reason):
        stop=min(self.deadline-50.,self.now()+budget)
        while self.now()<stop:
            self.check()
            item=fn()
            if item and self.now()<stop:
                return item
            self.pause(.25)
        raise ORDER["Stop"](reason)
    def open_catalog(self):
        # Fresh installation uses its normal default. The active engine is
        # witnessed on each tested line, never inferred from the settings.
        self._owner=self.vod["show_catalog"](self.tv,self.origin,self.journal,lambda _:None)
        self.identity=self.owner()
        must(self.identity is not None and str(self.identity.pid)==self._owner.pid,"V04_STOCK_CATALOG_IDENTITY")
        self.inspect,self.stock_key=self.vod["direct_detail"](self.tv,self._owner,self.controls)
        prior=self.wait(self.inspect,11.,"V04_INITIAL_OWNED_DETAILS")
        primary=CAT["PATHS"][0]
        if not self.journal.started_payload(primary) and not ORDER["sample"](self.clock(),self.identity):
            # Ordinary auto-start can win. Only one normal episode key is
            # allowed, after a real same-activity focused detail read.
            self.vod["prime_detail"](self.tv,prior,self.inspect,self.stock_key,lambda _:None)
            self.vod["choose_dpad"]({**self.tv,"key":self.stock_key},self.inspect,"episode",{ORDER["LABEL"]})
            self.check()
            current=self.inspect()
            must(current is not None and current.focus is not None and current.focus[:2]==("episode",ORDER["LABEL"])
                 and self.inspect()==current,"V04_PRIMARY_EPISODE_FOCUS")
            if not self.journal.started_payload(primary) and not ORDER["sample"](self.clock(),self.identity):
                self.stock_key("DPAD_CENTER")
        return self.identity
    def clock(self):
        self.check()
        early=self.codec["guest_tick"](self.sh)
        data=self.vod["observed_episode"](self.sh("dumpsys","media_session",timeout=3),ORDER["LABEL"],self.proof)
        late=self.codec["guest_tick"](self.sh)
        self.check()
        if (data is None or data.owner[0]!=self.identity.pid or data.owner[1]!=self.uid
                or not 0<=late-early<=1300):
            return None
        return ORDER["Clock"](self.identity,ORDER["LABEL"],data.record_tag,
                             data.updated,late,data.position,data.speed,data.status=="PLAYING" and data.active is True)
    def visible(self,mode):
        self.check()
        raw=self.sh("am","instrument","-w","-r","-e","mode",mode,INSTRUMENT,timeout=5,check=False)
        self.check()
        return flag_payload(raw) if mode=="V04_LINE_FLAGS" else helper_payload(raw,mode)
    def flag(self):
        mark=self.visible("V04_LINE_FLAGS")
        m=FLAGS.fullmatch(mark) if mark else None
        return ORDER["Flag"](self.identity,int(m[1])-1,int(m[2])-1) if m else None
    def photo(self):
        return self.visible("V04_LINE_PICTURE")
    def full(self):
        self.check()
        # The photo helper rereads the true fullscreen/no-overlay state and
        # same focused root before and after each individual screenshot.
        return self.in_full
    def require_key_scope(self,owner,label):
        self.check()
        must(owner==self.identity and label==ORDER["LABEL"] and not self.in_full,"V04_STOCK_KEY_SCOPE")
    def prepare_navigation(self):
        self.check()
        first=self.inspect()
        must(first is not None and first.focus is not None,"V04_STOCK_DETAIL_FOCUS")
        # renderDetail can focus the playing preview, not an actionable row.
        # Use the stock validated preview→flag transition at most once;
        # an ambiguous/consumed key receives no retry or synthetic fallback.
        def key(name):
            self.check()
            self.stock_key(name)
        self.vod["prime_detail"](self.tv,first,self.inspect,key,lambda _:None)
        self.check()
    def full_episode(self,owner,label):
        self.require_key_scope(owner,label)
        self.prepare_navigation()
        nav={**self.tv,"key":self.stock_key}
        self.vod["choose_dpad"](nav,self.inspect,"episode",{label})
        self.check()
        self.stock_key("DPAD_CENTER")
        self.in_full=bool(self.controls("OWNED_FULLSCREEN",timeout=5))
        self.check()
        return self.in_full
    def engine(self,owner):
        if owner!=self.identity or not self.in_full:return ""
        def view(mode,timeout):
            self.check()
            hit=self.controls(mode,timeout=timeout)
            self.check()
            return hit
        def sample_stock():
            self.check()
            got=self.vod["observed_episode"](self.sh("dumpsys","media_session",timeout=3),ORDER["LABEL"],self.proof)
            self.check()
            return got if got is not None and got.owner[0]==owner.pid and got.owner[1]==self.uid else None
        return "EXO" if self.eng["active"]("EXO",view,sample_stock,self.codec["same"],self.tv["require"]) else ""
    def normal_back_to_detail(self,owner):
        self.check()
        if owner!=self.identity or not self.in_full or not self.controls("OWNED_FULLSCREEN",timeout=4):
            return False
        self.stock_key("BACK")
        self.in_full=False
        return bool(self.wait(self.inspect,6.,"V04_BACK_DETAIL_READ"))
    def focus_current_flag(self,owner,expected):
        self.check()
        if owner!=self.identity or self.in_full:return False
        f=self.flag()
        must(f is not None and f.selected==expected,"V04_FLAG_RESTORED_SELECTION_UNWITNESSED")
        if f.focus==expected:
            must(self.flag()==f,"V04_FLAG_FOCUSED_PAIR_CHANGED")
            return True
        self.prepare_navigation()
        def marked():
            normal=self.inspect()
            if normal and normal.focus and normal.focus[0]=="flag":
                read=self.flag()
                if read is not None and read.focus==read.selected==expected and normal.focus[1]=="":
                    return replace(normal,focus=("flag",CAT["LABELS"][expected],normal.focus[2]))
                return None
            return normal
        self.vod["choose_dpad"]({**self.tv,"key":self.stock_key},marked,"flag",{CAT["LABELS"][expected]})
        here=self.flag()
        must(here is not None and here.selected==here.focus==expected and self.flag()==here,
             "V04_FLAG_AFTER_NAV_UNWITNESSED")
        return True
    def key_right(self,owner):
        self.check()
        if owner!=self.identity or self.in_full:return False
        a=self.flag()
        if a is None or a.focus!=a.selected or a.selected not in (0,1) or self.flag()!=a:return False
        self.stock_key("DPAD_RIGHT")
        return True
    def normal_release(self,owner):
        if not self.normal_back_to_detail(owner):return False
        self.stock_key("BACK")
        self.tv["wait"](lambda:self.vod["current_window"](self.tv,"HomeActivity")
                                or self.vod["current_window"](self.tv,"VodActivity"),
                        "V04_BACK_TO_CATALOG_NOT_WITNESSED",6)
        return self.observe["strict_release"](self.tv,self.vod,self.session,owner.pid,
                     min(self.deadline-40.,self.now()+13.))

def run(tv,proof,controls,report,*,base,scope,declared_abi,apk_sha,helper_sha,media,seed_mkv,deadline,version):
    base=Path(base); job=tv.get("REPORT")
    doc=job.load() if job else {}
    row=doc.get("tests",{}).get(ABI,{})
    tail=scope==TAIL_SCOPE
    case=ORDER["TAIL_CASE" if tail else "CASE"]
    must(scope in (SCOPE,TAIL_SCOPE) and declared_abi==ABI and callable(report) and callable(controls)
        and type(version) is int and version==(70 if tail else 69)
        and doc.get("v")==version and doc.get("identity")==job.who
        and job.who["attempt"]=="1" and set(doc.get("tests",{}))=={ABI} and doc.get("phase")=="ANDROID_READY"
        and row.get("install")=="VERIFIED" and row.get("apk_sha256")==apk_sha
        and row.get("cases",{}).get(case)=="STARTED"
        and type(apk_sha) is str and SHA.fullmatch(apk_sha) and type(helper_sha) is str and SHA.fullmatch(helper_sha),
        "V04_STOCK_STAGE_SCOPE")
    sh=tv["shell"]
    must({name for _,name in socket.if_nameindex()}=={"lo"} and
         tuple(sh("getprop",x,timeout=3) for x in ("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))
         ==("30","1","libndk_translation.so","1"),"V04_STOCK_AVD_SCOPE")
    vod,codec,eng,see=(load(base,k) for k in PINS)
    uid,helper=(see["user_uid"](sh,x) for x in (APP,HELPER))
    def verified():
        s=sh("pm","list","instrumentation",HELPER,timeout=3)
        return bool(uid and helper and uid!=helper and s in (
                 f"instrumentation:{INSTRUMENT} (target={HELPER})",
                 f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})")
                 and see["installed"](sh,APP)==apk_sha and see["installed"](sh,HELPER)==helper_sha)
    must(verified(),"V04_STOCK_HELPER_IDENTITY")
    session=see["load"](base/"v06-profile/session-release.py",see["SESSION"])
    with CAT["catalog"](base,media,seed_mkv,adb=tv["adb"]) as (host,journal):
        io=Driver(tv,vod,codec,eng,controls,session,see,proof,host,journal,uid,deadline,verified)
        result=ORDER["trial"](io,journal,CAT["PATHS"],report,deadline=deadline,tail=tail,
                              note=lambda code:print(code,flush=True))
    # Outer same-job wrapper attests APK/AVD cleanup before promoting the
    # final sole JSON. The proof itself owns the reverse, player and service.
    must(result==ORDER["STEPS"][-1] and time.monotonic()<deadline-39.,"V04_STOCK_FINISH_SCOPE")
    report(result)
    return True
