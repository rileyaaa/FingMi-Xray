"""Private exit-tail adapter for ordinary synthetic TV playback; not yet CI wired."""
from pathlib import Path
from types import SimpleNamespace
import runpy,time
W=runpy.run_path(str(Path(__file__).resolve().with_name("exit_witness.py")))
Surface,Playback,finish,NotWitnessed,ONLY_PHASE=(
    W[name] for name in ("Surface","Playback","finish","NotWitnessed","ONLY_PHASE"))

PACKAGE="com.fongmi.android.tv"
COMPONENT=PACKAGE+"/.service.PlaybackService"
HELPER="org.fingmi593.wholeproof/.WholeProof"
MODE="PV_MODE_EXIT_SEED"
WIRE=("INSTRUMENTATION_STATUS: probe=P05_EXIT_FOCUS_SEEDED_UNSCORED",
      "INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED",
      "INSTRUMENTATION_CODE: -1")
TITLE,EPISODE=W["FIXTURE_TITLE"],W["FIXTURE_EPISODE"]

def bounded(op,now,until):
    def call(*args,timeout=4,**kw):
        left=until-now()
        if left<.15:raise NotWitnessed("P05_EXIT_STOCK_COMMAND_DEADLINE")
        return op(*args, timeout=min(left,timeout),**kw)
    return call

def owned_exit(tv,vod,release,controls,io,anchor,*,clock=time.monotonic,sleep=time.sleep):
    """Invoke only after stock H.264 full-body/real EXO/own session setup passed."""
    end=min(io.deadline,clock()+58)
    sh=bounded(tv["shell"],clock,end)
    control=bounded(controls,clock,end)
    pid=io.pid
    if (end-clock()<43 or type(pid) is not int or pid<1 or vod["SHOW"]!=TITLE
            or tuple(vod["EPISODES"][1:2])!=(EPISODE,)):
        raise NotWitnessed("P05_EXIT_SEED_TIME_OR_IDENTITY_NOT_RUN")
    if anchor is None or anchor.owner is None or anchor.owner[0]!=pid or anchor.title!="TITLE_MATCH" or not anchor.record_tag:
        raise NotWitnessed("P05_EXIT_SEED_IDENTITY_UNWITNESSED")

    def owner():
        if sh("pidof",PACKAGE,timeout=2)!=str(pid):
            raise NotWitnessed("P05_EXIT_APP_PID_UNWITNESSED")
    def read_window():
        raw=sh("dumpsys","window",timeout=3)
        lines=[l for l in raw.splitlines() if l.lstrip().startswith("mCurrentFocus=")]
        if len(lines)!=1:return None
        hits=[]
        for k in ("VideoActivity","HomeActivity","VodActivity"):
            m=vod["CATALOG_WINDOWS"][k].fullmatch(lines[0])
            if m is not None:hits.append((k,m[1]))
        if len(hits)!=1:return None
        return hits[0]
    owner()
    initial=read_window()
    if initial is None or initial[0]!="VideoActivity":
        raise NotWitnessed("P05_EXIT_INITIAL_VIDEO_WINDOW_UNWITNESSED")
    if not control("OWNED_FULLSCREEN",timeout=4):
        raise NotWitnessed("P05_EXIT_INITIAL_FULL_SCREEN_UNWITNESSED")
    captured=sh("am","instrument","-w","-r","-e","mode",MODE,HELPER,timeout=10,check=False)
    if (getattr(captured,"returncode",None)!=0 or not isinstance(captured.stdout,str)
        or len(captured.stdout)>750 or tuple(l.strip() for l in captured.stdout.splitlines() if l.strip())!=WIRE):
        raise NotWitnessed("P05_EXIT_ORIGINAL_SCALE_FOCUS_SEED_UNWITNESSED")
    owner()
    if read_window()!=initial or end-clock()<35:
        raise NotWitnessed("P05_EXIT_POST_SEED_WINDOW_OR_TIME_UNWITNESSED")

    number=0
    selected=Surface(pid,initial[1],"VideoActivity","OWNED_FULLSCREEN",EPISODE)
    def surface():
        owner()
        what=read_window()
        if what is None:return None
        activity,token=what
        if activity in ("HomeActivity","VodActivity"):
            current=Surface(pid,token,activity,"OWNED_CATALOG")
        elif what!=initial:
            raise NotWitnessed("P05_EXIT_VIDEO_OWNER_CHANGED")
        elif number==0:
            actual=control("OWNED_FULLSCREEN",timeout=4)
            current=selected if actual else None
        elif number==1:
            actual=control("VOD_DETAIL",timeout=5)
            detail=getattr(actual,"detail",None) if actual else None
            current=(Surface(pid,token,activity,"OWNED_DETAIL",EPISODE)
                     if detail and EPISODE in detail.order else None)
        else:
            current=Surface(pid,token,activity,"OWNED_DETAIL",EPISODE)
        # An entry snapshot is usable only with a live same-PID window on BOTH sides.
        owner()
        return current if read_window()==what else None
    def playback():
        snap=io.sample()
        if (snap is None or snap.owner!=anchor.owner or snap.title!="TITLE_MATCH"
            or snap.record_tag!=anchor.record_tag or snap.status!="PLAYING" or snap.speed!=1.
            or snap.active is not True):
            return None
        return Playback(pid,snap.record_tag,EPISODE,"EXO",True,snap.updated,snap.position)
    def back():
        nonlocal number
        result=sh("input","dpad","keyevent","KEYCODE_BACK",timeout=5,check=False)
        if result.returncode!=0 or result.stdout.strip():return False
        number+=1
        return True
    def no_session():
        return release["complete_stack_absent"](sh("dumpsys","media_session",timeout=3),0)
    def no_service():
        raw=sh("dumpsys","activity","services",COMPONENT,timeout=3)
        return tuple(z.strip() for z in raw.splitlines() if z.strip())==(
                 "ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)")
    drive=SimpleNamespace(now=clock,sleep=sleep,surface=surface,playback=playback,back=back,
                          complete_owned_session_absent=no_session,complete_owned_service_absent=no_service)
    baseline=playback()
    if baseline is None:raise NotWitnessed("P05_EXIT_POST_SEED_SESSION_UNWITNESSED")
    note=finish(drive,selected,baseline,deadline=end)
    if note!=ONLY_PHASE or number!=2:raise NotWitnessed("P05_EXIT_FINISH_NOT_WITNESSED")
    return note
