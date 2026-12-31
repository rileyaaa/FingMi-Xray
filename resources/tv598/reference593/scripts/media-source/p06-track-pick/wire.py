"""Decode only the finite, normal owned helper protocol; never turn an ACK into selection."""
from dataclasses import dataclass
import re

MODES={
    "P06_FORMAT_PANEL_READ": None,
    "P06_FORMAT_AAC":0,
    "P06_FORMAT_AC3":1,
    "P06_FORMAT_EAC3":2,
}
PAYLOAD="INSTRUMENTATION_STATUS: probe="
FINISH=("INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1")
READ=re.compile(r"P06_FORMAT_PRIVATE;([012]);([012])")
KEYS={"P06_FORMAT_NAV_UP":"UP","P06_FORMAT_NAV_DOWN":"DOWN","P06_FORMAT_ENTER_ACK":"CENTER"}
BLOCKED="P06_AUDIO_HELPER_PROTOCOL_UNWITNESSED"
FAIL_FINISH=("INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0")
REASONS=frozenset("P06_AUDIO_PANEL_"+code for code in (
    "ROOT_MISSING","ROOT_FOREIGN","ROOT_DISAGREES","WINDOW","WINDOW_EMPTY","WINDOW_FOCUS","WINDOW_OCCLUDER","GEOMETRY","DIALOG","DIALOG_TITLE","DIALOG_LIST","DIALOG_DUPLICATE","DIALOG_LAYOUT","INVENTORY","FOREIGN_FOCUS","ROW","LABEL",
    "SELECTION","FOCUS_PENDING","UNSTABLE","DEADLINE","INPUT",
))
def safe_error(error):
    label=str(error)
    return label if type(error) is ValueError and label in REASONS else "P06_AUDIO_HELPER_RESULT_UNWITNESSED"

@dataclass(frozen=True)
class Snapshot:
    selected:int
    focused:int

@dataclass(frozen=True)
class OneKey:
    key:str

def frame(stdout,rc,mode):
    if type(stdout) is not str or type(rc) is not int or rc!=0 or mode not in MODES or not stdout.isascii() or len(stdout)>450:
        raise ValueError(BLOCKED)
    lines=tuple(l.strip() for l in stdout.splitlines() if l.strip())
    if len(lines)!=4 or not lines[0].startswith(PAYLOAD):
        raise ValueError(BLOCKED)
    data=lines[0][len(PAYLOAD):]
    if lines[1:]==FAIL_FINISH and data.startswith("P06_FORMAT_REJECT_"):
        why="P06_AUDIO_PANEL_"+data.removeprefix("P06_FORMAT_REJECT_")
        if why in REASONS:
            raise ValueError(why)
    if lines[1:]!=FINISH:
        raise ValueError(BLOCKED)
    read=READ.fullmatch(data)
    if read:
        selected,focus=map(int,read.groups())
        # A selection mode may emit a read, but only when this row is already selected.
        if MODES[mode] is not None and selected!=MODES[mode]:
            raise ValueError(BLOCKED)
        return Snapshot(selected,focus)
    if data in KEYS and MODES[mode] is not None:
        return OneKey(KEYS[data])
    raise ValueError(BLOCKED)

def after(input_before, action, following, target):
    """Proof from a re-read dialog. This alone never confirms live playback/audio."""
    if type(input_before) is not Snapshot or type(action) is not OneKey or type(following) is not Snapshot:
        raise ValueError(BLOCKED)
    if action.key!="CENTER" or input_before.focused!=target or input_before.selected==target or following.selected!=target:
        raise ValueError(BLOCKED)
    return "P06_AUDIO_CHANGED_TRACK_READBACK"
