"""Narrow stock TV proof adapter: external runner supplies verified ordinary UI operations."""
from collections import deque
from dataclasses import dataclass
from types import SimpleNamespace
import re, math

LABEL="Atlas Episode One"
STEPS=("PRIMARY_EXACT_BODY_AND_PICTURE","ALTERNATE_SAME_EPISODE_AND_PICTURE",
       "UNAVAILABLE_TO_RESERVE_WITHOUT_SECOND_KEY","NORMAL_RELEASE_AND_SCOPED_CLEANUP")
WIRE=re.compile(r"V04_LINE_PICTURE_PRIVATE;([0-2]);([01]);([1-9][0-9]{0,12});([1-9][0-9]{0,12})\Z")
CASE="V04_TV_VOD_LINE_FALLBACK"
TAIL_CASE="V04_TV_VOD_LINE_TAIL"
TAIL_STEPS=STEPS[1:]

class Stop(ValueError):pass
def require(cond,label):
    if not cond:raise Stop(label)

@dataclass(frozen=True)
class Owner:
    pid:int
    activity:str
    window:str
    package:str

@dataclass(frozen=True)
class Clock:
    owner:Owner
    title:str
    session:str
    published:int
    observed:int
    media:int
    speed:float
    playing:bool

@dataclass(frozen=True)
class Picture:
    line:int
    phase:int
    start:int
    end:int

@dataclass(frozen=True)
class Flag:
    owner:Owner
    selected:int
    focus:int

def parse_packet(s):
    if type(s) is not str or len(s)>100 or not s.isascii():return None
    found=WIRE.fullmatch(s)
    if found is None:return None
    result=Picture(*map(int,found.groups()))
    return result if 0<result.end-result.start<=900 else None

def sample(s, owner):
    return (type(s) is Clock and s.owner==owner and s.title==LABEL and bool(s.session)
            and s.speed==1. and s.playing is True
            and 0<s.published<=s.observed and 0<=s.observed-s.published<=1800 and 0<=s.media<71800)

def interpolation(before, pic, after, owner, line):
    if (not sample(before,owner) or not sample(after,owner) or type(pic) is not Picture or
        pic.line!=line or pic.phase not in (0,1) or before.session!=after.session):
        return False
    if not before.observed<=pic.start<pic.end<=after.published<=after.observed:return False
    if not 0<after.published-before.published<=7200 or after.observed-pic.end>4200:return False
    gap=after.published-before.published
    if after.media<=before.media or abs(after.media-before.media-gap)>260:return False
    low=min(x.media+(pic.start-x.published) for x in (before,after))
    high=max(x.media+(pic.end-x.published) for x in (before,after))
    return (0<=low<=high<71800 and low//6000==high//6000 and low//6000%2==pic.phase
            and 380<=low%6000 and high%6000<=5620)

def show_picture(io,owner,line,deadline):
    # The stock driver must supply MediaSession and guest uptime separately
    # from the photo helper; only the trusted product time can label the photo.
    accepted=[];pending=deque(maxlen=16)
    stop=min(deadline,io.now()+31)
    for _ in range(64):
        if io.now()+1.2>=stop:break
        require(io.owner()==owner and io.full(), "V04_FRAME_OWNER_OR_VIEW")
        raw=io.clock()
        if sample(raw,owner):
            for before,pic in tuple(pending):
                if not interpolation(before,pic,raw,owner,line):continue
                if not accepted or (pic.phase!=accepted[-1][0].phase and pic.start>accepted[-1][0].end and
                        raw.published>accepted[-1][1].published and before.session==accepted[-1][1].session):
                    accepted.append((pic,raw))
                    if len(accepted)==2:
                        return io.now()<stop and io.owner()==owner and io.full()
        if sample(raw,owner):
            pic=parse_packet(io.photo())
            if pic is not None and pic.line==line and raw.observed<=pic.start<pic.end:
                pending.append((raw,pic))
        io.pause(.29)
    return False

def stable_flag(io, owner, selected):
    one=io.flag()
    require(type(one) is Flag and one.owner==owner and one.selected==selected and one.focus==selected
            and io.flag()==one and io.owner()==owner, "V04_FLAG_SELECTION_OR_OWNER")
    return one

def selected_flag(io, owner, selected):
    one=io.flag()
    return type(one) is Flag and one.owner==owner and one.selected==selected and io.flag()==one and io.owner()==owner


def trial(io, journal, paths, report, *, deadline, tail=False, note=lambda _:None):
    require(type(tail) is bool and callable(note) and type(deadline) is float and math.isfinite(deadline) and io.now()+540<=deadline<=io.now()+1120 and
            io.isolated() is True and io.signed_identity() is True, "V04_SCOPE_OR_CAPACITY")
    require(type(paths) is tuple and len(paths)==4 and len(set(paths))==4, "V04_MEDIA_SCOPE")
    # The standard stock navigation is closed over a single verified VideoActivity
    # window. IDs are not emitted. No direction sends without witnessed focus.
    arm_a, arm_b, arm_fail, arm_reserve=paths
    journal.arm(arm_a)
    owner=io.open_catalog()
    require(type(owner) is Owner and owner.pid>0 and owner.activity=="VideoActivity" and
            owner.package=="com.fongmi.android.tv" and owner.window and io.owner()==owner,"V04_CATALOG_OWNER")
    io.wait(lambda:journal.covered(arm_a) and sample(io.clock(),owner),20.,"V04_PRIMARY_BODY_PENDING")
    def enter():
        # io enters fullscreen via the normal focused episode, and must
        # demonstrate the real owned visible surface/engine on its own.
        io.require_key_scope(owner,LABEL)
        require(io.full_episode(owner,LABEL) is True and io.engine(owner)=="EXO","V04_FULL_EPISODE_OR_ENGINE")
    def view(line):
        enter()
        require(show_picture(io,owner,line,min(deadline-80.,io.now()+35.)), "V04_REAL_PICTURES_OR_CLOCK")
    def detail_after_full(expected):
        require(io.normal_back_to_detail(owner) is True and io.owner()==owner,"V04_RETURN_TO_DETAIL")
        require(io.focus_current_flag(owner,expected) is True,"V04_FLAG_NAVIGATION_UNWITNESSED")
        stable_flag(io,owner,expected)
    if tail:
        # A new install must actually start on the same primary route. This is
        # an unscored safety gate; do not capture or re-award the earlier image.
        enter()
        prior=None
        def advancing_primary():
            nonlocal prior
            if not journal.covered(arm_a) or not io.full():return False
            obs=io.clock()
            if not sample(obs,owner):return False
            if prior is None:
                prior=obs
                return False
            require(obs.session==prior.session,"V04_TAIL_PRIMARY_SESSION_CHANGED")
            delta=obs.published-prior.published
            progress=obs.media-prior.media
            return 0<delta<=7200 and progress>0 and abs(progress-delta)<=500
        io.wait(advancing_primary,16.,"V04_TAIL_PRIMARY_ACTIVITY_UNWITNESSED")
        require(io.now()<deadline-80.,"V04_ACTIVE_DEADLINE")
        note("V04_TAIL_PRIMARY_SETUP_UNSCORED")
    else:
        view(0);require(io.now()<deadline-80.,"V04_ACTIVE_DEADLINE")
        report(STEPS[0])
    detail_after_full(0)
    journal.arm(arm_b)
    require(stable_flag(io,owner,0)==io.flag() and io.key_right(owner) is True, "V04_ALTERNATE_KEY")
    io.wait(lambda:journal.covered(arm_b) and sample(io.clock(),owner),20.,"V04_ALTERNATE_BODY_PENDING")
    io.wait(lambda:selected_flag(io,owner,1),5.,"V04_ALTERNATE_SELECTED")
    view(1);require(io.now()<deadline-80.,"V04_ACTIVE_DEADLINE")
    report(STEPS[1])
    detail_after_full(1)
    journal.arm(arm_fail)
    require(stable_flag(io,owner,1)==io.flag() and io.key_right(owner) is True, "V04_UNAVAILABLE_KEY")
    # There is no second key, blind select, or "Back and try another provider".
    io.wait(lambda:journal.fallback() and sample(io.clock(),owner),30.,"V04_RESERVE_BODY_OR_ERROR_UNWITNESSED")
    io.wait(lambda:journal.covered(arm_reserve) and selected_flag(io,owner,3),5.,"V04_RESERVE_SELECTED")
    view(2);require(io.now()<deadline-80.,"V04_ACTIVE_DEADLINE")
    report(STEPS[2])
    require(io.normal_release(owner) is True and io.now()<deadline-40.,"V04_RELEASE_UNWITNESSED")
    # Caller emits final scope only after verified reverse, AVD package cleanup.
    return STEPS[3]
