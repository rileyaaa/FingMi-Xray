"""Normal TV source history, one already-admitted stock package and no helper."""
from pathlib import Path
from runpy import run_path
import re,socket,time

HERE=Path(__file__).resolve().parent
SIDE=run_path(str(HERE/"stock-sidecar.py"))
ABI="arm64-v8a"
PKG=SIDE["PKG"]
CASE=SIDE["CASE"]
COLD_CASE=SIDE["COLD_CASE"]
def need(ok,why):
    if not ok:raise ValueError("DEPOT_TV_BATCH_"+why)
def batch(ci,runner,report,apk,abi,pin,source,work,hard,*,clock=time.monotonic,sleep=time.sleep,
          interfaces=socket.if_nameindex,run=run_path,side=SIDE["run"]):
    who=report.who;body=report.load()
    version=body["v"]
    which={ci["LIVE_TYPED_DEPOT_VERSION"]:(CASE,"LIVE_TYPED_DEPOT_STEPS","STEPS"),
           ci["LIVE_DEPOT_COLD_VERSION"]:(COLD_CASE,"LIVE_DEPOT_COLD_STEPS","COLD_STEPS")}
    need(version in which,"ENTRY")
    case,registry,definition=which[version]
    steps=tuple(SIDE["F"][definition])
    need(body["identity"]==who and who["attempt"]=="1" and who["job"]=="android-test"
         and body["phase"]=="ANDROID_READY" and ci[registry]=={case:steps} and abi==ABI and set(body["tests"])=={ABI}
         and body["tests"][ABI]["install"]=="NOT_RUN" and body["tests"][ABI]["cases"]=={}
         and {n for _,n in interfaces()}=={"lo"} and type(pin) is str and re.fullmatch(r"[a-f0-9]{64}",pin)
         and type(hard) is float and 0<hard-clock()<=1120. and apk.name==ABI+".apk","ENTRY")
    if hard-clock()<970.:
        print(ABI,case,"NOT_RUN","DEPOT_TV_BATCH_BUDGET",flush=True)
        return [case]
    old=run(str(source/"tv-ci-local-sources.py"))
    legacy=run(str(source/"tv-ci-import-batch.py"))
    hard_cleanup=hard-14.
    inner=hard-55.
    sh=old["limited"](runner,hard_cleanup,clock,"shell")
    adb=old["limited"](runner,hard_cleanup,clock,"adb")
    with legacy["exclusive"](ci,work):
        need(not sh("pm","list","packages",PKG,timeout=4).strip()
             and old["clean_handoff"](runner,"org.fingmi593.wholeproof",min(clock()+12,inner),clock),
             "PREEXISTING")
        report.install(abi,"STARTED")
        failure=None
        end=None
        try:
            runner["package_info"](abi,apk,pin)
            report.install(abi,"VERIFIED",apk_sha256=pin)
            report.case(abi,case,"STARTED")
            seen=[]
            def emitted(label):
                need(len(seen)<len(steps)-1 and label==steps[len(seen)],"FACT_ORDER")
                report.local_phase(abi,case,label);seen.append(label)
                print(abi,case,label,"VERIFIED",flush=True)
            try:
                end=side(source,runner,(case,abi,30,who["attempt"],who["source"],True),pin,emitted,
                         deadline=inner,clock=clock,sleep=sleep,interfaces=interfaces)
                need(end==steps[-1] and tuple(seen)==steps[:-1],"FINAL_FACT")
            except (OSError,ValueError,runner.get("Stop",RuntimeError)) as err:
                value=str(err)
                failure=value if re.fullmatch(r"(?:DEPOT_TV|L04_IMPORT|STORAGE|V02_LOCAL|L04)_[A-Z0-9_]{3,75}",value
                                              ) else "DEPOT_TV_BATCH_UNWITNESSED"
        finally:
            if sh("pm","list","packages",PKG,timeout=3).strip():
                need(old["same_install"](sh,pin),"CLEANUP_IDENTITY")
                response=adb("uninstall",PKG,timeout=16)
                need("Success" in response.splitlines(),"CLEANUP_UNINSTALL")
                need(not sh("pm","list","packages",PKG,timeout=3).strip(),"CLEANUP_RETAINED")
            need(adb("reverse","--list",timeout=3)=="","CLEANUP_REVERSE_RETAINED")
    if failure is not None:
        report.case(abi,case,"ASSERTION_NOT_MET")
        print(abi,case,"ASSERTION_NOT_MET",failure,flush=True)
        return [case]
    report.local_phase(abi,case,end)
    report.case(abi,case,"VERIFIED")
    print(abi,case,end,"VERIFIED",flush=True)
    return []
