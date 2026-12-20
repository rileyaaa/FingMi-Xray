"""Synthetic envelope through the exact scoped receipt writer, no Android."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

C=runpy.run_path(str(Path(__file__).resolve().parents[1]/"tv-ci-receipt.py"))
WHO=dict(run="10420",attempt="1",source="a"*40,job="android-test")
abi="arm64-v8a"
case="P05_H264_TV_ASPECT"
steps=C["P05_ASPECT_STEPS"][case]
fmt="VERIFIED_TV_ARM64_EXO_ASPECT"
expect=lambda x,k: x[k]

def denied(call):
    try:call()
    except ValueError:return
    raise AssertionError("not rejected")

def trial(root,sign=True):
    r=C["Receipt"](root,WHO)
    r.start(regression=True,p05_aspect=True)
    assert r.load()["v"]==68 and C["P05_ASPECT_CASES"]==(case,)
    for phase in C["PHASES"][1:]:r.advance(phase)
    if sign:
        r.install(abi,"STARTED")
        r.install(abi,"VERIFIED",apk_sha256="a"*64)
        r.case(abi,case,"STARTED")
    return r
with TemporaryDirectory() as dir:
    d=Path(dir)
    r=trial(d/"positive")
    denied(lambda:r.local_phase(abi,case,steps[1]))
    denied(lambda:r.local_phase(abi,"P05_H264_MPV_TEXTURE",steps[0]))
    for mark in steps[:-1]:r.local_phase(abi,case,mark)
    denied(lambda:r.case(abi,case,"VERIFIED"))
    r.local_phase(abi,case,steps[-1])
    r.case(abi,case,"VERIFIED")
    r.finish()
    assert r.load()["final"]==fmt
    assert r.export(d/"export","success")["final"]==fmt
    only,list_other=list((d/"export").iterdir()),list((d/"positive").iterdir())
    assert len(only)==len(list_other)==1 and only[0].name=="receipt.json" and only[0].stat().st_size<8192
    failed=r.export(d/"failed","failure")
    assert failed["final"]=="INCOMPLETE" and failed["cause"]=="PRIOR_STEP_FAILED"
    n=trial(d/"no_install",False)
    denied(lambda:n.case(abi,case,"STARTED"))
    n.finish()
    assert n.load()["final"]=="INCOMPLETE"
    skip=C["Receipt"](d/"before",WHO);skip.start(regression=True,p05_aspect=True);skip.finish()
    assert skip.load()["final"]=="NOT_RUN"
    mixed=C["Receipt"](d/"mixed",WHO)
    denied(lambda:mixed.start(regression=True,p05_aspect=True,p05_owned_visual=True))
    denied(lambda:mixed.start(regression=False,p05_aspect=True))
    prev=C["Receipt"](d/"unchanged",WHO);prev.start(regression=True,p05_owned_visual=True)
    assert prev.load()["v"]==64
    print("P05_ASPECT_SCOPE_RECEIPT 12/12 seven ordered steps, failed export stays failed, sole synthetic bytes",only[0].stat().st_size)
