"""Fail-closed TV history fixture, timing and scoped receipt checks (no Android)."""
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
from xml.etree.ElementTree import Element, SubElement

here=Path(__file__).parent
v=runpy.run_path(str(here/"tv-ci-vod.py"))
h=runpy.run_path(str(here/"tv-ci-history.py"))
lanes=runpy.run_path(str(here/"tv-ci-lane.py"))
ci=runpy.run_path(str(here/"tv-ci-receipt.py"))
PKG=v["PKG"]

p=runpy.run_path(str(here/"tv-ci-media-proof.py"))
paused_raw=f"""    TV {PKG}/TV (userId=0)
      ownerPid=622, ownerUid=10064, userId=0
      package={PKG}
      active=true
      metadata: size=2, description={v['SHOW']}, {v['EPISODES'][1]}
      state=PlaybackState {{state=PAUSED(2), position=15123, speed=0.0, updated=12345}}
"""
paused=p["parse"](paused_raw,v["SHOW"])
assert paused.status=="PAUSED" and paused.position==15123 and paused.speed is None
assert v["observed_episode"](paused_raw,v["EPISODES"][1],p) is None

def node(a,n,bound,**extra):
    return SubElement(a,"node",attrib={"resource-id":PKG+":id/"+n,"package":PKG,"bounds":bound,
                                       "visible-to-user":"true","enabled":"true",**extra})

def home(kind):
    doc=Element("hierarchy")
    grid=node(doc,"recycler","[0,40][1000,800]")
    node(grid,"text","[20,80][220,115]",text="History")
    def card(y,remark,focus):
        row=node(grid,"row_content",f"[0,{y}][980,{y+180}]")
        if kind=="ROW_CLASS" and y==125:
            row.attrib.update({"resource-id":"","class":v["MENU_ROW"]})
        if kind=="FOREIGN_ROW" and y==125:
            row.attrib["package"]="other.example"
        tile=node(row,"vod",f"[14,{y+10}][270,{y+170}]",
                  clickable="true",focusable="true",focused=focus)
        node(tile,"name",f"[34,{y+25}][210,{y+55}]",text=v["SHOW"])
        node(tile,"remark",f"[34,{y+80}][210,{y+110}]",text=remark)
    if kind!="RECOMMEND_ONLY":
        card(125,v["EPISODES"][1] if kind!="FIRST_EPISODE" else v["EPISODES"][0],"true")
    if kind=="TWO_HISTORY":
        card(308,v["EPISODES"][1],"false")
    node(grid,"text","[20,500][220,535]",text="Recommend")
    if kind=="DUPLICATE_HEADER":
        node(grid,"text","[20,506][220,546]",text="Recommend")
    card(550,v["EPISODES"][1] if kind=="RECOMMEND_ONLY" else "Synthetic 593 TV","true" if kind=="WRONG_FOCUS" else "false")
    return list(doc.iter("node"))

for label,expected in (("VALID",True),("ROW_CLASS",True),("FOREIGN_ROW",None),("FIRST_EPISODE",None),("RECOMMEND_ONLY",None),
                       ("TWO_HISTORY",None),("DUPLICATE_HEADER",None),("WRONG_FOCUS",False)):
    got=h["live_card"](v,home(label))
    assert (got.focused if got is not None else None) is expected,label

for save,pos,elapsed,speed,state,accepted in (
    (14500,14600,2.0,1., "PLAYING",True),
    (14500,14000,1.6,1., "PLAYING",True),
    (14500,1600,1.6,1., "PLAYING",False),
    (14500,14400,7.3,1., "PLAYING",False),
    (14500,14500,1.6,2., "PLAYING",False),
    (14500,14500,1.6,1., "PAUSED",False),
    (5800,5800,1.6,1., "PLAYING",False),
    (14500,31000,1.6,1., "PLAYING",False)):
    p=SimpleNamespace(status=state,position=pos,speed=speed)
    assert h["position_continuity"](save,p,elapsed) is accepted,(save,pos,elapsed,speed,state)

j=v["Journal"](clock=lambda:10.)
m=v["MEDIA"][1]
j.complete(m,5.)
old=j.gate("detail")
j.complete("detail",12.)
j.complete(m,8.) # completed late, began before the fence
assert old==10 and j.newly_completed("detail",old) and not j.newly_completed(m,old)
j.complete(m,14.)
assert j.newly_completed(m,old) and j.follows(m,4.) and not j.follows(m,12.)
print("TV_HISTORY_VIEW 8/8, POSITION 8/8, FRESH_BODY retained first and fresh traffic separately")

with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    (d/".ac").mkdir()
    marker=d/".ac/fingmi593-tv-test"
    marker.write_bytes(b"mode=full\nscope=tv-history\nrun=20261218t000001z-01\n")
    assert lanes["select_mode"](d)=="full" and lanes["tv_history"](d)
    assert not (lanes["tv_recovery"](d) or lanes["tv_catalog_focus"](d) or lanes["tv_lifecycle"](d))
    who={"run":"1","attempt":"1","job":"android-test","source":"a"*40}
    report=ci["Receipt"](d/"r",who)
    report.start(regression=True,history=True)
    body=report.load()
    assert body["v"]==ci["HISTORY_VERSION"] and set(body["tests"])==set(ci["ABIS"])
    assert ci["case_order"](body["v"])==("A02","V06_HISTORY")
    for phase in ci["PHASES"][1:]:
        report.advance(phase)
    for abi in ci["ABIS"]:
        report.install(abi,"STARTED");report.install(abi,"VERIFIED")
        for case in ci["HISTORY_CASES"]:
            report.case(abi,case,"STARTED");report.case(abi,case,"VERIFIED")
    assert ci["complete"](report.load())
    assert ci["completed_label"](report.load())=="VERIFIED_TV_HISTORY_ONLY"
    print("TV_HISTORY_RECEIPT separate exact source/ABI/complete case contract")

from contextlib import contextmanager

class Stop(Exception):
    pass

def req(ok,why):
    if not ok:
        raise Stop(why)

def trial(fault=None):
    now=0.0
    lifecycle="OLD_VIDEO"
    signals=[]
    updates=[]
    history_picks=0
    saved=15_000

    def clock():
        return now
    journal=v["Journal"](clock=clock)

    def wait(check,why,max_secs=20):
        nonlocal now
        for _ in range(int(max_secs*5)):
            result=check()
            if result:
                return result
            now+=0.2
        raise Stop(why)

    def shell(*args,timeout=20,check=True):
        nonlocal lifecycle
        if args==("pidof",PKG):
            if lifecycle=="STOPPED":
                return SimpleNamespace(stdout="")
            return "7999" if lifecycle.startswith("NEW") else "622"
        if args==("dumpsys","media_session"):
            return lifecycle
        if args==("am","force-stop",PKG):
            req(lifecycle=="OLD_HOME","TEST_BAD_FORCE_STOP_ORDER")
            lifecycle="STOPPED"
        else:
            raise AssertionError(args)
        return SimpleNamespace(returncode=0,stdout="")

    def window(tv,name):
        if name=="HomeActivity":
            return {"OLD_HOME":"a31","NEW_HOME":"b31"}.get(lifecycle)
        if name=="VodActivity":
            return "a33" if lifecycle=="OLD_CATALOG" else None
        return {"OLD_VIDEO":"a41","NEW_VIDEO":"b41"}.get(lifecycle)

    @contextmanager
    def synthetic(*args):
        yield "http://127.0.0.1:6012",journal

    def key(name):
        nonlocal now
        req(name=="DPAD_CENTER" and lifecycle=="OLD_VIDEO","TEST_UNOWNED_ACTIVATION")
        now+=0.01
        journal.complete(v["MEDIA"][1],clock())

    def episode(raw,label,proof):
        if raw not in ("OLD_VIDEO","NEW_VIDEO"):
            return None
        status="PLAYING"
        if fault=="WRONG_EPISODE" and raw=="NEW_VIDEO":
            return None
        p=saved
        owner=622
        if raw=="NEW_VIDEO":
            owner=7999
            # Two moving positions: first from the saved timestamp; second
            # can be an intentional rewind to test the real after-anchor gate.
            p=(0 if fault=="ZERO_POSITION" else saved+750+int(clock()*100))
            if updates and fault=="REWIND":
                p=50
            updates.append(p)
        return SimpleNamespace(status=status,speed=1.,position=p,button_route=False,
                               owner=(owner,1,0),record_tag=raw[0:3],updated=10)

    def inspect():
        return None if fault=="DETAIL_LOST" and journal.has(v["MEDIA"][1]) else SimpleNamespace(focus=("episode",v["EPISODES"][1]),order=v["EPISODES"])

    def start():
        nonlocal lifecycle
        if fault=="SAME_OLD_PROCESS":
            lifecycle="OLD_HOME"
        else:
            lifecycle="NEW_HOME"
    def dpad(_,name,*rest):
        nonlocal lifecycle, history_picks, now
        if name=="BACK":
            if lifecycle=="OLD_VIDEO":
                lifecycle="OLD_CATALOG" if fault!="WRONG_BACK_DESTINATION" else "OLD_HOME"
            elif lifecycle=="OLD_CATALOG":
                lifecycle="OLD_HOME"
            elif lifecycle=="NEW_VIDEO":
                lifecycle="NEW_HOME"
            else:
                raise AssertionError((lifecycle,name))
            now+=0.08
            return
        req(name=="DPAD_CENTER" and lifecycle=="NEW_HOME","TEST_ACTIVATING_NONHISTORY")
        history_picks+=1
        lifecycle="NEW_VIDEO"
        now+=0.1
        if fault!="NO_NEW_DETAIL":
            journal.complete("detail",clock())
        if fault!="NO_NEW_MEDIA":
            journal.complete(v["MEDIA"][1],clock())

    def advance(*a):
        req(a[-1](),"TEST_INITIAL_BODY_REQUIRED")
    tv={"require":req,"wait":wait,"shell":shell,"ui":lambda:home("VALID"),"start":start}
    used={**v,"catalog_server":synthetic,
          "show_catalog":lambda *_:v["DetailOwner"]("622","a41"),
          "direct_detail":lambda *_:(inspect,key),"prime_detail":lambda *_:None,"choose_dpad":lambda *_:None,
          "advance_episode":advance,"observed_episode":episode,"dpad_key":dpad,"current_window":window}
    # The case uses its own owner binder; emulate its same process/window checks.
    class Owner:
        def __init__(self,pid,token):
            self.pid,self.window=pid,token
        def verify(self,t,phase):
            req(shell("pidof",PKG)==self.pid and window(tv,"VideoActivity")==self.window,phase)
    used.update(DetailOwner=Owner,show_catalog=lambda *_:Owner("622","a41"))
    now=1.0
    try:
        def finished_state(*_):
            return SimpleNamespace(status="PLAYING" if fault=="SESSION_LEAK" else "SESSION_MISSING",active=fault=="SESSION_LEAK")
        h["run"](tv,used,{"publication_pair":lambda a,b,_:"POSITION_ADVANCED","parse":finished_state},
                 b"",b"",None,signals.append)
        return "VERIFIED",history_picks,signals
    except Stop as e:
        return str(e),history_picks,signals

for fault,expected,picks in (
    (None,"VERIFIED",1),("DETAIL_LOST","TV_HISTORY_EXIT_DETAIL_FOCUS_UNWITNESSED",0),
    ("WRONG_BACK_DESTINATION","TV_HISTORY_BACK_DESTINATION_UNWITNESSED",0),
    ("SAME_OLD_PROCESS","TV_HISTORY_FRESH_PROCESS_UNWITNESSED",0),
    ("NO_NEW_DETAIL","TV_HISTORY_NONZERO_POSITION_NOT_RESTORED",1),
    ("NO_NEW_MEDIA","TV_HISTORY_NONZERO_POSITION_NOT_RESTORED",1),
    ("WRONG_EPISODE","TV_HISTORY_NONZERO_POSITION_NOT_RESTORED",1),
    ("ZERO_POSITION","TV_HISTORY_NONZERO_POSITION_NOT_RESTORED",1),
    ("REWIND","TV_HISTORY_RESTORED_POSITION_REWOUND",1),
    ("SESSION_LEAK","TV_HISTORY_RESTORED_SESSION_NOT_RELEASED",1),
):
    result,actual,events=trial(fault)
    assert (result,actual)==(expected,picks),(fault,result,actual,events)
print("TV_HISTORY_ORCHESTRATION 10/10 fake TV; app-owned Back path, exact history activation, rejects zero/stale/replacement/rewind")
