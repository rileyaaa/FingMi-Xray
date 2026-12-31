"""Synthetic prompt and fake subprocess only; no real SDK invocation."""
import hashlib,os,subprocess as sp,sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parent))
import a9_license_view as V
def reject(fn,reason):
    try:fn()
    except V.Refused as e:assert str(e)==reason,(str(e),reason)
    else:raise AssertionError(reason)
terms="Synthetic terms only.\n\nFormat test."
V.OFFICIAL_STRIP=hashlib.sha256(terms.encode()).hexdigest()
V.OFFICIAL_SPACE=hashlib.sha256(" ".join(terms.split()).encode()).hexdigest()
def text(body=terms,ident=V.LICENSE_ID):
    return ("License "+ident+":\n-----------------------\n"+body+
            "\n-----------------------\nAccept? (y/N): Warning: not accepted.\n").encode()
assert V.prompt_facts(text())[-1]=="EXACT_STRIPPED_MATCH"
assert V.prompt_facts(text(terms.replace("\n\n","\n "))) [-1]=="WHITESPACE_ONLY_MATCH"
assert V.prompt_facts(text(terms+" Changed."))[-1]=="NO_WHITESPACE_EQUIVALENCE"
reject(lambda:V.prompt_facts(text(ident="other-license")),"PROMPT_EXACT_SCOPE_UNWITNESSED")
reject(lambda:V.prompt_facts(text()+text()),"PROMPT_EXACT_SCOPE_UNWITNESSED")
reject(lambda:V.prompt_facts(text().replace(b"Accept?",b"Review?")),"PROMPT_EXACT_SCOPE_UNWITNESSED")
reject(lambda:V.prompt_facts(text().replace(b"-----------------------",b"missing",1)),"PROMPT_FRAMING_UNWITNESSED")
print("license-view comparison and exact prompt scope 7/7 (synthetic only)")
with TemporaryDirectory(dir=Path(__file__).resolve().parent) as td:
    root=Path(td);fake=root/"fake.py";sdk=root/"sdk";sdk.mkdir()
    fake.write_text("import sys; assert sys.stdin.read()==''; print(sys.argv[1]); sys.exit(2)")
    def launch(argv,**kw):
        assert argv==[str(sdk/"cmdline-tools/latest/bin/sdkmanager"),"--sdk_root="+str(sdk),"--install",V.PKG]
        assert kw["stdin"]==sp.DEVNULL and kw["stderr"]==sp.STDOUT
        return sp.Popen([sys.executable,str(fake),text().decode()],**kw)
    got,code=V.read_prompt(dict(PATH="/usr/bin:/bin"),sdk,popen=launch,limit=4)
    assert code==2 and V.prompt_facts(got)[-1]=="EXACT_STRIPPED_MATCH"
    def rate(argv,**kw):return sp.Popen([sys.executable,str(fake),"HTTP 429"],**kw)
    reject(lambda:V.read_prompt(dict(PATH="/usr/bin:/bin"),sdk,popen=rate,limit=4),"SDK_HTTP_429_STOP")
    def image(argv,**kw):return sp.Popen([sys.executable,str(fake),"Downloading x86-28_r12.zip"],**kw)
    reject(lambda:V.read_prompt(dict(PATH="/usr/bin:/bin"),sdk,popen=image,limit=4),"SDK_IMAGE_TRANSFER_STOP")
    (sdk/"licenses").mkdir();(sdk/"licenses"/"android-sdk-license").write_text("fake existing")
    first=V.snapshot(sdk);assert list(first)==["android-sdk-license"]
    (sdk/"licenses"/V.LICENSE_ID).write_text("fake existing rejection")
    reject(lambda:V.snapshot(sdk),"SDK_DBT_ALREADY_PRESENT_STOP")
    (sdk/"licenses"/V.LICENSE_ID).unlink()
    (sdk/"system-images/android-28/google_apis/x86").mkdir(parents=True)
    reject(lambda:V.snapshot(sdk),"SDK_API28_IMAGE_ALREADY_PRESENT_STOP")
print("fake SDK closed stdin/EOF, 429/transfer stop, absent license/image guard 6/6")
