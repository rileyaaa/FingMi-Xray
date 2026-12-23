"""Deterministic fail-closed checks for the Android P03 lane, not an emulator replacement."""
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import re
import runpy
import tempfile
from types import SimpleNamespace

here=Path(__file__).resolve().parent
v=runpy.run_path(str(here/"tv-ci-vod.py"))
media=runpy.run_path(str(here/"tv-ci-media.py"))
e=runpy.run_path(str(here/"tv-ci-engine.py"))
lanes=runpy.run_path(str(here/"tv-ci-lane.py"))
ci=runpy.run_path(str(here/"tv-ci-receipt.py"))
P=media["MEDIA"]
Read=P["Read"]
PKG=v["PKG"]
TITLE=v["SHOW"]
episode=v["EPISODES"][1]

# The installed TV player, not its private per-item delegate, owns Media3's
# public capability. PlayerWrapper returns empty metadata without this read.
outer=(here/"MpvTvSession.java").read_text(encoding="utf-8").split("protected State getState()",1)[1]
outer=outer.split("protected ListenableFuture<?> handleSetMediaItems",1)[0]
published=outer.split("Commands.Builder().addAll(",1)[1].split(");",1)[0]
assert "COMMAND_GET_METADATA" in {c.strip() for c in published.split(",")}
assert re.search(r"return state.buildUpon\(\).setAvailableCommands\(commands.build\(\)\)",outer)
assert "new State.Builder().setAvailableCommands(commands.build())" in outer
assert "if (media != null) state.setPlaylist(" in outer and ".setMediaItem(media)" in outer
def timed(position,when,state="PLAYING",*,pid=2244,tag="TV"):
    return Read("TITLE_MATCH",state,position,1.0 if state=="PLAYING" else None,
                when,(pid,10001,0),True,False,tag)

p=timed(18350,1000)
frozen=timed(22450,2230,"PAUSED")
for mode,origin,target,delta,expected in (
    (False,p,timed(19300,2000),1.6,"VERIFIED"),
    (False,p,timed(18300,1200),1.3,"VERIFIED"),
    (False,p,timed(30,2000),1.6,"PLAY_POSITION_REWOUND"),
    (False,p,timed(31000,2000),1.6,"PLAY_POSITION_JUMPED"),
    (False,p,timed(19300,2000,tag="other"),1.6,"SESSION_REPLACED"),
    (False,p,timed(19300,1000),1.6,"NO_FRESH_PUBLICATION"),
    (False,p,None,1.6,"NO_PROOF"),
    (False,p,timed(19300,2000),13.1,"TIMING_UNPROVEN"),
    (False,p,replace(timed(19300,2000),speed=1.25),1.6,"PLAY_STATE_CHANGED"),
    (True,frozen,timed(22640,2900,"PAUSED"),1.5,"VERIFIED"),
    (True,frozen,timed(112,2900,"PAUSED"),1.5,"PAUSED_POSITION_MOVED"),
    (True,frozen,timed(22640,2900),1.5,"PAUSE_LOST"),
    (True,frozen,timed(22640,2230,"PAUSED"),1.5,"NO_FRESH_PUBLICATION"),
    (True,frozen,timed(22640,2900,"PAUSED",pid=2281),1.5,"SESSION_REPLACED"),
):
    actual=e["Transition"](origin,100.,mode).classify(target,100.+delta)
    assert actual==expected,(expected,actual)
print("TV_ENGINE_TRANSITIONS 14/14; actual first eligible publication required, never allow a rewind to catch up")

wire=f"""    TV {PKG}/TV (userId=0)
      ownerPid=2244, ownerUid=10001, userId=0
      package={PKG}
      active=true
      metadata: size=2, description={TITLE}, {episode}
      state=PlaybackState {{state=PAUSED(2), position=22333, speed=0.0, updated=12345}}
"""
got=v["observed_episode"](wire,episode,P,paused=True)
assert got is not None and got.position==22333 and got.speed is None
assert v["observed_episode"](wire,episode,P) is None
assert v["observed_episode"](wire,v["EPISODES"][0],P,paused=True) is None

# A playing session with no Media3 title can never prove the active episode.
missing_title=wire.replace(f"size=2, description={TITLE}, {episode}","size=0, description=, , ")
missing_title=missing_title.replace("state=PAUSED(2)","state=PLAYING(3)").replace("speed=0.0","speed=1.0")
assert P["parse"](missing_title,TITLE).status=="PLAYING"
assert v["observed_episode"](missing_title,episode,P) is None
def receipt(mode,mark,*,ok):
    raw=f"""INSTRUMENTATION_STATUS: probe={mark}
INSTRUMENTATION_STATUS_CODE: 1
INSTRUMENTATION_RESULT: signal={"WITNESSED" if ok else "NO_MATCH"}
INSTRUMENTATION_CODE: {"-1" if ok else "0"}
"""
    return media["parse_control_output"](mode,SimpleNamespace(stdout=raw,returncode=0))
for mode in media["ENGINE_MODES"]:
    assert receipt(mode,"ENGINE_REMOTE_WITNESSED",ok=True).verified
    assert receipt(mode,"ENGINE_TARGET_FOCUS_UNWITNESSED",ok=False).reason=="ENGINE_TARGET_FOCUS_UNWITNESSED"
    assert receipt(mode,"ENGINE_TARGET_FOCUS_UNWITNESSED",ok=True).reason=="PROTOCOL"
    assert receipt(mode,"arbitrary disallowed text",ok=False).reason=="PROTOCOL"
with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    (d/".ac").mkdir()
    marker=d/".ac/fingmi593-tv-test"
    marker.write_bytes(b"mode=full\nscope=tv-engine\nrun=20261218t010000z-01\n")
    assert lanes["select_mode"](d)=="full" and lanes["tv_engine"](d)
    assert not (lanes["tv_history"](d) or lanes["tv_recovery"](d) or lanes["xray_probe"](d))
    report=ci["Receipt"](d/"r",{"run":"1","attempt":"1","job":"android-test","source":"c"*40})
    report.start(regression=True,engine=True)
    body=report.load()
    assert body["v"]==ci["ENGINE_VERSION"] and set(body["tests"])==set(ci["ABIS"])
    assert ci["case_order"](body["v"])==("A02","P03_ENGINE")
    for phase in ci["PHASES"][1:]:
        report.advance(phase)
    for abi in ci["ABIS"]:
        report.install(abi,"STARTED");report.install(abi,"VERIFIED")
        for case in ci["ENGINE_CASES"]:
            report.case(abi,case,"STARTED");report.case(abi,case,"VERIFIED")
    assert ci["complete"](report.load()) and ci["completed_label"](report.load())=="VERIFIED_TV_ENGINE_ONLY"
print("TV_ENGINE_RECEIPT exact modes and two ABI Android proof")

class Stop(Exception):
    pass
def require(ok,why):
    if not ok:
        raise Stop(why)

class Refused:
    def __init__(self,reason):self.reason=reason
    def __bool__(self):return False


def rehearse(fault="", *, return_witness=False):
    now=100.
    state="INTRO"
    engine="EXO"
    playback=timed(18_200,18000)
    events=[]
    calls=[]
    notes=[]
    content=v["MEDIA"][1]
    journal=v["Journal"](clock=lambda:now)
    def wait(fn,why,timeout=20):
        nonlocal now,playback
        for i in range(round(timeout*5)):
            result=fn()
            if result:
                return result
            now+=.2
            if playback.status=="PLAYING" and state!="INTRO" and not (fault=="STALE_CLOCK" and engine=="MPV"):
                playback=replace(playback,position=playback.position+200,updated=playback.updated+200)
        raise Stop(why)
    class Owner:
        pid="2244"
        def verify(self,t,phase): require(state!="REPLACED",phase)
    @contextmanager
    def server(*_):
        yield ("http://127.0.0.1:6132",journal)
    def controls(mode,*,timeout):
        nonlocal state,playback,engine,now
        calls.append(mode)
        if mode=="OWNED_FULLSCREEN":
            return state=="FULL"
        if mode=="ENGINE_SWITCH_MPV":
            require(state=="FULL" and engine=="EXO","wrong MPV switch owner")
            now+=.5
            if fault!="NO_MEDIA":
                journal.start_media(content,now)
                if fault!="GET_WITHOUT_BODY":
                    journal.complete(content,now)
            playing_update=playback.updated if fault=="STALE_CLOCK" else playback.updated+500
            playback=timed(0 if fault=="REWIND" else playback.position+500,playing_update,
                           pid=2277 if fault=="WRONG_SESSION" else 2244)
            engine="MPV"
        elif mode=="ENGINE_CHECK_MPV":
            require(engine=="MPV","wrong MPV readback")
            if fault=="NO_MPV_READBACK":
                return False
        elif mode=="ENGINE_SWITCH_EXO":
            require(state=="FULL" and engine=="MPV" and playback.status=="PAUSED","wrong EXO switch owner")
            if fault=="EXO_KEY_REFUSED":
                return Refused("ENGINE_APPLY_KEY_REFUSED")
            now+=.5
            journal.complete(content,now)
            playback=timed(playback.position,playback.updated+500,"PLAYING" if fault=="LOST_PAUSE" else "PAUSED")
            engine="MPV" if fault=="WRONG_AFTER_REOBSERVE" else "EXO"
            if fault=="EXO_PICKER_REMAINS":state="PICKER"
            if fault=="EXO_WRONG_WINDOW":state="REPLACED"
            if fault in ("EXO_DELAYED_RETURN","EXO_PICKER_REMAINS","EXO_WRONG_WINDOW","WRONG_AFTER_REOBSERVE"):
                return Refused("ENGINE_RETURN_UNWITNESSED")
        elif mode=="ENGINE_CHECK_EXO":
            if engine!="EXO":return Refused("ENGINE_CURRENT_CHIP_UNWITNESSED")
        return True
    def detail_key(name):
        nonlocal state,now
        require(name=="DPAD_CENTER","fixture wrong detail key")
        if state=="INTRO":
            now+=.1
            journal.complete(content,now)
            state="DETAIL"
        elif state=="DETAIL":
            state="FULL"
        else:
            raise AssertionError(state)
    def tv_key(_tv,name,reason):
        nonlocal playback,now
        require(name=="DPAD_CENTER" and state=="FULL","fixture wrong fullscreen key")
        now+=.5
        if playback.status=="PLAYING":
            playback=timed(playback.position+500,playback.updated+500,"PAUSED")
        else:
            playback=timed(playback.position+300,playback.updated+500)
    def shell(*args,timeout):
        assert args==("dumpsys","media_session")
        return playback
    def episode_from(raw,_label,_proof,*,paused=False):
        return raw if raw.status==("PAUSED" if paused else "PLAYING") else None
    def exit_player(*_):
        nonlocal playback
        if fault!="SESSION_LEAK":
            playback=replace(playback,status="SESSION_MISSING",active=None)
    tv={"require":require,"wait":wait,"shell":shell,"Stop":Stop,"exit_player":exit_player}
    proof={**P,"parse":lambda x,_:x,"publication_pair":lambda a,b,_,**_kw: "POSITION_ADVANCED" if b.position-a.position>=200 else "POSITION_NOT_CONFIRMED"}
    catalog={**v,"time":SimpleNamespace(monotonic=lambda:now),"catalog_server":server,
             "show_catalog":lambda *_:Owner(),"direct_detail":lambda *_:(lambda:True,detail_key),
             "prime_detail":lambda *_:None,"choose_dpad":lambda *_:None,"advance_episode":lambda w,x,y,z,gate:require(gate(),"fixture old body"),
             "dpad_key":tv_key,"observed_episode":episode_from}
    try:
        e["run"](tv,catalog,proof,b"",b"",controls,events.append,note=notes.append,return_witness=return_witness)
        return "VERIFIED",calls,events,notes
    except Stop as error:
        return str(error),calls,events,notes

for issue,expected in (
    ("","VERIFIED"),
    ("NO_MEDIA","VERIFIED"),
    ("GET_WITHOUT_BODY","VERIFIED"),
    ("REWIND","TV_ENGINE_PLAY_POSITION_REWOUND"),
    ("STALE_CLOCK","TV_ENGINE_POST_SWITCH_CLOCK_UNWITNESSED"),
    ("WRONG_SESSION","TV_ENGINE_SESSION_OWNER_CHANGED"),
    ("NO_MPV_READBACK","TV_ENGINE_REMOTE_ENGINE_CHECK_MPV_UNWITNESSED"),
    ("LOST_PAUSE","TV_ENGINE_PAUSE_LOST"),
    ("SESSION_LEAK","TV_ENGINE_SESSION_NOT_RELEASED"),
    ("EXO_DELAYED_RETURN","VERIFIED"),
    ("EXO_PICKER_REMAINS","TV_ENGINE_REMOTE_ENGINE_SWITCH_EXO_UNWITNESSED"),
    ("EXO_WRONG_WINDOW","TV_ENGINE_SCREEN_REPLACED"),
    ("EXO_KEY_REFUSED","TV_ENGINE_REMOTE_ENGINE_SWITCH_EXO_UNWITNESSED"),
    ("WRONG_AFTER_REOBSERVE","TV_ENGINE_REMOTE_ENGINE_CHECK_EXO_UNWITNESSED"),
):
    actual,calls,events,notes=rehearse(issue)
    assert actual==expected,(issue,actual,calls,events)
    assert calls.count("ENGINE_SWITCH_MPV")<=1 and calls.count("ENGINE_SWITCH_EXO")<=1
    if issue=="NO_MEDIA":
        assert "MPV_NO_NEW_HTTP_GET" in notes and "MPV_ACTIVE_ENGINE_READBACK" in events
    if issue=="GET_WITHOUT_BODY":
        assert "MPV_NEW_GET_WITHOUT_COMPLETE_BODY" in notes and "MPV_ACTIVE_ENGINE_READBACK" in events
    if issue=="EXO_DELAYED_RETURN":
        assert "EXO_RETURN_SAME_OWNER_REOBSERVED" in notes
        i=calls.index("ENGINE_SWITCH_EXO")
        assert calls[i+1:i+3]==["OWNED_FULLSCREEN","ENGINE_CHECK_EXO"]
    if issue in ("EXO_PICKER_REMAINS","EXO_WRONG_WINDOW","EXO_KEY_REFUSED","WRONG_AFTER_REOBSERVE"):
        assert "MPV_TO_EXO_ACTUAL_SELECTION_AND_SAME_PAUSED_POSITION" not in events
        i=calls.index("ENGINE_SWITCH_EXO")
        if issue in ("EXO_WRONG_WINDOW","EXO_KEY_REFUSED"):
            assert calls[i+1:]==[]
    if actual=="VERIFIED":
        for mark in ("EXO_TO_MPV_ACTUAL_SELECTION_AND_SAME_PLAYING_POSITION",
                     "MPV_TO_EXO_ACTUAL_SELECTION_AND_SAME_PAUSED_POSITION",
                     "EXO_RESUMED_SAME_EPISODE_AND_CLOCK_ADVANCED"):
            assert mark in events,(mark,events)
print("TV_ENGINE_ORCHESTRATION 14/14 active/paused two-direction replay with failures separated")
