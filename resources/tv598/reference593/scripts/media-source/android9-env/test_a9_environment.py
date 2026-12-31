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

# Synthetic terms and fake process only. Production pins are restored after
# the test; no SDK license file or CLI is touched here.
from hashlib import sha256
import json
sample="Terms and Conditions\n\nSYNTHETIC TEST TERMS, NOT A REAL AGREEMENT\n\nJanuary 16, 2019"
actual_pin=E.DBT_STRIPPED_PIN
E.DBT_STRIPPED_PIN=sha256(sample.encode()).hexdigest()
def transcript(text=sample,ident=E.DBT_ID):
    return "License "+ident+":\n---------------------------------------\n"+text+"\n---------------------------------------\nAccept? (y/N): "
try:
    assert E.verified_dbt_prompt(transcript())
    assert not E.verified_dbt_prompt(transcript()[:-6])
    reject(lambda:E.verified_dbt_prompt(transcript(sample+" altered")),"DBT_TERMS_CHANGED")
    reject(lambda:E.verified_dbt_prompt(transcript(ident="unknown-license")),"DBT_WRONG_OR_MULTIPLE_LICENSE")
    reject(lambda:E.verified_dbt_prompt(transcript()+"\n"+transcript()),"DBT_WRONG_OR_MULTIPLE_LICENSE")
    reject(lambda:E.verified_dbt_prompt("Review licenses that have not been accepted (y/N)?\n"+transcript()),"DBT_OTHER_PROMPT")
    assert not E.verified_dbt_prompt(transcript()+"injected")
    print("pinned license prompt, changed/other/multiple/truncated 7/7")
    with TemporaryDirectory(dir=Path(__file__).resolve().parent) as td:
        r=Path(td); fake=r/"fake_sdk.py"; ack=r/"sdk-input"
        fake.write_text("""import os,sys,time
from pathlib import Path
import json
out=Path(sys.argv[1])
scenario=sys.argv[2]
transcript=json.loads(sys.argv[3])
sys.stdout.write(transcript[:37]);sys.stdout.flush();time.sleep(.025)
sys.stdout.write(transcript[37:]);sys.stdout.flush()
if scenario=="rate":sys.exit(1)
data=sys.stdin.read();out.write_text(data)
if scenario=="second":
    print("\\nLicense other:\\n---------------------------------------\\nOTHER\\n---------------------------------------\\nAccept? (y/N): ",flush=True)
    assert sys.stdin.read()==""
""")
        for scenario,text,want,expected_y in (
            ("valid",transcript(),None,True),
            ("second",transcript(),"DBT_OTHER_PROMPT",True),
            ("altered",transcript(sample+" altered"),"DBT_TERMS_CHANGED",False),
            ("wrong",transcript(ident="android-sdk-license"),"DBT_WRONG_OR_MULTIPLE_LICENSE",False),
            ("rate","HTTP 429\n","SDK_HTTP_429_STOP",False),
            ("prelude","Review licenses that have not been accepted [y/N]", "DBT_OTHER_PROMPT",False),
        ):
            ack.unlink(missing_ok=True)
            def launch(argv,**kw):
                assert argv==["/not-an-sdk/sdkmanager","--sdk_root=/not-an-sdk","--install",E.IMAGE]
                assert kw["stdin"]==sp.PIPE and kw["stderr"]==sp.STDOUT and kw["start_new_session"]
                return sp.Popen([sys.executable,str(fake),str(ack),scenario,json.dumps(text)],**kw)
            fn=lambda:E.install_dbt_image(dict(PATH="/usr/bin:/bin"),"/not-an-sdk/sdkmanager","/not-an-sdk",popen=launch,limit=4)
            if want:reject(fn,want)
            else:assert fn() is True
            if expected_y:assert ack.read_text()=="y\n"
            else:assert not ack.exists() or ack.read_text()==""
    print("real pipe subprocess with fake SDK: exactly one y/EOF, no answer to wrong terms or 429, 6/6")
    h=next(iter(E.DBT_HASHES));before={"android-sdk-license":"unchanged"}
    after=dict(before,**{E.DBT_ID:"recorded_by_fake_sdk"})
    E.license_delta(before,after,(),(h,),True)
    E.license_delta(after,after,(h,),(h,),False)
    reject(lambda:E.license_delta(before,dict(after,other="surprise"),(),(h,),True),"SDK_NEW_LICENSE_REFUSED")
    reject(lambda:E.license_delta(before,after,(),("a"*40,),True),"DBT_SDK_RECEIPT_REFUSED")
    reject(lambda:E.license_delta(before,after,(),(h,),False),"SDK_NEW_LICENSE_REFUSED")
    reject(lambda:E.license_delta(before,before,(),(),False),"DBT_SDK_RECEIPT_REFUSED")
    print("SDK-written approval only, exact one hash/other licenses unchanged 6/6")
    with TemporaryDirectory(dir=Path(__file__).resolve().parent) as td:
        p=Path(td)/"package.xml"
        content="<repository><license id='"+E.DBT_ID+"'>"+sample+"</license><localPackage path='"+E.IMAGE+"'><uses-license ref='"+E.DBT_ID+"'/></localPackage></repository>"
        p.write_text(content);E.package_xml_gate(p)
        p.write_text(content.replace(sample,sample+" extra"));reject(lambda:E.package_xml_gate(p),"SDK_IMAGE_WRONG_LICENSE")
        p.write_text(content.replace(E.IMAGE,"system-images;android-30;google_apis;x86_64"));reject(lambda:E.package_xml_gate(p),"SDK_IMAGE_PACKAGE_XML")
        p.write_text(content.replace("uses-license ref='"+E.DBT_ID,"uses-license ref='android-sdk-license"));reject(lambda:E.package_xml_gate(p),"SDK_IMAGE_WRONG_LICENSE")
    print("exact local package metadata 4/4 (synthetic XML)")
finally:
    E.DBT_STRIPPED_PIN=actual_pin

# Exact package selector and license marker authorise only this isolated
# checkout. No actual ENV or SDK files outside this temp directory.
from unittest.mock import patch
import os
with TemporaryDirectory(dir=Path(__file__).resolve().parent) as td:
    root=Path(td);code=root/"scripts/media-source/android9-env/module.py";code.parent.mkdir(parents=True)
    code.write_text("fake");(root/".ac").mkdir();mark=root/".ac/fingmi593-tv-test"
    mark.write_bytes(E.DBT_ONCE_MARKER)
    env={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_REPOSITORY":"rileyaaa/FingMi-Xray",
         "GITHUB_REF":"refs/heads/FingMi-Xray_5.9.3-clean","GITHUB_JOB":"android-test","GITHUB_RUN_ATTEMPT":"1"}
    with patch.object(E,"__file__",str(code)):
        with patch.dict(os.environ,env,clear=True):assert E.dbt_authorized()
        for key in env:
            with patch.dict(os.environ,dict(env,**{key:"wrong"}),clear=True):
                assert not E.dbt_authorized()
        mark.write_bytes(E.DBT_ONCE_MARKER.replace(b"-01\n",b"-02\n"))
        with patch.dict(os.environ,env,clear=True):assert not E.dbt_authorized()
        mark.unlink();outside=root/"other-marker";outside.write_bytes(E.DBT_ONCE_MARKER);mark.symlink_to(outside)
        with patch.dict(os.environ,env,clear=True):assert not E.dbt_authorized()
print("one-time checkout marker/attempt/repository/ref/job, no symlink 9/9")
old_pin=E.DBT_PIN
E.DBT_PIN=sha256(sample.encode()).hexdigest()
try:
    xml=("<repository><license id='"+E.DBT_ID+"'>"+sample+
         "</license><remotePackage path='"+E.IMAGE+"'><revision><major>12</major></revision>"+
         "<uses-license ref='"+E.DBT_ID+"'/><archives><archive><complete><url>"+E.IMAGE_ARCHIVE[0]+
         "</url><size>"+E.IMAGE_ARCHIVE[1]+"</size><checksum>"+E.IMAGE_ARCHIVE[2]+
         "</checksum></complete></archive></archives></remotePackage></repository>")
    E.remote_metadata_gate(xml.encode())
    for before,after,want in ((sample,sample+" changed","DBT_METADATA_TERMS_CHANGED"),
         ("<major>12","<major>13","DBT_METADATA_REVISION_OR_LICENSE"),
         ("uses-license ref='"+E.DBT_ID,"uses-license ref='android-sdk-license","DBT_METADATA_REVISION_OR_LICENSE"),
         (E.IMAGE_ARCHIVE[0],"else.zip","DBT_METADATA_ARCHIVE"),
         (E.IMAGE_ARCHIVE[2],"a"*40,"DBT_METADATA_ARCHIVE")):
        reject(lambda:E.remote_metadata_gate(xml.replace(before,after).encode()),want)
    print("exact official metadata revision/archive/pin gate 6/6 (synthetic XML)")
finally:E.DBT_PIN=old_pin
