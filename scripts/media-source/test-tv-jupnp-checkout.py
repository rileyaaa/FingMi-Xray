"""Exercise the standalone checkout dependency through the production loaders; no JAR execution."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib, runpy, shutil, socket, subprocess, tempfile, urllib.request

S = Path(__file__).resolve().parent
BASE = S.parents[1]
SOURCE = BASE / "m2/org/jupnp/org.jupnp/3.0.6/org.jupnp-3.0.6.jar"
P = runpy.run_path(str(S / "tv-preflight.py"))
M = runpy.run_path(str(S / "tv-maven.py"))
D = runpy.run_path(str(S / "tv-ci-dependencies.py"))
V = runpy.run_path(str(S / "tv-jupnp-checkout.py"))
PLAN, _, _ = D["load_plan"]()
ROW = M["parse"](M["read"](S / "assemble-maven.lock", M["LOCK"]))[V["COORD"]]
assert ROW == (V["PIN"], V["SIZE"], "central")
ROW_COMP = [(p,n,u,c) for p,n,u,c in P["plan"]() if u==V["URL"]]
assert len(ROW_COMP)==1 and ROW_COMP[0][0:2]==(V["PIN"],V["NAME"])

def denied(*_a, **_kw):
    raise AssertionError("Unexpected live network or process invocation")


def verify(where, variant, work):
    root=work/"checkout"
    local=root/"m2"/V["COORD"]
    local.parent.mkdir(parents=True)
    if variant=="good" or variant=="lock":
        shutil.copyfile(SOURCE,local)
    elif variant=="sha":
        data=bytearray(SOURCE.read_bytes())
        data[-1]^=0x01
        local.write_bytes(data)
    elif variant=="size":
        local.write_bytes(b"wrong length")
    elif variant=="link":
        local.symlink_to(SOURCE)
    else:
        assert variant=="missing"
    seed=work/"seed"
    seed_file=seed/V["COORD"]
    # Exact unrelated pre-existing seed may not bypass the required checkout.
    seed_file.parent.mkdir(parents=True)
    shutil.copyfile(SOURCE,seed_file)
    calls=[]
    allow={k:"JUPNP_CHECKOUT_"+state for k,state in (
        ("missing","REQUIRED"),("sha","SHA256_MISMATCH"),("size","SIZE_MISMATCH"),("link","PATH_REFUSED"))}
    allow["lock"]="JUPNP_LOCK_FINGERPRINT_MISMATCH"
    slot=ROW if variant!="lock" else ("0"*64,ROW[1],ROW[2])
    pins=ROW_COMP if variant!="lock" else [("0"*64,*ROW_COMP[0][1:])]
    if where=="compiler":
        f=P["stage"]
        g=f.__globals__
        kwargs={"TV":{**g["TV"],"REPO":root},"plan":lambda:pins,
                "build_opener":lambda *_:SimpleNamespace(open=denied)}
        def run():
            f(work/"compiler")
            assert (work/"compiler"/V["NAME"]).read_bytes()==SOURCE.read_bytes()
    elif where=="assemble":
        f=M["layout"]
        g=f.__globals__
        kwargs={"ROOT":root}
        def run():
            f(seed,work/"assembled",{V["COORD"]:slot},fetch=True)
            assert (work/"assembled"/V["COORD"]).read_bytes()==SOURCE.read_bytes()
    else:
        f=D["verify"]
        g=f.__globals__
        kwargs={}
        def run():
            a,b=[[x for x in PLAN[role] if x.address==V["URL"]] for role in ("COMPILER","MAVEN")]
            if variant=="lock":
                a=[D["Entry"](V["URL"],"0"*64,1<<22)]
            plan=dict(COMPILER=a,MAVEN=b,MEDIA_METADATA=[])
            report=D["fresh_report"]()
            report["counts"]["COMPILER"]["expected"]=report["counts"]["MAVEN"]["expected"]=1
            report["counts"]["MEDIA_METADATA"]["expected"]=0
            if not f(plan,root,denied,report):
                raise ValueError(report["reason"])
            assert report["counts"]["COMPILER"]["checkout"]==1
            assert report["counts"]["MAVEN"]["seed"]==1
            assert sum(x["publisher"] for x in report["counts"].values())==0
            assert report["apk"]==report["android"]=="NOT_RUN"
    original=g["JUPNP"]["read_checkout"]
    def checked(*args,**kw):
        calls.append(1)
        return original(*args,**kw)
    with patch.dict(g,kwargs), patch.dict(g["JUPNP"],read_checkout=checked):
        try:
            run()
        except ValueError as error:
            result=str(error)
        else:
            result="LOCKED_CHECKOUT_OK"
    assert result==allow.get(variant,"LOCKED_CHECKOUT_OK"),(where,variant,result)
    assert len(calls)==(0 if where=="dependency-only" and variant=="lock" else 1), (where,variant,calls)
    assert not (work/"compiler").exists() or variant=="good"
    assert not (work/"assembled").exists() or variant=="good"
    print("OFFLINE_CHECKOUT_ONLY",where,variant,result,"LOCAL_READ_ATTEMPTS",len(calls),"PUBLISHER_REQUESTS",0)

assert SOURCE.stat().st_size==V["SIZE"] and hashlib.sha256(SOURCE.read_bytes()).hexdigest()==V["PIN"]
with patch.object(socket,"socket",denied), patch.object(socket,"create_connection",denied), \
     patch.object(subprocess,"Popen",denied), \
     patch.object(urllib.request,"build_opener",lambda *_:SimpleNamespace(open=denied)):
    for where in ("compiler","dependency-only","assemble"):
        for variant in ("good","missing","size","sha","link","lock"):
            with tempfile.TemporaryDirectory(prefix="tv-checked-dependency-") as temp:
                verify(where,variant,Path(temp))
print("3 PATHS × 6 FIXTURES ; ZERO PUBLISHER REQUESTS ; ZERO JAR EXECUTION ; TEMPORARY COPIES REMOVED")
