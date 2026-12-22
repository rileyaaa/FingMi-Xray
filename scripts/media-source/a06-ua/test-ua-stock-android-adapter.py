"""Full pure adapter and WMS/ADB grammar against synthetic device doubles."""
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Reply
from unittest import TestCase,main

D=Path(__file__).resolve().parent
H=run_path(str(D/"ua-stock-android-adapter.py"))
F=run_path(str(D/"test-ua-settings-sidecar.py"))
PKG=H["PKG"];A=H["API"];PIN="3"*64
LEAF="/data/app/~~Atlas593-a/com.fongmi.android.tv--b/base.apk"
ATTR=dict(zip(("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"),
              ("30","1","libndk_translation.so","1")))
def ok(out=""):return Reply(returncode=0,stdout=out)
def no():return Reply(returncode=1,stdout="")

class Device:
    def __init__(self,t,mode):
        self.fake=F["Fake"](t,"good");self.mode=mode;self.known_pid=self.fake.pid;self.running=True
        self.activity="HomeActivity";self.reads=0;self.xml={};self.used=[];self.cleaned=[];self.phase=[]
        self.cmds=[];self.user_input=0;self.ended=False;self.serial="3344aabb789cdef0"
    @property
    def current(self):
        if self.activity=="SettingPlayerActivity":return self.fake.snapshot().window
        return "b7" if self.activity=="SettingActivity" else "e51"
    @property
    def full(self):return ".ui.activity."+self.activity
    def leaf(self,args):
        assert args[-1].startswith("/data/local/tmp/atlas-ua593-"+self.serial+"-") and args[-1].endswith(".xml")
        return args[-1]
    def sh(self,*args,timeout=4,check=True):
        assert .25<=timeout<=12
        self.cmds.append(args)
        if args[0]=="getprop":return "29" if self.mode=="api29" and args[1]=="ro.build.version.sdk" else ATTR[args[1]]
        if args==("pm","path",PKG):return "package:"+LEAF if self.mode!="wrong-path" else "package:/sdcard/album/base.apk"
        if args==("sha256sum",LEAF):return (PIN if self.mode!="wrong-apk" else "9"*64)+"  "+LEAF
        if args==("pidof",PKG):return (self.fake.pid if self.running else "") if check else (ok(self.fake.pid) if self.running else no())
        if args==("dumpsys","window"):
            if self.mode=="foreign-first" and self.activity=="SettingPlayerActivity":
                return "mCurrentFocus=Window{32a u0 com.other.example/.Settings}"
            return f"  mCurrentFocus=Window{{{self.current} u0 {PKG}/{self.full}}}"
        if args[0]=="test":
            path=self.leaf(args)
            if args[1:3]==("!","-e"):return ok() if path not in self.xml else no()
            if args[1:3]==("!","-L"):return no() if self.mode=="symlink" else ok()
            if args[1]=="-f":return ok() if path in self.xml else no()
        if args[:2]==("uiautomator","dump"):
            path=self.leaf(args)
            assert path not in self.xml and path not in self.used
            self.used.append(path);self.xml[path]=self.fake.snapshot().xml
            if self.mode=="dump-no-ack":return no()
            return ok("UI hierchary dumped to: "+path)
        if args[:2]==("stat","-c"):return ok("100001" if self.mode=="oversize" else str(len(self.xml[self.leaf(args)])))
        if args[0]=="cat":
            self.reads+=1
            return ok(self.xml[self.leaf(args)])
        if args[:2]==("rm","-f"):
            path=self.leaf(args)
            self.cleaned.append(path);self.xml.pop(path,None);return ok()
        if args[:3]==("input","dpad","keyevent"):
            self.user_input+=1;proof=F["A"]["observe"](self.fake.snapshot())
            self.fake.key(proof,args[-1].removeprefix("KEYCODE_"));return ok()
        if args[:2]==("input","text"):
            self.user_input+=1;self.fake.type(F["A"]["observe"](self.fake.snapshot()),args[-1]);return ok()
        if args==("input","keyevent","KEYCODE_MOVE_END"):self.user_input+=1;return ok()
        if args[:2]==("input","keyevent"):
            assert args[2:]==tuple(["KEYCODE_DEL"]*len(A["TYPED"]))
            self.user_input+=1;self.fake.clear(F["A"]["observe"](self.fake.snapshot()));return ok()
        if args==("am","force-stop",PKG):
            assert self.activity=="HomeActivity" and self.running
            self.running=False;self.ended=True;return ok()
        raise AssertionError(args)
    def settings_factory(self,storage,tv,deadline):
        assert self.activity=="HomeActivity" and deadline>0
        d=self
        class Setting:
            @property
            def pid(self):return d.known_pid
            @pid.setter
            def pid(self,p):d.known_pid=p
            def settings(self):
                assert d.activity=="HomeActivity"
                d.activity="SettingActivity"
                return d.current,PKG,d.full
            def click(self,select,*,cls,anchor):
                assert cls=="SettingActivity" and anchor==(d.current,PKG,d.full) and select("player")
                d.activity="SettingPlayerActivity";d.fake.focus="engine";d.fake.ix=0
            def key(self,owner,key):
                assert owner==(d.current,PKG,d.full) and key=="BACK"
                d.activity="SettingActivity" if d.activity=="SettingPlayerActivity" else "HomeActivity"
            def launch(self):
                assert not d.running and d.activity=="HomeActivity"
                if d.fake.mode=="cold-lost":d.fake.f.write_text("","ascii")
                d.fake.pid="5715";d.fake.win="e79a";d.running=True
                return d.fake.pid
        return Setting()
    def execute(self):
        import time
        old=H["Adapter"].wait
        def short(s,op,code,duration):
            for _ in range(3):
                if (r:=op()):return r
            raise ValueError(code)
        H["Adapter"].wait=short
        try:
            return H["attach"](self.sh,{},{"rid":lambda n,k:n==k},{"settings_reader":self.settings_factory},
                             self.phase.append,PIN,deadline=time.monotonic()+650.,confirmed=self.mode!="not-confirmed",
                             shell_id="3344aabb789cdef0",interfaces=lambda:[(1,"lo" if self.mode!="outside-net" else "eth0")])
        finally:H["Adapter"].wait=old

class Tests(TestCase):
    def test_normal_complete_through_owned_snapshot_input_and_cold(self):
        with TemporaryDirectory(prefix="ua-device-") as work:
            d=Device(Path(work),"good")
            self.assertTrue(d.execute())
            self.assertTrue(d.ended and not d.xml and d.used==d.cleaned and d.reads>30)
            self.assertEqual(d.phase,list(A["RESULTS"]))
    def test_refused_no_keys_no_data_dump_left(self):
        for mode,code in (("api29","A06_UA_HOSTED_STOCK_PLATFORM"),("wrong-apk","A06_UA_HOSTED_INSTALLED_APK_SHA"),
                          ("wrong-path","A06_UA_HOSTED_INSTALLED_APK_PATH"),("not-confirmed","A06_UA_HOSTED_STOCK_SCOPE"),
                          ("outside-net","A06_UA_HOSTED_STOCK_SCOPE"),("foreign-first","A06_UA_PLAYER_SETTINGS_NOT_READ"),
                          ("symlink","A06_UA_XML_ALREADY_EXISTS"),("dump-no-ack","A06_UA_OWNED_FOCUS_NOT_READ"),
                          ("oversize","A06_UA_XML_OVERSIZE")):
            with self.subTest(mode),TemporaryDirectory(prefix="ua-device-reject-") as work:
                d=Device(Path(work),mode)
                with self.assertRaisesRegex(ValueError,"^"+code+"$"):d.execute()
                self.assertEqual(d.user_input,0);self.assertEqual(d.reads,0);self.assertFalse(d.xml or d.phase)
if __name__=="__main__":
    result=main(verbosity=2,exit=False).result
    if not result.wasSuccessful():raise SystemExit(1)
    print("A06_UA_SCOPED_STOCK_ADAPTER 10/10, modelled device, no Android")
