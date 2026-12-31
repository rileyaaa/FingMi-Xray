"""One-time read-only Android9 SDK manager license prompt comparison.

The SDK mount and license folders must actually be kernel read-only; the
requested image and DBT acceptance must be absent. stdin is always DEVNULL.
No permission to install or accept anything. Never print raw SDK output.
"""
import argparse
import hashlib
import os
import re
import selectors
import signal
import stat
import subprocess as sp
import time
from pathlib import Path

PKG="system-images;android-28;google_apis;x86"
LICENSE_ID="android-sdk-arm-dbt-license"
OFFICIAL_STRIP="1889ae9e14dec242a8c5276dbed22a655a744497113ee23c13fdf88d2d0dbfa2"
OFFICIAL_SPACE="16ecd1d18e58484929779aa5ae6f7b831df7efead0acbf66098a9445ffd6e2f3"
MARKER=b'mode=android9-license-view\nrun=20261224t144429z-01\n'
class Refused(ValueError):pass
def need(ok,reason):
    if not ok:raise Refused(reason)

def snapshot(sdk):
    path=sdk/"licenses"
    need(path.is_dir() and path.resolve(strict=True)==path,"SDK_LICENSE_INVENTORY")
    before={}
    for f in path.iterdir():
        need(f.is_file() and not f.is_symlink() and f.stat().st_size<=65536,"SDK_LICENSE_INVENTORY")
        before[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
    need(LICENSE_ID not in before,"SDK_DBT_ALREADY_PRESENT_STOP")
    image=sdk/"system-images/android-28/google_apis/x86"
    need(not os.path.lexists(image),"SDK_API28_IMAGE_ALREADY_PRESENT_STOP")
    return before

def prompt_facts(raw):
    need(isinstance(raw,bytes) and len(raw)<=256*1024,"PROMPT_OUTPUT_BOUND")
    try:s=raw.decode("utf-8").replace("\r\n","\n").replace("\r","\n")
    except UnicodeDecodeError:raise Refused("PROMPT_UTF8") from None
    heads=list(re.finditer(r"(?m)^License ([a-zA-Z0-9_.-]+):[ \t]*$",s))
    prompts=list(re.finditer(r"(?m)^Accept\? \(y/N\):[ \t]*",s))
    need(len(heads)==len(prompts)==1 and heads[0][1]==LICENSE_ID and
         heads[0].end()<prompts[0].start(),"PROMPT_EXACT_SCOPE_UNWITNESSED")
    text=s[heads[0].end():prompts[0].start()].strip("\n")
    sep=list(re.finditer(r"(?m)^-{10,}[ \t]*$",text))
    need(len(sep)==2 and not text[:sep[0].start()].strip() and
         not text[sep[-1].end():].strip(),"PROMPT_FRAMING_UNWITNESSED")
    terms=text[sep[0].end():sep[1].start()].strip()
    need(terms and len(terms)<65536,"PROMPT_TERMS_BOUND")
    stripped=hashlib.sha256(terms.encode("utf-8")).hexdigest()
    canonical=hashlib.sha256(" ".join(terms.split()).encode("utf-8")).hexdigest()
    status=("EXACT_STRIPPED_MATCH" if stripped==OFFICIAL_STRIP else
            "WHITESPACE_ONLY_MATCH" if canonical==OFFICIAL_SPACE else
            "NO_WHITESPACE_EQUIVALENCE")
    return stripped,canonical,len(terms),status

def read_prompt(env,sdk,*,popen=sp.Popen,limit=100):
    # sdkmanager's normal single-package prompt. No --licenses, no input.
    # Caller has proved image/license absent and all SDK paths kernel RO.
    argv=[str(sdk/"cmdline-tools/latest/bin/sdkmanager"),"--sdk_root="+str(sdk),"--install",PKG]
    deadline=time.monotonic()+limit
    proc=popen(argv,env=env,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT,start_new_session=True)
    raw=bytearray()
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout,selectors.EVENT_READ)
            while True:
                remain=deadline-time.monotonic();need(remain>0,"PROMPT_COMMAND_TIMEOUT")
                if not sel.select(timeout=min(2,remain)):continue
                data=os.read(proc.stdout.fileno(),4096)
                if not data:break
                raw.extend(data);need(len(raw)<=256*1024,"PROMPT_OUTPUT_BOUND")
                if re.search(rb"(?im)(?:\bHTTP(?:/\d+(?:\.\d+)?)?[ \t]+|\bresponse (?:status|code)(?:[ \t]*[:=])?[ \t]+)429\b",raw):
                    raise Refused("SDK_HTTP_429_STOP")
                if re.search(rb"(?im)(?:Downloading .*x86-28_r12\.zip|Installing .*system-images;android-28;google_apis;x86)",raw):
                    raise Refused("SDK_IMAGE_TRANSFER_STOP")
        remain=deadline-time.monotonic();need(remain>0,"PROMPT_COMMAND_TIMEOUT")
        code=proc.wait(timeout=remain)
        need(time.monotonic()<=deadline,"PROMPT_COMMAND_TIMEOUT")
        return bytes(raw),code
    except (OSError,sp.SubprocessError):raise Refused("PROMPT_COMMAND_UNWITNESSED") from None
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid,signal.SIGTERM)
            try:proc.wait(timeout=5)
            except sp.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
        proc.stdout.close()

def readonly(path):
    need(path.resolve(strict=True)==path,"SDK_PATH_SYMLINK")
    mount=sp.run(["/usr/bin/findmnt","-T",str(path),"-n","-o","OPTIONS"],capture_output=True,
                 text=True,timeout=10,check=True).stdout.strip()
    need("ro" in mount.split(",") and bool(os.statvfs(path).f_flag & os.ST_RDONLY),"SDK_NOT_KERNEL_READONLY")

def main():
    par=argparse.ArgumentParser(description=__doc__);par.add_argument("root",type=Path);par.add_argument("sdk",type=Path)
    a=par.parse_args();root,sdk=a.root,a.sdk
    try:
        marker=Path(__file__).resolve().parents[3]/".ac/fingmi593-tv-test"
        need(os.environ.get("GITHUB_ACTIONS")=="true" and
             os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
             os.environ.get("GITHUB_REPOSITORY")=="rileyaaa/FingMi-Xray" and
             os.environ.get("GITHUB_REF")=="refs/heads/FingMi-Xray_5.9.3-clean" and
             os.environ.get("GITHUB_JOB")=="android-test" and
             marker.is_file() and marker.resolve(strict=True)==marker and
             marker.stat().st_size==len(MARKER) and marker.read_bytes()==MARKER,"PROMPT_SCOPE_REFUSED")
        need(root.resolve(strict=True)==root and root.stat().st_uid==os.getuid() and
             stat.S_IMODE(root.stat().st_mode)==0o700 and sdk.resolve(strict=True)==sdk and
             root.is_dir() and sdk.is_dir(),"PROMPT_TEMP_SCOPE")
        readonly(sdk);readonly(sdk/"licenses")
        parent=sdk/"system-images"
        if parent.exists():readonly(parent)
        manager=sdk/"cmdline-tools/latest/bin/sdkmanager"
        need(manager.is_file() and manager.resolve(strict=True).is_relative_to(sdk),"SDK_MANAGER_MISSING")
        first=snapshot(sdk)
        home=root/"home";home.mkdir(mode=0o700)
        env={"PATH":"/usr/bin:/bin","HOME":str(home),"ANDROID_HOME":str(sdk),"ANDROID_SDK_ROOT":str(sdk),
             "ANDROID_USER_HOME":str(home/".android"),"TMPDIR":str(root)}
        java=os.environ.get("JAVA_HOME")
        if java and Path(java).is_absolute() and (Path(java)/"bin/java").is_file():env["JAVA_HOME"]=java
        try:raw,code=read_prompt(env,sdk)
        finally:need(snapshot(sdk)==first,"SDK_CHANGED_REFUSED")
        stripped,canonical,length,status=prompt_facts(raw)
        print("SDK_READONLY_NO_INPUT_NO_IMAGE_UNCHANGED")
        print("DBT_ACTUAL_PROMPT_STRIPPED_SHA256",stripped)
        print("DBT_ACTUAL_PROMPT_SPACE_SHA256",canonical)
        print("DBT_ACTUAL_PROMPT_LENGTH",length)
        print("DBT_ACTUAL_PROMPT_COMPARISON",status)
        print("DBT_EOF_SDK_EXIT",code)
    except (Refused,OSError,sp.SubprocessError) as exc:
        print(str(exc) if isinstance(exc,Refused) else "PROMPT_VIEW_FAILED")
        raise SystemExit(2) from None
if __name__=="__main__":main()
