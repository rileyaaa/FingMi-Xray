"""Independent API28 Google APIs x86 environment-only preflight.
No APK inputs, signing, product invocation, protected diagnostics or network
inside the guest. This deliberately cannot attest native ARM64.
"""
import argparse
import os
import re
import shutil
import socket
import stat
import subprocess as sp
import time
from hashlib import sha256
from pathlib import Path
from contextlib import contextmanager


IMAGE="system-images;android-28;google_apis;x86"
AVD="atlas-api28-v7-supplement"
SERIAL="emulator-5554"
GIB=1024**3
PROPS={"sdk":"ro.build.version.sdk", "boot":"sys.boot_completed",
       "abi":"ro.product.cpu.abi", "abis":"ro.product.cpu.abilist",
       "bridge":"ro.dalvik.vm.native.bridge"}
class Refused(ValueError):pass
def need(ok,code):
    if not ok:raise Refused(code)

def device_gate(props):
    need(props.get("sdk")=="28" and props.get("boot")=="1","API28_BOOT_NOT_VERIFIED")
    abis=props.get("abis","").split(",")
    need(props.get("machine") in ("i686","x86","x86_64") and props.get("abi")=="x86"
         and abis[:1]==["x86"] and "armeabi-v7a" in abis
         and len(set(abis))==len(abis) and set(abis)<={"x86","armeabi-v7a","armeabi"}
         and re.fullmatch(r"lib[A-Za-z0-9_.-]{1,80}\.so",props.get("bridge","")) is not None,
         "TRANSLATED_ARMV7_NOT_VERIFIED")
    return "ANDROID28_X86_TRANSLATED_ARMV7_ONLY"

def image_gate(props):
    values={}
    for line in props.splitlines():
        m=re.fullmatch(r"\s*([^=]+?)\s*=\s*(.*?)\s*",line)
        if not m:continue
        need(m[1] not in values,"SDK_IMAGE_METADATA_DUPLICATE")
        values[m[1]]=m[2]
    need(values.get("Pkg.Revision")=="12" and
         values.get("AndroidVersion.ApiLevel")=="28" and
         values.get("SystemImage.Abi")=="x86" and
         values.get("SystemImage.TagId")=="google_apis","SDK_IMAGE_IDENTITY")
    return "API28_GOOGLE_APIS_X86_R12"

def owned_dir(p):
    need(p.resolve(strict=True)==p and p.is_dir() and
         p.stat().st_uid==os.getuid() and stat.S_IMODE(p.stat().st_mode)==0o700,
         "OWNED_AVD_TEMP_REQUIRED")

def make_env(root,sdk):
    owned_dir(root)
    # A fresh HOME, ADB server, and AVD/userdata path. Do not retain host keys.
    env={"PATH":"/usr/bin:/bin","HOME":str(root/"home"),
         "ANDROID_HOME":str(sdk),"ANDROID_SDK_ROOT":str(sdk),
         "ANDROID_USER_HOME":str(root/"home/.android"),
         "ANDROID_EMULATOR_HOME":str(root/"home/.android"),
         "ANDROID_AVD_HOME":str(root/"avd"),"XDG_RUNTIME_DIR":str(root/"runtime"),
         "TMPDIR":str(root/"tmp"),"ADB_SERVER_SOCKET":"tcp:localhost:5037"}
    for name in ("home","home/.android","avd","runtime","tmp"):
        folder=root/name;folder.mkdir(mode=0o700,parents=True,exist_ok=True);owned_dir(folder)
    for name in ("JAVA_HOME","JAVA_HOME_21_X64"):
        if name in os.environ:
            p=Path(os.environ[name])
            if p.is_absolute() and (p/"bin/java").is_file():
                env["JAVA_HOME"]=str(p);break
    return env

def license_state(sdk):
    folder=sdk/"licenses"
    need(folder.is_dir() and folder.resolve(strict=True)==folder,"SDK_LICENSE_NOT_PREEXISTING")
    values={}
    for file in folder.iterdir():
        need(file.is_file() and not file.is_symlink() and file.stat().st_size<=65536,
             "SDK_LICENSE_NOT_PREEXISTING")
        values[file.name]=sha256(file.read_bytes()).hexdigest()
    need("android-sdk-license" in values and (folder/"android-sdk-license").read_bytes().strip(),
         "SDK_LICENSE_NOT_PREEXISTING")
    return values

def invoke(env,*args,limit=30,stdin=None,check=True,run=sp.run):
    try:
        result=run(list(map(str,args)),input=stdin,stdin=sp.DEVNULL if stdin is None else None,
                   stdout=sp.PIPE,stderr=sp.STDOUT,encoding="utf-8",errors="replace",
                   timeout=limit,env=env)
    except (OSError,sp.TimeoutExpired):raise Refused("SDK_OR_ADB_COMMAND_TIMEOUT") from None
    if check:need(result.returncode==0,"SDK_OR_ADB_COMMAND_FAILED")
    return result

def prepare(root,sdk,*,run=sp.run):
    env=make_env(root,sdk)
    need(shutil.disk_usage(root).free>=10*GIB,"AVD_DISK_LOW")
    tools=sdk/"cmdline-tools/latest/bin"
    emu=sdk/"emulator/emulator"
    image=sdk/"system-images/android-28/google_apis/x86"
    need(all(p.is_file() for p in (tools/"sdkmanager",tools/"avdmanager",sdk/"platform-tools/adb")),
         "SDK_TOOLS_MISSING")
    prior=license_state(sdk)
    for name,path in (("emulator",emu),(IMAGE,image/"system.img")):
        if path.is_file():continue
        res=invoke(env,tools/"sdkmanager","--sdk_root="+str(sdk),"--install",name,
                   limit=480,check=False,run=run)
        need(license_state(sdk)==prior and not re.search(
            r"(?i)accept\?|\[y/N\]|licen[sc]e.*(?:not accepted|not been accepted)",res.stdout),
            "SDK_NEW_LICENSE_REFUSED")
        need(res.returncode==0,"SDK_PACKAGE_INSTALL_FAILED")
        need(path.is_file(),"SDK_PACKAGE_MISSING_AFTER_INSTALL")
    need(image.resolve(strict=True)==image and (image/"system.img").is_file(),"SDK_IMAGE_MISSING")
    image_gate((image/"source.properties").read_text(encoding="utf-8"))
    need(not (root/"avd"/(AVD+".avd")).exists(),"EXISTING_AVD_REFUSED")
    invoke(env,tools/"avdmanager","create","avd","--name",AVD,"--package",IMAGE,
           "--path",root/"avd"/(AVD+".avd"),stdin="no\n",limit=90,run=run)
    config=root/"avd"/(AVD+".avd")/"config.ini"
    need(config.is_file() and config.resolve(strict=True)==config,"AVD_CONFIG_MISSING")
    # Standard TV remote keys, do not alter the official OS image or guest properties.
    body=re.sub(r"(?m)^hw\.keyboard\s*=.*$","",config.read_text(encoding="utf-8"))
    config.write_text(body+"\nhw.keyboard=yes\n",encoding="utf-8")
    need(shutil.disk_usage(root).free>=5*GIB and license_state(sdk)==prior,"AVD_DISK_OR_LICENSE")
    return env

def boot_gate(adb,poll,deadline,*,clock=time.monotonic,sleep=time.sleep):
    def call(*args):
        remain=deadline-clock()
        need(remain>=1,"API28_BOOT_TIMEOUT")
        try:return adb(*args,timeout=min(8,remain)).replace("\r\n","\n").strip()
        except (OSError,sp.TimeoutExpired,Refused):return ""
    while clock()<deadline:
        need(poll() is None,"API28_EMULATOR_EXIT")
        if call("get-state")=="device" and call("shell","getprop","sys.boot_completed")=="1":
            props={k:call("shell","getprop",value) for k,value in PROPS.items()}
            props["machine"]=call("shell","uname","-m")
            need(clock()<=deadline,"API28_BOOT_TIMEOUT")
            result=device_gate(props)
            need(result=="ANDROID28_X86_TRANSLATED_ARMV7_ONLY","API28_WRONG_ABI")
            return result
        sleep(.5)
    raise Refused("API28_BOOT_TIMEOUT")

def isolated_preflight():
    # Exact ordinary isolation and KVM check, never a fallback.
    need([name for _,name in socket.if_nameindex()]==["lo"],"LOOPBACK_ONLY_REQUIRED")
    import fcntl
    need(Path("/dev/kvm").is_char_device(),"KVM_DEVICE_MISSING")
    try:
        with open("/dev/kvm","r+b",buffering=0) as kvm:
            need(fcntl.ioctl(kvm,0xAE00,0)==12,"KVM_API")
        with socket.socket() as sock:sock.bind(("127.0.0.1",5037))
    except OSError:raise Refused("KVM_OR_ADB_PORT_UNAVAILABLE") from None

@contextmanager
def boot(root,sdk,*,deadline):
    env=make_env(root,sdk);isolated_preflight()
    image=sdk/"system-images/android-28/google_apis/x86"
    image_gate((image/"source.properties").read_text(encoding="utf-8"))
    adbexe=sdk/"platform-tools/adb"
    def adb(*args,timeout):
        result=invoke(env,adbexe,"-s",SERIAL,*args,limit=timeout)
        return result.stdout
    proc=None;server=False
    try:
        invoke(env,adbexe,"start-server");server=True
        res=invoke(env,adbexe,"devices").stdout.replace("\r\n","\n").strip()
        need(res=="List of devices attached","FOREIGN_ADB_DEVICE")
        proc=sp.Popen([str(sdk/"emulator/emulator"),"-avd",AVD,"-port","5554",
                       "-accel","on","-no-window","-no-audio","-no-boot-anim",
                       "-no-snapshot","-wipe-data","-gpu","swiftshader_indirect"],
                      env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        result=boot_gate(adb,proc.poll,deadline)
        entries=invoke(env,adbexe,"devices").stdout.replace("\r\n","\n").strip().splitlines()
        need(entries==["List of devices attached",SERIAL+"\tdevice"],"FOREIGN_ADB_DEVICE")
        yield adb,result
    finally:
        if proc is not None and proc.poll() is None:
            try:adb("emu","kill",timeout=8)
            except Refused:pass
            try:proc.wait(timeout=12)
            except sp.TimeoutExpired:
                proc.terminate()
                try:proc.wait(timeout=5)
                except sp.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        if server:
            invoke(env,adbexe,"kill-server",limit=8)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["prepare","probe","preflight"])
    p.add_argument("root",type=Path);p.add_argument("sdk",type=Path)
    a=p.parse_args()
    try:
        # This is a deliberately standalone preflight. No signing/installation
        # entry point. The existing hosted systemd private-network unit is required.
        if a.action=="preflight":
            isolated_preflight();print("API28_LOOPBACK_KVM_API12")
        elif a.action=="prepare":
            prepare(a.root,a.sdk);print("API28_GOOGLE_APIS_X86_R12_PREPARED")
        else:
            with boot(a.root,a.sdk,deadline=time.monotonic()+300) as (_,result):
                pass
            print(result)
            print("API28_ENVIRONMENT_CLEANED_NO_APK")
    except (Refused,OSError,sp.SubprocessError) as e:
        print(str(e) if isinstance(e,Refused) else "API28_ENVIRONMENT_FAILURE")
        raise SystemExit(2) from None
if __name__=="__main__":main()
