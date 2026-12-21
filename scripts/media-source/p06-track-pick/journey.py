"""Only the normal synthetic P06 track journey; a host-owned stock APK driver is mandatory."""
from pathlib import Path
from dataclasses import dataclass
import runpy,re

D=Path(__file__).resolve().parent
W=runpy.run_path(str(D/"wire.py"))
CHOICES=("P06_FORMAT_AAC","P06_FORMAT_AC3","P06_FORMAT_EAC3")
READ="P06_FORMAT_PANEL_READ"
TAGS=("AAC","AC3","EAC3")
LABEL="Atlas Series 593"
EPISODE="Atlas Episode Two"
# PlaybackService does not set a session ID. Media3 1.11.1's legacy
# record uses its well-known prefix joined to the default empty ID.
STOCK_SESSION="androidx.media3.session.id."
STEP=(
    "P06_ORIGINAL_AAC_READBACK",
    "P06_AC3_SELECTED_WITH_CLOCK",
    "P06_EAC3_SELECTED_WITH_CLOCK",
    "P06_AAC_RESTORED_WITH_CLOCK",
    "P06_AUDIO_NORMAL_BACK_AND_RELEASE",
)

class Refused(ValueError):pass
@dataclass(frozen=True)
class Owner:
    pid:int
    activity:str
    window:str
    session:str

@dataclass(frozen=True)
class Media:
    owner:Owner
    title:str
    episode:str|None
    engine:str
    playing:bool
    speed:float
    pub:int
    pos:int

def must(val,code):
    if not val:raise Refused(code)

def run(guest,emit,*,asset_time_ms:int,deadline:float,entry="catalogue",note=lambda *_:None):
    """Only a same-run, isolated stock actor may implement guest methods. Emits fixed labels."""
    must(entry in ("catalogue","view-asset"),"P06_AUDIO_ENTRY_IDENTITY")
    wanted=(LABEL,EPISODE) if entry=="catalogue" else ("Atlas593",None)
    tick=guest.now
    must(type(asset_time_ms) is int and asset_time_ms==155000 and tick()+80<=deadline,"P06_AUDIO_START_BUDGET_NOT_RUN")
    anchor=guest.player()
    clean=lambda x:type(x) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",x)
    must(type(anchor) is Owner and type(anchor.pid) is int and anchor.pid>0 and
         clean(anchor.activity) and clean(anchor.window) and type(anchor.session) is str and
         anchor.session==STOCK_SESSION,"P06_AUDIO_VIDEO_OWNER")
    must(guest.exact_synthetic_initial_body(),"P06_AUDIO_ASSET_BODY")
    def alive():
        must(tick()+.13<deadline,"P06_AUDIO_ACTIVE_CUTOFF")
    def media():
        alive()
        x=guest.playback()
        must(type(x) is Media and x.owner==anchor and (x.title,x.episode)==wanted and x.engine=="EXO"
             and x.playing is True and x.speed==1.0 and type(x.pub) is int and x.pub>0 and
             type(x.pos) is int and 0<=x.pos<asset_time_ms,"P06_AUDIO_EPISODE_NOT_ADVANCING")
        return x
    def prove_move(before):
        # Two valid distinct post-selection publications, not elapsed wall time or a cached title.
        edge=min(deadline,tick()+10.0); prior=None
        while tick()<edge:
            w=media()
            if w.pub>before.pub and before.pos-100<=w.pos<=before.pos+w.pub-before.pub+850:
                if prior is None:prior=w
                elif w.pub>prior.pub and 150<=w.pos-prior.pos<=w.pub-prior.pub+750:
                    must(tick()<edge,"P06_AUDIO_POSITION_LATE")
                    return
            guest.sleep(.35)
        raise Refused("P06_AUDIO_NO_NEW_MOTION")
    empty="P06_AUDIO_PANEL_WINDOW_EMPTY"
    rearmed=False
    def state(token,mode,stage):
        alive()
        must(guest.modal_owner()==token,"P06_AUDIO_MODAL_OWNER_CHANGED")
        reply=guest.instrument(mode)
        must(guest.modal_owner()==token or (mode!=READ and guest.modal_owner() is None),
             "P06_AUDIO_MODAL_OWNER_CHANGED")
        try:return W["frame"](reply.stdout,reply.returncode,mode)
        except ValueError as error:
            reason=W["safe_error"](error)
            if entry=="view-asset":note(stage,reason)
            raise Refused(reason) from None
    def pair_read(token,stage):
        one=state(token,READ,stage)
        guest.sleep(.18)
        two=state(token,READ,stage)
        must(type(one) is W["Snapshot"] and one==two,"P06_AUDIO_MODAL_READBACK_UNWITNESSED")
        return two
    def recover_empty(token,error):
        nonlocal rearmed
        # Java emits WINDOW_EMPTY before send(), never for a partial input ACK.
        # Scope a single entirely read-only recovery to VIEW, not catalogue.
        if entry!="view-asset" or rearmed or str(error)!=empty:
            raise error
        rearmed=True
        must(tick()+14<deadline and guest.modal_owner()==token,"P06_AUDIO_EMPTY_RECOVERY_NOT_ADMITTED")
        verified=pair_read(token,"EMPTY_WINDOW_READ_ONLY_RECHECK")
        must(tick()+4<deadline and guest.modal_owner()==token,"P06_AUDIO_EMPTY_RECOVERY_NOT_ADMITTED")
        return verified
    def same_read(token,stage):
        try:return pair_read(token,stage)
        except Refused as error:return recover_empty(token,error)
    def select(token,mode,expected):
        try:return state(token,mode,"BEFORE_SELECTION_KEY")
        except Refused as error:
            verified=recover_empty(token,error)
            must(verified==expected,"P06_AUDIO_EMPTY_RECOVERY_FOCUS_CHANGED")
            # This is the first authorized key; no input was sent on WINDOW_EMPTY.
            # A second refusal, partial ACK, or window change is never reissued.
            note("EMPTY_WINDOW_REARMED","P06_AUDIO_NO_PRIOR_KEY")
            return state(token,mode,"AFTER_EMPTY_REARM_BEFORE_KEY")
    def open():
        alive()
        must(guest.player()==anchor and guest.modal_owner() is None,"P06_AUDIO_UNSAFE_MENU_ENTRY")
        must(guest.open_normal_audio_menu() is True,"P06_AUDIO_MENU_NOT_WITNESSED")
        t=guest.modal_owner()
        must(isinstance(t,tuple) and len(t)==3 and t[:2]==(anchor.pid,anchor.activity) and clean(t[2]),
             "P06_AUDIO_MODAL_OWNER_CHANGED")
        return t
    def close(token):
        alive()
        must(guest.modal_owner()==token and guest.close_normal_audio_menu() is True and guest.modal_owner() is None
             and guest.player()==anchor,"P06_AUDIO_MENU_CLOSE_UNWITNESSED")
    def release_step(label):
        alive()
        emit(label)
    before=media()
    initial=open(); choice=same_read(initial,"INITIAL_AAC_READ")
    # AAC default is expected for the authored fixture; a different auto choice
    # remains unproven, never guessed or falsely credited as a switch.
    must(choice.selected==0,"P06_AUDIO_FIXTURE_BASELINE_NOT_AAC")
    close(initial)
    prove_move(before)
    release_step(STEP[0])
    prior=0
    for target,mark in zip((1,2,0),STEP[1:4]):
        before=media()
        token=open()
        original=same_read(token,"PRESELECT_READ")
        must(original.selected==prior,"P06_AUDIO_PRIOR_SELECTION_CHANGED")
        current=original; activated=False
        for _ in range(3):
            result=select(token,CHOICES[target],current)
            must(type(result) is W["OneKey"],"P06_AUDIO_NO_FRESH_SELECTION_COMMAND")
            if result.key=="CENTER":
                must(current.focused==target and current.selected==prior and guest.modal_owner() is None
                     and guest.player()==anchor,"P06_AUDIO_CENTER_OR_DISMISS_UNWITNESSED")
                reopened=open()
                must(reopened!=token,"P06_AUDIO_REOPEN_STALE_MODAL")
                checked=same_read(reopened,"AFTER_ACTIVATE_READ")
                try:W["after"](current,result,checked,target)
                except ValueError:raise Refused("P06_AUDIO_APPLIED_ROW_UNWITNESSED") from None
                close(reopened)
                activated=True
                break
            must(guest.modal_owner()==token,"P06_AUDIO_PREMATURE_MODAL_DISMISS")
            seen=same_read(token,"AFTER_NAVIGATION_READ")
            expect=current.focused+(-1 if result.key=="UP" else 1)
            must(seen.focused==expect and seen.selected==prior,"P06_AUDIO_DPAD_ONE_CELL_UNWITNESSED")
            current=seen
        must(activated,"P06_AUDIO_EXACT_TARGET_NOT_REACHED")
        prove_move(before)
        release_step(mark)
        prior=target
    alive()
    must(guest.player()==anchor and guest.release_by_normal_back(anchor,deadline) is True,"P06_AUDIO_NORMAL_EXIT_UNWITNESSED")
    release_step(STEP[-1])
    return True
