"""The bounded diagnostic never credits a frame; real Android is not run here."""
from pathlib import Path
from types import SimpleNamespace
import runpy
import xml.etree.ElementTree as ET
from dataclasses import replace
C=runpy.run_path(str(Path(__file__).with_name("case.py")))
R=C["R"]; F=C["F"]; owner=("481","aa45")
def wire(code,pass_=False,rc=0):
    tail=("WITNESSED",-1) if pass_ else ("NO_MATCH",0)
    return SimpleNamespace(returncode=rc,stdout=(f"INSTRUMENTATION_STATUS: probe={code}\n"
         f"INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal={tail[0]}\nINSTRUMENTATION_CODE: {tail[1]}\n"))
def witness(sec,kind):
    at=40000+sec*1000
    ps=SimpleNamespace(updated=at,position=sec*1000+250,owner=owner,record_tag=2)
    codec={"scope":lambda s,pid:pid==481 and s.owner==owner,
           "same":lambda a,b:a.owner==b.owner and a.record_tag==b.record_tag}
    raw=f"P09_MGMT_PIXEL_{sec}_{kind}"
    w=wire(raw,pass_=True)
    hit=C["packet"](R["PIXEL"],w)
    seen=C["visible_kind"](hit,ps,ps,at+100,at+300,owner,"FULL",codec)
    return (seen,C["diagnose"](w,hit,seen,"FULL"))

count=0
for name,reason in C["PIXEL_REFUSALS"].items():
    refused=wire(name)
    assert not C["packet"](R["PIXEL"],refused)
    assert C["diagnose"](refused,"",None,"FULL")==reason
    assert C["diagnose"](wire(name,pass_=True),"",None,"FULL")=="WIRE"
    assert C["diagnose"](wire(name,rc=2),"",None,"FULL")=="WIRE"
    count+=3
bad=wire("user-authored-label-not-allowed")
assert C["diagnose"](bad,"",None,"FULL")=="WIRE";count+=1
for status,want in [
  ({"SURFACE","FRAME_CLOCK"},"FRAME_CLOCK"),({"GLYPH","OWNER"},"GLYPH"),
  ({"KIND_SEEN_TIME_OR_OWNER_UNWITNESSED","GLYPH"},"KIND_SEEN_TIME_OR_OWNER_UNWITNESSED"),
  ({"CORRELATED_SINGLE","GLYPH"},"CORRELATED_SINGLE"),(set(),"NO_SAMPLE")]:
    assert C["summarize_facts"](status)==want;count+=1
assert witness(12,"CLEAR")[1]=="OTHER_KIND"
assert witness(9,"FULL")[1]=="KIND_SEEN_TIME_OR_OWNER_UNWITNESSED"
assert witness(6,"FULL")[1]=="CORRELATED_SINGLE";count+=3
# Three independent ordinary five-second occurrences in a burst. The
# previous one-cue cadence failed this same two-second schedule. The first
# and last tick of any cue still can't attest it.
segments=ET.fromstring(F["xml"]())
samples=[]
for sec in range(7,28,2):
    active=[r for r in segments if int(r.attrib["p"].split(",")[0])<=sec<int(r.attrib["p"].split(",")[0])+5]
    obs,reason=witness(sec,"FULL" if len(active)==4 else "CLEAR")
    if obs:samples.append(obs)
assert [x.second for x in samples]==[7,11,13,17]
assert [(a.second,b.second) for a,b in zip(samples,samples[1:]) if C["two"](a,b)]==[(11,13)]
one,two=witness(6,"FULL")[0],witness(8,"FULL")[0]
assert C["two"](one,two)
assert not C["two"](one,replace(two,bucket=two.bucket+1))
assert not C["two"](one,replace(two,owner=(("999","aa45"),owner,2)))
assert not C["two"](one,replace(two,initial_tick=one.final_tick+3010))
assert witness(9,"FULL")[0] is None and witness(10,"FULL")[0] is None
assert witness(16,"FULL")[0] is not None
count+=9
print(f"P09_FINITE_REFUSALS_AND_EXACT_PAIR {count}/{count}; no wrong epoch or unsupported packet")
