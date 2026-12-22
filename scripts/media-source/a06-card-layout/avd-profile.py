"""One A06-only TV-shaped API 30 scratch AVD; no guest display mutations."""
from pathlib import Path
from runpy import run_path

P=Path(__file__).resolve().parent
BASE=run_path(str(P.parent/"p08-dual"/"display-preflight.py"))
PLAN=(1080,1920,320)  # natural panel axes; the exact Leanback Home requests landscape
KEYS=BASE["KEYS"]

def locked(body):
    _,fields=BASE["config_values"](body)
    return fields==dict(zip(KEYS,PLAN))

def prepare(root,name):
    p,original=BASE["read_owned"](root,name)
    other,local=BASE["config_values"](original)
    if not BASE["suitable"](PLAN) or not isinstance(local,dict):
        raise ValueError("A06_AVD_PLAN")
    if other and not other.endswith(("\n","\r")):other+="\n"
    changed=other+"".join(f"{key}={value}\n" for key,value in zip(KEYS,PLAN))
    if not locked(changed):raise ValueError("A06_AVD_PLAN")
    # Same private, singly linked, per-job config before the guest starts.
    p.write_text(changed,encoding="utf-8")
    q,check=BASE["read_owned"](root,name)
    if q!=p or check!=changed or not locked(check):raise ValueError("A06_AVD_PLAN_READBACK")
    return PLAN

def readback(root,name,shell):
    _,body=BASE["read_owned"](root,name)
    if not locked(body):raise ValueError("A06_AVD_PLAN_READBACK")
    return BASE["verify"](body,shell("wm","size",timeout=6),shell("wm","density",timeout=6))
