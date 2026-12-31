"""Independent API28 Google APIs x86 environment-only preflight.
No APK inputs, signing, product invocation, protected diagnostics or network
inside the guest. This deliberately cannot attest native ARM64.
"""
import argparse
import os
import re
import selectors
import signal
import shutil
import socket
import stat
import subprocess as sp
import time
import xml.etree.ElementTree as ET
from urllib.request import urlopen
from urllib.error import HTTPError,URLError
from hashlib import sha256
from pathlib import Path
from contextlib import contextmanager


IMAGE="system-images;android-28;google_apis;x86"
DBT_ID="android-sdk-arm-dbt-license"
# Owner approved exactly Google's 2019-01-16 API28 x86 DBT terms, not
# other license agreements and not future runs. Only the checkout's exact
# one-time environment-only marker permits sdkmanager's ordinary prompt.
DBT_PIN="0682da42e0ca119ce29503c265587f8ae17277094f9262b54c1d2bb99557c6f5"
DBT_STRIPPED_PIN="1889ae9e14dec242a8c5276dbed22a655a744497113ee23c13fdf88d2d0dbfa2"
DBT_HASHES=frozenset(("fd1c727d205c6167a4cfeda6feb95c2c2523f686",
                      "434392e8fb23341e9e0130b2702e19f236493a42"))
SDK_XML="https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-1.xml"
IMAGE_ARCHIVE=("x86-28_r12.zip","994434707","e0541ac9b783ab91a00054e133bda340a2b9c757")
DBT_ONCE_MARKER=b'mode=android9-environment\nrun=20261224t142428z-01\n'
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

def package_xml_gate(path):
    need(path.is_file() and path.resolve(strict=True)==path and path.stat().st_size<=65536,
         "SDK_IMAGE_PACKAGE_XML")
    try:doc=ET.fromstring(path.read_bytes())
    except ET.ParseError:raise Refused("SDK_IMAGE_PACKAGE_XML") from None
    nodes=[n for n in doc.iter() if n.tag.rsplit("}",1)[-1]=="localPackage"]
    need(len(nodes)==1 and nodes[0].attrib.get("path")==IMAGE,"SDK_IMAGE_PACKAGE_XML")
    uses=[n for n in nodes[0].iter() if n.tag.rsplit("}",1)[-1]=="uses-license"]
    need(len(uses)==1 and uses[0].attrib.get("ref")==DBT_ID,"SDK_IMAGE_WRONG_LICENSE")
    licenses=[n for n in doc.iter() if n.tag.rsplit("}",1)[-1]=="license" and n.attrib.get("id")==DBT_ID]
    need(len(licenses)==1 and sha256((licenses[0].text or "").strip().encode("utf-8")).hexdigest()==DBT_STRIPPED_PIN,
         "SDK_IMAGE_WRONG_LICENSE")

def remote_metadata_gate(raw):
    # Verify the exact Google-published image before opening any SDK prompt.
    need(isinstance(raw,bytes) and 0<len(raw)<=4*1024*1024,"DBT_METADATA_SIZE")
    try:doc=ET.fromstring(raw)
    except ET.ParseError:raise Refused("DBT_METADATA_XML") from None
    nodes=[n for n in doc.findall(".//remotePackage") if n.attrib.get("path")==IMAGE]
    need(len(nodes)==1,"DBT_METADATA_IMAGE")
    node=nodes[0]
    need(node.findtext("revision/major")=="12" and
         node.find("uses-license") is not None and node.find("uses-license").attrib.get("ref")==DBT_ID,
         "DBT_METADATA_REVISION_OR_LICENSE")
    values=[(n.findtext("url"),n.findtext("size"),n.findtext("checksum"))
            for n in node.findall(".//complete")]
    need(values==[IMAGE_ARCHIVE],"DBT_METADATA_ARCHIVE")
    licenses=[n for n in doc.findall(".//license") if n.attrib.get("id")==DBT_ID]
    need(len(licenses)==1 and sha256((licenses[0].text or "").encode("utf-8")).hexdigest()==DBT_PIN,
         "DBT_METADATA_TERMS_CHANGED")

def verify_remote_metadata():
    try:
        with urlopen(SDK_XML,timeout=25) as rsp:raw=rsp.read(4*1024*1024+1)
    except HTTPError as exc:
        raise Refused("SDK_HTTP_429_STOP" if exc.code==429 else "DBT_METADATA_HTTP") from None
    except (URLError,TimeoutError,OSError):
        raise Refused("DBT_METADATA_UNAVAILABLE") from None
    remote_metadata_gate(raw)
    print("DBT_OFFICIAL_R12_METADATA_VERIFIED")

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

def dbt_authorized():
    marker=Path(__file__).resolve().parents[3]/".ac/fingmi593-tv-test"
    return (os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and
            os.environ.get("GITHUB_REPOSITORY")=="rileyaaa/FingMi-Xray" and
            os.environ.get("GITHUB_REF")=="refs/heads/FingMi-Xray_5.9.3-clean" and
            os.environ.get("GITHUB_JOB")=="android-test" and
            os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
            marker.is_file() and marker.resolve(strict=True)==marker and
            marker.stat().st_size==len(DBT_ONCE_MARKER) and
            marker.read_bytes()==DBT_ONCE_MARKER)

PROMPT=re.compile(r"(?m)^Accept\? \(y/N\):[ \t]*$")
ANY_PROMPT=re.compile(r"(?im)Accept\?|\[y/N\]|Review licenses that have not been accepted|\(y/N\):")

def verified_dbt_prompt(text):
    # Exact published text (only outer whitespace/CRLF of CLI framing
    # permitted). Never approve an unfamiliar identifier/terms.
    clean=text.replace("\r\n","\n").replace("\r","\n")
    heads=list(re.finditer(r"(?m)^License ([a-zA-Z0-9_.-]+):[ \t]*$",clean))
    prompts=list(PROMPT.finditer(clean))
    if not prompts:return False
    need(len(heads)==len(prompts)==1 and heads[0][1]==DBT_ID
         and heads[0].end()<prompts[0].start(),"DBT_WRONG_OR_MULTIPLE_LICENSE")
    need(not clean[prompts[0].end():].strip(),"DBT_PROMPT_NOT_FINAL")
    body=clean[heads[0].end():prompts[0].start()].strip("\n")
    sep=list(re.finditer(r"(?m)^-{10,}[ \t]*$",body))
    need(len(sep)==2 and not body[:sep[0].start()].strip() and
         not body[sep[-1].end():].strip(),"DBT_TERMS_FRAMING")
    actual=body[sep[0].end():sep[1].start()].strip()
    need(sha256(actual.encode("utf-8")).hexdigest()==DBT_STRIPPED_PIN,
         "DBT_TERMS_CHANGED")
    # Additional/earlier prompts in prelude are not allowed either.
    need(not ANY_PROMPT.search(clean[:heads[0].start()]),"DBT_OTHER_PROMPT")
    return True

def dbt_tokens(sdk):
    path=sdk/"licenses"/DBT_ID
    if not path.exists():return ()
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=65536,"DBT_LICENSE_FILE")
    lines=tuple(line.strip() for line in path.read_text(encoding="ascii").splitlines() if line.strip())
    need(all(re.fullmatch(r"[0-9a-f]{40}",t) for t in lines),"DBT_LICENSE_FILE")
    return lines

def license_delta(before,after,old_tokens,new_tokens,answered):
    need(bool(DBT_HASHES.intersection(new_tokens)),"DBT_SDK_RECEIPT_REFUSED")
    b=dict(before);a=dict(after);b.pop(DBT_ID,None);a.pop(DBT_ID,None)
    need(a==b,"SDK_NEW_LICENSE_REFUSED")
    if answered:
        need(len(new_tokens)==len(old_tokens)+1 and new_tokens[:-1]==old_tokens
             and new_tokens[-1] in DBT_HASHES and new_tokens[-1] not in old_tokens,
             "DBT_SDK_RECEIPT_REFUSED")
    else:
        need(before==after and old_tokens==new_tokens,"SDK_NEW_LICENSE_REFUSED")

def install_dbt_image(env,sdkman,sdk,*,popen=sp.Popen,limit=480):
    # Only the precise image, no global --licenses, no yes pipeline.
    # Drain bounded CLI output in memory; it is not printed or uploaded.
    argv=[str(sdkman),"--sdk_root="+str(sdk),"--install",IMAGE]
    deadline=time.monotonic()+limit
    proc=popen(argv,env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.STDOUT,
               start_new_session=True)
    answered=False;raw=bytearray()
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout,selectors.EVENT_READ)
            while True:
                remain=deadline-time.monotonic()
                need(remain>0,"DBT_SDK_TIMEOUT")
                if not sel.select(timeout=min(2,remain)):continue
                chunk=os.read(proc.stdout.fileno(),4096)
                if not chunk:break
                raw.extend(chunk);need(len(raw)<=256*1024,"DBT_CLI_OUTPUT_LIMIT")
                # If UTF8 splits across a read, defer until more bytes arrive.
                try:text=raw.decode("utf-8")
                except UnicodeDecodeError:continue
                if re.search(r"(?im)(?:\bHTTP(?:/\d+(?:\.\d+)?)?[ \t]+|\bresponse (?:status|code)(?:[ \t]*[:=])?[ \t]+)429\b",text):
                    raise Refused("SDK_HTTP_429_STOP")
                if answered:
                    need(not ANY_PROMPT.search(text),"DBT_OTHER_PROMPT")
                elif verified_dbt_prompt(text):
                    need(time.monotonic()<deadline,"DBT_SDK_TIMEOUT")
                    proc.stdin.write(b"y\n");proc.stdin.flush();proc.stdin.close()
                    answered=True;raw.clear()
                elif ANY_PROMPT.search(text) and not re.search(r"(?m)^Accept\? \(y/N\):[ \t]*$",text.replace("\r","")):
                    # A partially received expected prompt may be completed
                    # in the next pipe chunk. Other prompts are refused at
                    # the deadline/EOF, without ever answering them.
                    if re.search(r"(?im)Review licenses that have not been accepted|\[y/N\]",text):
                        raise Refused("DBT_OTHER_PROMPT")
        if not answered:
            try:text=raw.decode("utf-8")
            except UnicodeDecodeError:raise Refused("DBT_CLI_UTF8") from None
            need(not ANY_PROMPT.search(text),"DBT_TERMS_NOT_WITNESSED")
        if not proc.stdin.closed:proc.stdin.close()
        need(proc.wait(timeout=max(1,deadline-time.monotonic()))==0,"SDK_PACKAGE_INSTALL_FAILED")
        return answered
    except (OSError,sp.SubprocessError):
        raise Refused("DBT_SDK_INSTALL_UNWITNESSED") from None
    finally:
        if not proc.stdin.closed:proc.stdin.close()
        if proc.poll() is None:
            os.killpg(proc.pid,signal.SIGTERM)
            try:proc.wait(timeout=5)
            except sp.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
        proc.stdout.close()

def prepare(root,sdk,*,run=sp.run,approved_dbt=False,dbt_install=install_dbt_image):
    env=make_env(root,sdk)
    need(shutil.disk_usage(root).free>=10*GIB,"AVD_DISK_LOW")
    tools=sdk/"cmdline-tools/latest/bin"
    emu=sdk/"emulator/emulator"
    image=sdk/"system-images/android-28/google_apis/x86"
    need(all(p.is_file() for p in (tools/"sdkmanager",tools/"avdmanager",sdk/"platform-tools/adb")),
         "SDK_TOOLS_MISSING")
    prior=license_state(sdk)
    dbt_answered=False
    for name,path in (("emulator",emu),(IMAGE,image/"system.img")):
        if path.is_file():continue
        if name==IMAGE and approved_dbt:
            verify_remote_metadata()
            old_tokens=dbt_tokens(sdk)
            answered=dbt_install(env,tools/"sdkmanager",sdk)
            after=license_state(sdk)
            license_delta(prior,after,old_tokens,dbt_tokens(sdk),answered)
            prior=after;dbt_answered=answered
        else:
            res=invoke(env,tools/"sdkmanager","--sdk_root="+str(sdk),"--install",name,
                       limit=480,check=False,run=run)
            need(license_state(sdk)==prior and not re.search(
                r"(?i)accept\?|\[y/N\]|licen[sc]e.*(?:not accepted|not been accepted)",res.stdout),
                "SDK_NEW_LICENSE_REFUSED")
            need(res.returncode==0,"SDK_PACKAGE_INSTALL_FAILED")
        need(path.is_file(),"SDK_PACKAGE_MISSING_AFTER_INSTALL")
    need(image.resolve(strict=True)==image and (image/"system.img").is_file(),"SDK_IMAGE_MISSING")
    image_gate((image/"source.properties").read_text(encoding="utf-8"))
    if approved_dbt:
        package_xml_gate(image/"package.xml")
        need(bool(DBT_HASHES.intersection(dbt_tokens(sdk))),"DBT_SDK_RECEIPT_REFUSED")
        print("DBT_OFFICIAL_SDK_PROMPT_AND_RECEIPT_VERIFIED" if dbt_answered else "DBT_OFFICIAL_SDK_PREEXISTING_RECEIPT_VERIFIED")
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
    package_xml_gate(image/"package.xml")
    need(bool(DBT_HASHES.intersection(dbt_tokens(sdk))),"DBT_SDK_RECEIPT_REFUSED")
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
            prepare(a.root,a.sdk,approved_dbt=dbt_authorized());print("API28_GOOGLE_APIS_X86_R12_PREPARED")
        else:
            with boot(a.root,a.sdk,deadline=time.monotonic()+300) as (_,result):
                pass
            print(result)
            print("API28_ENVIRONMENT_CLEANED_NO_APK")
    except (Refused,OSError,sp.SubprocessError) as e:
        print(str(e) if isinstance(e,Refused) else "API28_ENVIRONMENT_FAILURE")
        raise SystemExit(2) from None
if __name__=="__main__":main()
