"""Only routine P03 helper timestamps; no picture or raw device data leaves the guest."""
from dataclasses import dataclass
import re

MODES={"GRID_PHASE_EARLY":"P03_TIMED_GRID_EARLY","GRID_PHASE_LATE":"P03_TIMED_GRID_LATE"}
WIRE=re.compile(r"(P03_TIMED_GRID_(?:EARLY|LATE));([1-9][0-9]{0,11});([1-9][0-9]{0,11})")

@dataclass(frozen=True)
class Exposure:
    phase:str
    opened:int
    closed:int

def packet(mode, result):
    if mode not in MODES.values() or getattr(result,"returncode",None)!=0:return None
    out=getattr(result,"stdout",None)
    if not isinstance(out,str) or not out.isascii() or len(out)>512:return None
    lines=out.replace("\r\n","\n").removesuffix("\n").split("\n")
    prefix="INSTRUMENTATION_STATUS: probe="
    if (len(lines)!=4 or not lines[0].startswith(prefix) or
            lines[1:]!=["INSTRUMENTATION_STATUS_CODE: 1",
                        "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]):
        return None
    m=WIRE.fullmatch(lines[0][len(prefix):])
    if m is None or m[1]!=mode:return None
    a,b=map(int,m.groups()[1:])
    if not 0<=b-a<=1800:return None
    return Exposure(next(k for k,v in MODES.items() if v==mode),a,b)
