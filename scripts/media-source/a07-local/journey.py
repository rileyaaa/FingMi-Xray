"""Normal TV Settings → live-source FileActivity → local MP4 → ordinary Back."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from types import FunctionType
import re
import runpy
import tempfile
import time

HERE=Path(__file__).resolve().parent
F=runpy.run_path(str(HERE/"fixture.py"))
PKG="com.fongmi.android.tv"
SERVICE=PKG+"/.service.PlaybackService"
PID=re.compile(r"[1-9][0-9]{0,9}\Z")
STEPS=("A07_LOCAL_PICKED_SOURCE","A07_LOCAL_RENDERED_AND_ADVANCED",
       "A07_LOCAL_EXITED_AND_CLEANED")
EARLY="A07_LOCAL_GRID_EARLY"
LATE="A07_LOCAL_GRID_LATE"
TITLE=F["TITLE"]
DURATION=F["DURATION"]*1000
BOUND=F["BOUND"]*1000


def need(ok,what):
    F["reject"](ok,what)


def session_valid(x,pid,arm,now):
    return (x.title=="TITLE_MATCH" and x.status=="PLAYING" and x.active is True and
            type(x.owner) is tuple and len(x.owner)==3 and x.owner[0]==int(pid)
            and x.owner[2]==0 and bool(x.record_tag) and x.speed==1.0 and
            type(x.updated) is int and arm<=x.updated<=now and now-x.updated<=6500 and
            type(x.position) is int and 0<=x.position<DURATION)


def same_session(a,b):
    return a.owner==b.owner and a.record_tag==b.record_tag


def projection_in_window(a, before, after, phase):
    # Only use a shutter bracket demonstrably within one of the known phases,
    # accounting for publication jitter. Never count a phase across its edge.
    if not a.updated<=before<=after or after-before>6500:
        return False
    low=a.position+before-a.updated
    high=a.position+after-a.updated
    start,stop=(0,BOUND) if phase==EARLY else (BOUND,DURATION)
    return start+1000<=low<=high<stop-1000


def guest_ms(bound):
    raw=bound.sh("cat","/proc/uptime",timeout=3)
    m=re.fullmatch(r"([0-9]{1,10})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}",raw)
    need(m is not None,"GUEST_CLOCK_UNWITNESSED")
    return int(m[1])*1000+int(m[2])*10


def absent(bound,path):
    for mode in ("-e","-L"):
        out=bound.sh("test",mode,path,timeout=3,check=False)
        if out.returncode!=1 or out.stdout.strip():return False
    return True


@contextmanager
def shelf(active, cleanup, nonce, movie, movie_hash, enable_cleanup):
    directory,listing,media,relative,body=F["fixture_paths"](nonce)
    need(movie_hash==sha256(movie.read_bytes()).hexdigest(),"HOST_MOVIE_DIGEST")
    need(absent(active,directory),"DIRECTORY_NOT_FRESH")
    owned=False
    try:
        ack=active.sh("mkdir",directory,check=False,timeout=5)
        owned=ack.returncode==0 and not ack.stdout.strip()
        need(owned,"DIRECTORY_NOT_CREATED")
        list_file=movie.with_name(F["LEAVES"][0])
        list_file.write_bytes(body)
        pins=((listing,sha256(body).hexdigest()),(media,movie_hash))
        for (path,digest),source in zip(pins,(list_file,movie)):
            need(absent(active,path),"FILE_NOT_FRESH")
            active.adb("push",str(source),path,timeout=20)
            need(F["match_hash"](active.sh("sha256sum",path,timeout=8),path,digest),"GUEST_BYTES_UNWITNESSED")
        yield directory,listing,media,relative,pins
    finally:
        if owned:
            enable_cleanup()
            # Never recurse and never erase arbitrary entries. Exclusive new
            # directory plus two fixed leaves in disposable emulated storage.
            link=cleanup.sh("test","-L",directory,check=False,timeout=3)
            need(link.returncode==1 and not link.stdout.strip(),"CLEANUP_OWNER_CHANGED")
            for path in (listing,media):
                link=cleanup.sh("test","-L",path,check=False,timeout=3)
                need(link.returncode==1 and not link.stdout.strip(),"CLEANUP_OWNER_CHANGED")
                cleanup.sh("rm","-f",path,timeout=4)
                need(absent(cleanup,path),"CLEANUP_FILE_REMAINS")
            cleanup.sh("rmdir",directory,timeout=4)
            need(absent(cleanup,directory),"CLEANUP_DIRECTORY_REMAINS")


def choose(s,storage,location,*,existing_grant=False,recovery_selector=None):
    directory,listing,_,relative,_=location
    rid,name=storage["rid"],storage["name"]
    s.home_settings()
    s.editor()
    owner=s.editor_view()
    need(owner is not None and s.owns(PKG,"SettingActivity")==owner[0],"EDITOR_OWNER_UNWITNESSED")
    s.choose(lambda x:rid(x,"choose"),"SettingActivity",anchor=owner[0])
    target=s.wait(lambda:s.owns(storage["SYS"]) or s.owns(PKG,"FileActivity"),"PICKER_NOT_WITNESSED",22)
    # One visible per-app settings operation, only if the stock picker
    # requests it. No privileged write, pregrant, or package mutation.
    if existing_grant:
        need(target[1]==PKG and target[2].endswith(".FileActivity"),"SAME_OWNED_PERMISSION_NOT_WITNESSED")
    else:
        need(target[1]==storage["SYS"],"NORMAL_PERMISSION_SCREEN_NOT_WITNESSED")
        s.permit(True)
    picker=s.screen("FileActivity")
    s.click(lambda n:rid(n,"name") and name(n)==directory.rsplit("/",1)[1],
            cls="FileActivity",step="DIR",anchor=picker)
    if recovery_selector is None:
        s.click(lambda n:rid(n,"name") and name(n)==listing.rsplit("/",1)[1],
                cls="FileActivity",step="SOURCE_FILE",anchor=picker)
    else:
        need(existing_grant is True and callable(recovery_selector),"SCOPED_RECOVERY_SELECTOR")
        recovery_selector(s,storage,picker,listing)
    s.selected(relative,lambda:True)
    s.back_to_home()
    return s.screen("HomeActivity")


def watch(s,active,observers,location,home,pid,phase,deadline,clock,*,short_recovery=False):
    need(type(short_recovery) is bool,"RECOVERY_SCOPE")
    controls,parse,absent_session,service=observers
    *_,pins=location
    arm=[]
    def launch():
        need(not arm and s.owns(PKG,"HomeActivity")==home,"LIVE_ENTRY_OWNER")
        need(absent_session(active.sh("dumpsys","media_session",timeout=5),0),"LIVE_ENTRY_PREEXISTING_SESSION")
        arm.append(guest_ms(active))
    s.home_function("live",launch)
    need(len(arm)==1,"LIVE_ENTRY_NOT_ARMED")
    live=s.screen("LiveActivity")
    need(live!=home and live[1]==PKG,"LIVE_ENTRY_WRONG_VIEW")

    def owns(where,cls):
        return (s.owns(PKG,cls)==where and active.sh("pidof",PKG,timeout=4)==pid and
                s.owns(PKG,cls)==where)
    def owner():
        need(owns(live,"LiveActivity"),"PLAYER_OWNER_CHANGED")
    def sample():
        owner()
        read=parse(active.sh("dumpsys","media_session",timeout=5),TITLE)
        now=guest_ms(active)
        owner()
        return read if session_valid(read,pid,arm[0],now) else None
    def optical(expected, prior=None):
        q=sample()
        if q is None:return None
        if prior is not None and (not same_session(prior,q) or q.updated<=prior.updated or
                                  q.position-prior.position<1000):return None
        start=guest_ms(active)
        if not projection_in_window(q,start,start,expected):return None
        ok=controls(expected,timeout=8)
        end=guest_ms(active)
        owner()
        return q if (ok is True and projection_in_window(q,start,end,expected)) else None

    early=active.wait(lambda:optical(EARLY),"A07_LOCAL_EARLY_FRAME_UNWITNESSED",43)
    if short_recovery:
        # Recovery is a different test: a new fresh frame plus two distinct,
        # plausible same-clock PLAYING publications, not a duplicate phase scan.
        def advanced():
            b=sample()
            if b is None or not same_session(early,b):return None
            aging=b.updated-early.updated
            delta=b.position-early.position
            return (350<=aging<=6400 and 250<=delta<=aging+1000 and abs(aging-delta)<=1800)
        active.wait(advanced,"A07_LOCAL_RECOVERY_NOT_ADVANCING",18)
    else:
        active.wait(lambda:optical(LATE,early),"A07_LOCAL_LATE_FRAME_UNWITNESSED",64)
    for path,digest in pins:
        need(F["match_hash"](active.sh("sha256sum",path,timeout=8),path,digest),"PLAYED_FILE_CHANGED")
    phase(STEPS[1])
    owner()
    need(bool(controls("LG_PLAYER",timeout=8)),"EXIT_FULLSCREEN_UNWITNESSED")
    owner()
    s.key(live,"BACK")
    need(s.screen("HomeActivity")==home,"EXIT_HOME_OWNER")
    first=None
    def released():
        nonlocal first
        if not owns(home,"HomeActivity"):return None
        if not absent_session(active.sh("dumpsys","media_session",timeout=5),0) or service(
            active.sh("dumpsys","activity","services",SERVICE,timeout=5))!="RELEASED" or not owns(home,"HomeActivity"):
            first=None;return None
        now=clock()
        if first is None or now-first>7:
            first=now
            return None
        return .30<=now-first<=7
    active.wait(released,"A07_LOCAL_RELEASE_NOT_WITNESSED",27)
    need(clock()<deadline,"DEADLINE")
    return True


def scoped_parse(proof):
    original=proof["parse"]
    return FunctionType(original.__code__,{**original.__globals__,"LABELS":{TITLE}},
                        original.__name__)
