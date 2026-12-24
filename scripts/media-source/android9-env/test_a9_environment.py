"""Local synthetic filesystem / fake SDK / fake ADB only. No VM."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import subprocess as sp
import a9_environment as E

META="Pkg.Revision=12\nAndroidVersion.ApiLevel=28\nSystemImage.Abi=x86\nSystemImage.TagId=google_apis\n"

def reject(fn,code):
    try:fn()
    except E.Refused as exc:assert str(exc)==code,(exc,code)
    else:raise AssertionError(code)

assert E.image_gate(META)=="API28_GOOGLE_APIS_X86_R12"
for old,new in (("12","11"),("=28","=30"),("=x86","=arm64-v8a"),("=google_apis","=android-tv")):
    reject(lambda:E.image_gate(META.replace(old,new)), "SDK_IMAGE_IDENTITY")
reject(lambda:E.image_gate(META+"SystemImage.Abi=x86\n"),"SDK_IMAGE_METADATA_DUPLICATE")
print("official API28 package identity 6/6 (metadata fixtures)")

class MockSdk:
    def __init__(self,t,scenario):
        self.root=t/"avd-work";self.root.mkdir(mode=0o700)
        self.sdk=t/"sdk";self.sdk.mkdir()
        self.scenario=scenario;self.calls=[]
        for p in ("cmdline-tools/latest/bin/sdkmanager","cmdline-tools/latest/bin/avdmanager","platform-tools/adb",
                  "licenses/android-sdk-license"):
            f=self.sdk/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_text("owned synthetic")
        self.image=self.sdk/"system-images/android-28/google_apis/x86"
        self.emu=self.sdk/"emulator/emulator"
        if scenario=="existing":self.populate()
    def populate(self):
        self.emu.parent.mkdir(parents=True,exist_ok=True);self.emu.write_text("fake")
        self.image.mkdir(parents=True,exist_ok=True)
        (self.image/"system.img").write_text("fake image")
        (self.image/"source.properties").write_text(META)
    def run(self,argv,**kw):
        self.calls.append((argv,kw))
        assert argv[0].startswith(str(self.sdk)+"/")
        assert kw["env"]["HOME"]==str(self.root/"home")
        assert kw["env"]["ADB_SERVER_SOCKET"]=="tcp:localhost:5037"
        assert kw["timeout"]<=480
        if argv[0].endswith("/sdkmanager"):
            assert kw["stdin"]==sp.DEVNULL and kw["input"] is None
            assert argv[1:3]==["--sdk_root="+str(self.sdk),"--install"]
            if self.scenario=="license":
                (self.sdk/"licenses/foo-license").write_text("fake new")
                return SimpleNamespace(returncode=0,stdout="created")
            if self.scenario=="prompt":
                return SimpleNamespace(returncode=0,stdout="License not accepted. Accept? [y/N]")
            if self.scenario=="fail":
                return SimpleNamespace(returncode=1,stdout="HTTP 429")
            if self.scenario=="missing":return SimpleNamespace(returncode=0,stdout="")
            if self.scenario=="wrong":
                self.populate()
                (self.image/"source.properties").write_text(META.replace("12","10"))
                return SimpleNamespace(returncode=0,stdout="")
            if argv[-1]=="emulator":
                self.emu.parent.mkdir(parents=True);self.emu.write_text("fake")
            else:self.populate()
        else:
            assert argv[1:]==["create","avd","--name",E.AVD,"--package",E.IMAGE,
                              "--path",str(self.root/"avd"/(E.AVD+".avd"))]
            assert kw["input"]=="no\n" and kw["stdin"] is None
            area=self.root/"avd"/(E.AVD+".avd");area.mkdir()
            (area/"config.ini").write_text("hw.keyboard=no\n")
        return SimpleNamespace(returncode=0,stdout="")
for scenario,want in (("existing",None),("fresh",None),("license","SDK_NEW_LICENSE_REFUSED"),
                      ("prompt","SDK_NEW_LICENSE_REFUSED"),("fail","SDK_PACKAGE_INSTALL_FAILED"),
                      ("missing","SDK_PACKAGE_MISSING_AFTER_INSTALL"),("wrong","SDK_IMAGE_IDENTITY")):
    with TemporaryDirectory(dir=Path(__file__).resolve().parent) as td:
        m=MockSdk(Path(td),scenario)
        if want:
            reject(lambda:E.prepare(m.root,m.sdk,run=m.run),want)
            assert not any(a[0].endswith("/avdmanager") for a,k in m.calls)
            if scenario in ("license","prompt","fail","missing"):assert len(m.calls)==1
        else:
            E.prepare(m.root,m.sdk,run=m.run)
            assert len(m.calls)==(1 if scenario=="existing" else 3)
            assert (m.root/"avd"/(E.AVD+".avd")/"config.ini").read_text().count("hw.keyboard=yes")==1
print("exact SDK argv, existing license EOF, 429 stop, fresh AVD 7/7 (fake SDK)")

class ADB:
    def __init__(self,scenario):
        self.now=0;self.scenario=scenario;self.calls=[]
    def clock(self):return self.now
    def sleep(self,s):self.now+=s
    def poll(self):return 1 if self.scenario=="exit" else None
    def run(self,*args,timeout):
        assert 0<timeout<=8
        self.calls.append(args)
        if args==("get-state",):
            if self.scenario=="offline":return "offline"
            return "device"
        values={"ro.build.version.sdk":"28","sys.boot_completed":"1",
                "ro.product.cpu.abi":"x86","ro.product.cpu.abilist":"x86,armeabi-v7a,armeabi",
                "ro.dalvik.vm.native.bridge":"libhoudini.so"}
        if self.scenario=="not_completed":values["sys.boot_completed"]="0"
        if self.scenario=="api30":values["ro.build.version.sdk"]="30"
        if self.scenario=="bridge_absent":values["ro.dalvik.vm.native.bridge"]="0"
        if self.scenario=="v8_only":values["ro.product.cpu.abilist"]="x86,arm64-v8a"
        if self.scenario=="untranslated":values["ro.product.cpu.abilist"]="x86"
        if self.scenario=="late" and args==("shell","uname","-m"):self.now=9
        if args[:2]==("shell","getprop"):return values[args[2]]
        assert args==("shell","uname","-m")
        return "x86_64"
for scenario,want in (("good",None),("exit","API28_EMULATOR_EXIT"),("offline","API28_BOOT_TIMEOUT"),
    ("not_completed","API28_BOOT_TIMEOUT"),("api30","API28_BOOT_NOT_VERIFIED"),
    ("bridge_absent","TRANSLATED_ARMV7_NOT_VERIFIED"),("v8_only","TRANSLATED_ARMV7_NOT_VERIFIED"),
    ("untranslated","TRANSLATED_ARMV7_NOT_VERIFIED"),("late","API28_BOOT_TIMEOUT")):
    m=ADB(scenario);f=lambda:E.boot_gate(m.run,m.poll,8,clock=m.clock,sleep=m.sleep)
    if want:reject(f,want)
    else:assert f()=="ANDROID28_X86_TRANSLATED_ARMV7_ONLY"
    assert not any(x[0] in ("install","reverse") for x in m.calls)
print("actual boot/ABI decision boundary 9/9 (fake ADB); no install/launch")
