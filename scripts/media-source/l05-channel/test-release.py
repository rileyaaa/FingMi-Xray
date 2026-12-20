"""Proof boundaries for the scoped API30 format and two independent reads."""
import ast
import os
from pathlib import Path
from runpy import run_path

HERE=Path(__file__).resolve().parent
R=run_path(str(HERE/"release.py"))
F=run_path(str(HERE/"release_transcript.py"))
P=run_path(str(HERE.parent/"tv-ci-media-proof.py"))
P["parse"].__globals__["LABELS"]={"Atlas Twin"}
app=F["APP"]
foreign=F["FOREIGN"]
rec=F["record"]
dump=F["dump"]
priority=rec(700,tag="other",pkg=foreign)
live=rec(501)
stopped=rec(501,state=1)
last=F["SHORT_ABSENT"]

cases=(
 ("valid-empty",dump(),"RELEASED"),
 ("valid-global-foreign",dump(priority=priority),"RELEASED"),
 ("valid-foreign-profile",dump(other_user=True),"RELEASED"),
 ("valid-foreground-other",dump(priority,route=foreign+"/other (userId=0)"),"RELEASED"),
 ("valid-crlf",dump().replace("\n","\r\n"),"RELEASED"),
 ("title-stopped-only",dump(stopped),"SESSION_INACTIVE_RETAINED"),
 ("title-paused",dump(rec(501,state=2)),"SESSION_PAUSED_RETAINED"),
 ("title-playing",dump(live),"SESSION_PLAYING_PUBLISHED"),
 ("same-title-stale-pid",dump(rec(500)),"SESSION_STALE_OWNER"),
 ("own-route-without-row",dump(route=app+"/atlas (userId=0)"),"SESSION_ROUTE_RETAINED"),
 ("own-row-among-foreign",dump(priority,live),"SESSION_PLAYING_PUBLISHED"),
 ("duplicate-own",dump(live,live),"SESSION_DUMP_UNWITNESSED"),
 ("foreign-priority-truncated",dump(priority=priority).replace("  "+priority[1]+"\n",""),"SESSION_DUMP_UNWITNESSED"),
 ("own-in-foreign-profile",dump(other_user=True).replace(foreign,app),"SESSION_STALE_OWNER"),
 ("foreign-wrong-uid",dump(priority,route=foreign+"/other (userId=0)").replace("10142, userId","110142, userId"),"SESSION_DUMP_UNWITNESSED"),
 ("wrong-user",dump().replace("full_user=0","full_user=10"),"SESSION_DUMP_UNWITNESSED"),
 ("count-mismatch",dump().replace("have 0 sessions","have 1 sessions"),"SESSION_DUMP_UNWITNESSED"),
 ("deleted-audio-tail",dump().split("Audio playback")[0],"SESSION_DUMP_UNWITNESSED"),
 ("header-only-fragment",last,"SESSION_DUMP_UNWITNESSED"),
 ("stopped-record-truncated",dump(stopped).replace("      launchIntent=null\n",""),"SESSION_DUMP_UNWITNESSED"),
 ("empty", "","SESSION_DUMP_UNWITNESSED"),
 ("invalid-control",dump()+"\x00","SESSION_DUMP_UNWITNESSED"))
for name,text,want in cases:
    got=R["session_status"](text,501,P["parse"])
    assert got==want,(name,got,want)
print("L05_AOSP30_SESSION_FORMAT",f"{len(cases)}/{len(cases)}","finite scoped results; no Android dump read")

s=F["SERVICE"]
c=F["COMPONENT"]
scases=((F["NO_SERVICE"],"RELEASED"),(s+"\n\n  No services match: "+c,"RELEASED"),
        (F["OWN_SERVICE"],"SERVICE_RETAINED"),(s,"SERVICE_DUMP_UNWITNESSED"),
        ("No services match: "+c,"SERVICE_DUMP_UNWITNESSED"),
        (s+"\n  No services match: "+foreign+"/.Player","SERVICE_DUMP_UNWITNESSED"),
        (F["NO_SERVICE"]+F["OWN_SERVICE"],"SERVICE_RETAINED"),
        (s+"\n  (nothing)\ntruncated","SERVICE_DUMP_UNWITNESSED"),
        (s+"\n  * ServiceRecord{012a u0 "+foreign+"/.Player}\n","SERVICE_DUMP_UNWITNESSED"))
for text,want in scases:
    assert R["service_status"](text)==want,want
print("L05_COMPONENT_FILTER",f"{len(scases)}/{len(scases)}","component retired or bounded refusal")

for labels,want in (
    (((0,"RELEASED"),(.1,"RELEASED")),False),
    (((0,"RELEASED"),(.35,"RELEASED")),True),
    (((0,"RELEASED"),(.2,"SERVICE_RETAINED"),(.35,"RELEASED")),False),
    (((0,"RELEASED"),(7.1,"RELEASED")),False),
    (((0,"RELEASED"),(7.1,"RELEASED"),(7.5,"RELEASED")),True),
    (((0,"RELEASED"),(-.2,"RELEASED")),False)):
    pair=R["Pair"]()
    for stamp,code in labels:
        answer=pair.observe(code,stamp,lambda _:False)
    assert answer is want
pair=R["Pair"]()
assert not pair.observe("RELEASED",0,lambda _:False)
assert not pair.observe("RELEASED",.35,lambda cut:cut==0)
print("L05_DUAL_WITNESS_CLOCK 7/7 including reset, no unconfirmed late fetch")

rig=run_path(str(HERE/"fixture.py"))
book=rig["Book"]()
import time
mark=time.monotonic()
assert book.release_activity(mark)=="QUIET"
book.begin(next(iter(rig["MEDIA"].values())))
assert book.release_activity(mark)=="MEDIA_REQUEST_AFTER_ABSENCE"
for _ in range(500):book.begin("/not-media")
assert book.release_activity(mark)=="MEDIA_TRACE_UNWITNESSED"
print("L05_TRANSPORT_JOURNAL 3/3, overflow cannot certify quiet")

if old:=os.environ.get("L05_OLD_JOURNEY"):
    # Test the actual historical source against the same data and media parser.
    fn=next(n for n in ast.parse(Path(old).read_text()).body if isinstance(n,ast.FunctionDef) and n.name=="release")
    import re
    env={"re":re,"PROOF":P}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"exact-old-journey","exec"),env)
    o=env["release"]
    contrast=((last,True,"SESSION_DUMP_UNWITNESSED"),
              (dump(stopped).replace("      launchIntent=null\n",""),True,"SESSION_DUMP_UNWITNESSED"),
              (dump(stopped),True,"SESSION_INACTIVE_RETAINED"),
              (dump(priority=priority),False,"RELEASED"),
              (dump(other_user=True),False,"RELEASED"),
              (dump(),True,"RELEASED"),(dump(rec(501,state=2)),False,"SESSION_PAUSED_RETAINED"))
    for text,was,want in contrast:
        assert o(text,501) is was and R["session_status"](text,501,P["parse"])==want,(was,want)
    print("L05_EXACT_BEFORE_AFTER 7/7; old accepted incomplete/inactive, rejected two valid foreign shapes")
