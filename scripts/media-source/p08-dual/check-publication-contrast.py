from dataclasses import replace
from pathlib import Path
import runpy
from types import SimpleNamespace as N
P=Path(__file__).resolve().parent
W=runpy.run_path(str(P/"dual-device-wire.py"))
C=runpy.run_path(str(P.parent/"tv-ci-vod-codec.py"))
OWNER=(461,10297,0)

def position(t):
    t=t//3000*3000
    return N(owner=OWNER,record_tag="owned",active=True,title="TITLE_MATCH",status="PLAYING",
             speed=1.0,position=t-30000,updated=t)

def series(one,two):
    s=tuple(sorted({one-156,one+165,one+250,two-156,two+165,two+317}))
    return tuple(W["Sample"](t,t+10,float(t)/1000,position(t)) for t in s)

def render(a,b):
    return W["Pair"]("LOWER_ONLY",a,a+24,b,b+24)

def check(a,gap,alter=lambda x:x):
    b=a+24+gap
    pair=render(a,b); info=alter(series(a,b))
    return W["correlation_reason"]("DEFAULT",pair,info,codec=C,base=position(a-700),pid=461,uid=10297,cutoff_ms=b+1000)

old=[check(t,440) for t in range(60000,63000,10)]
new=[check(t,3070) for t in range(60000,63000,10)]
assert len(old)==len(new)==300 and 0<old.count(None)<100 and new.count(None)==300
assert set(old)=={None,"CLOCK_PUBLICATION"}
flat=lambda rows:tuple(replace(x,media=rows[0].media) for x in rows)
assert check(60300,3070,flat)=="CLOCK_PUBLICATION"
changed=lambda rows:rows[:3]+tuple(replace(x,media=N(**(vars(x.media)|{"owner":(2,10297,0)}))) for x in rows[3:])
assert check(60300,3070,changed)=="CLOCK_OWNER"
assert check(60300,3070,lambda x:x[:3])=="CLOCK_SHAPE"
assert check(60300,3070,lambda x:x[:3]+tuple(replace(p,upper=p.upper+1630) for p in x[3:]))=="CLOCK_OWNER"
assert check(60300,3070,lambda x:x[:3]+tuple(replace(p,host=x[0].host) for p in x[3:]))=="CLOCK_ORDER"
assert check(45120,3070)=="CLOCK_CUE_WINDOW"
for tag,expect in (("OWNERSHIP","OPTICAL_OWNER"),("GLYPH","OPTICAL_GLYPH"),("CAPTURE","OPTICAL_CAPTURE"),("CLOCK","OPTICAL_CLOCK")):
    raw=f"INSTRUMENTATION_STATUS: probe=P08_DUAL_OPTICAL_{tag}_UNWITNESSED\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"
    assert W["optical_reluctance"](N(returncode=0,stdout=raw))==expect
    assert W["optical_reluctance"](N(returncode=0,stdout=raw+"unexpected data"))=="OPTICAL_WIRE"
print(f"P08_MEDIA3_3S_HOST_PHASE_AB {old.count(None)}/300 → {new.count(None)}/300 exact possible publication phases; no Android")
print("P08_DISTINCT_OPTICAL_OR_CLOCK_REASON 14 finite refusal checks; no raw output authorized")


# No raw window IDs, screenshot data or non-whitelisted status can appear.
for stage in W["OWNER_REASONS"]:
    raw="INSTRUMENTATION_STATUS: probe=P08_DUAL_OPTICAL_"+stage+"_UNWITNESSED\n"
    raw+="INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"
    assert W["optical_reluctance"](N(returncode=0,stdout=raw))=="OPTICAL_"+stage
    assert W["optical_reluctance"](N(returncode=0,stdout=raw.replace(stage,stage+"_SECRET")))=="OPTICAL_WIRE"
print("P08_OWNERSHIP_FINITE_A11_REPLY 10/10; test output cannot expose unknown fields")
