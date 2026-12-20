"""P06 bounded journey after an independently attested normal stock VOD launch.

No installation/signing or direct device call. The caller supplies verified,
isolated guest operations and must uninstall its own trial apps in finally.
"""
from dataclasses import dataclass
from pathlib import Path
import math
import re
import runpy

F=runpy.run_path(str(Path(__file__).with_name('focus_evidence.py')))
SHOT=runpy.run_path(str(Path(__file__).with_name('snapshot.py')))
APP=F['PKG']; PULSE=F['PULSE']; PHASE='P06_TRANSIENT_PAUSE_SAME_TITLE_RESUME_RELEASE'
PIN=re.compile(r'[0-9a-f]{64}')

@dataclass(frozen=True)
class Stock:
    abi:str
    sdk:int
    stock_sha256:str
    helper_sha256:str
    owned_loopback:bool
    disposable:bool
    exact_media_fetched:bool
    app_uid:int
    probe_uid:int


def need(value,reason):
    if not value:raise ValueError(reason)


def valid(scope):
    return (type(scope) is Stock and type(scope.sdk) is int and scope.sdk==30 and scope.abi=='arm64-v8a'
       and all(type(x) is str and PIN.fullmatch(x) for x in (scope.stock_sha256,scope.helper_sha256))
       and scope.stock_sha256!=scope.helper_sha256 and scope.owned_loopback is True and scope.disposable is True
       and scope.exact_media_fetched is True and type(scope.app_uid) is int and type(scope.probe_uid) is int
       and 10000<=min(scope.app_uid,scope.probe_uid)<max(scope.app_uid,scope.probe_uid)<=19999)


def run(scope,*,deadline,clock,wait,snapshot,pulse,exit_normally,audio,emit,diagnose=lambda _:None):
    """Use normal focus once: PLAYING pair, paused by focus, same-position regain, Back.

    snapshot reads app window before+after public stack/MediaSession read and
    returns (window,pid,audio_text,session_text) on owned window only. pulse
    context launches self-target instrumentation once (one ordinary request);
    its ticket.done(timeout) returns exactly True only after normal abandon,
    and context exit always retires the owned helper operation. Normal Back
    and exact last MediaSession/service teardown are provided by the stock
    fixture, not inferred from a focus-only signal. wait is the normal bounded
    device waiter; observation only, never an additional action or focus request.
    """
    need(valid(scope) and type(deadline) is float and math.isfinite(deadline),'P06_SCOPE_REFUSED')
    need(all(callable(v) for v in (clock,wait,snapshot,pulse,exit_normally,audio,emit,diagnose)),'P06_ADAPTER_REFUSED')
    if deadline-clock()<64.:return False
    cutoff=deadline-26.
    def bounded(limit,end=cutoff):
        left=end-clock()
        need(left>.75,'P06_BOUNDED_READ_REFUSED')
        return min(limit,left-.25)
    def read(end,note):
        got=snapshot(timeout=bounded(3.,end));now=clock()
        if now>=end:
            note('P06_SNAPSHOT_LATE');return None
        if type(got) is not tuple or len(got)!=4:
            note(got if type(got) is str and got in SHOT['REFUSED'] else 'P06_SNAPSHOT_PACKET_UNWITNESSED')
            return None
        observed=F['read'](now,*got,scope.app_uid,scope.probe_uid)
        if observed is None:note('P06_BASELINE_OWNED_SESSION_UNWITNESSED')
        return observed
    def discard(_):pass
    def pair(code,limit,criterion,state,*,baseline=False):
        stop=min(cutoff,clock()+limit)
        prior=None
        def check():
            nonlocal prior
            if clock()>=stop-.75:return None
            note=diagnose if baseline else discard
            got=read(stop,note)
            if got is None or not criterion(got):
                if got is not None:
                    note('P06_BASELINE_FOCUS_STACK_UNWITNESSED' if got.stack is None
                         else 'P06_BASELINE_FOCUS_NOT_OWN_STOCK')
                prior=None;return None
            last=prior
            if last is None or got.at-last.at>4. or got.media.updated<last.media.updated:
                prior=got;return None
            if state=='PLAYING':
                pos=F['MEDIA']['publication_pair'](last.media,got.media,got.at-last.at)
                if pos=='POSITION_ADVANCED':return last,got
                note('P06_BASELINE_PUBLICATION_STALE' if pos=='POSITION_PUBLICATION_STALE'
                     else 'P06_BASELINE_NOT_PLAYING' if pos=='PLAYING_PAIR_ABSENT'
                     else 'P06_BASELINE_POSITION_PAIR_UNWITNESSED')
            elif .25<=got.at-last.at and 0<=got.media.position-last.media.position<=400:
                return last,got
            return None
        return wait(check,code,bounded(limit,stop))
    def home_focus(s):
        return s.stack is not None and len(s.stack)==1 and s.stack[0].package==APP and s.stack[0].gain=='GAIN' and s.stack[0].loss=='none'
    before=pair('P06_FIRST_STOCK_PLAYING_UNWITNESSED',7.,home_focus,'PLAYING',baseline=True)
    original=before[0]
    def owns(s):
        return (s.pid==original.pid and s.window==original.window and s.media.owner==original.media.owner
                and s.media.record_tag==original.media.record_tag and s.stack and
                s.stack[0].owner()==original.stack[0].owner())
    guard=read(cutoff,discard)
    need(guard is not None and owns(guard) and home_focus(guard) and guard.media.status=='PLAYING',
         'P06_BEFORE_PULSE_OWNER_CHANGED')
    arm=clock()
    need(cutoff-arm>=26.,'P06_PULSE_GUEST_BUDGET')
    with pulse(timeout=bounded(16.)) as ticket:
        during=pair('P06_PUBLIC_TRANSIENT_PAUSE_UNWITNESSED',8.,lambda s:
            owns(s) and s.media.status=='PAUSED' and s.media.updated>before[-1].media.updated and
            len(s.stack)==2 and s.stack[0].loss=='LOSS_TRANSIENT' and s.stack[1].package==PULSE and
            s.stack[1].gain=='GAIN_TRANSIENT' and s.stack[1].loss=='none','PAUSED')
        need(ticket.done(timeout=bounded(13.,min(cutoff,arm+16.))) is True,'P06_HELPER_ABANDON_UNWITNESSED')
        rel=clock()
    after=pair('P06_SAME_TITLE_REGAIN_UNWITNESSED',7.,lambda s: owns(s) and home_focus(s) and s.media.updated>during[-1].media.updated,'PLAYING')
    last=read(cutoff,discard)
    need(last is not None and owns(last) and home_focus(last),'P06_AFTER_PULSE_OWNER_CHANGED')
    # Check the exact full transition before sending the one ordinary Back.
    # This private sentinel is observed independently after normal exit below.
    arguments=dict(arm=arm,rel=rel,attempt_end=cutoff,app_uid=scope.app_uid,probe_uid=scope.probe_uid,
                   before=before,transient=during,after=after,helper_ended=True)
    check=F['before_after'](**arguments,finished_audio='',proper_exit=False)
    need(check=='P06_FOCUS_OR_SESSION_RELEASE_UNPROVEN',check)
    closed=exit_normally((last.window,last.pid),timeout=bounded(22.,deadline))
    ended=audio(timeout=bounded(3.,deadline))
    final=F['before_after'](**arguments,finished_audio=ended,proper_exit=closed)
    need(final==PHASE and clock()<deadline,final if final!=PHASE else 'P06_EXIT_DEADLINE')
    emit(final)
    return True
