"""Bracket owned category geometry with a settled Android 11 layout epoch."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
import math
import re
import time

M=run_path(str(Path(__file__).with_name("default-window-metrics.py")))
# Android 11 DisplayContent.dump emits its own sequence at display-section
# indentation, after the health flags. A nested WindowState is not its source.
SEQ=re.compile(r"(?m)^([ \t]*)mLayoutSeq=(0|[1-9][0-9]{0,9})[ \t]*$")
MOVES=(.31,.53,.89,1.27)
MAX_PACKETS=16
MAX_XML=4

@dataclass(frozen=True)
class State:
    state:str
    metrics:object
    epoch:int

def need(ok,why):
    if not ok:raise ValueError("A06_CATEGORY_SIZE_"+why)

def decode(packet,focus):
    s=M["decode_state"](packet,focus)
    block=packet.split(M["DISPLAY_MARK"])[1]
    header=M["HEAD"].search(block)
    results=SEQ.findall(block[header.end():])
    indent=header[0][:-len(header[0].lstrip(" \t"))]
    own=[int(v) for p,v in results if p==indent]
    need(len(own)==1 and own[0]<=2_147_483_647,"WMS_DISPLAY_LAYOUT_EPOCH_UNWITNESSED")
    return State(s.state,s.metrics,own[0])

def packet_pair(shell,focus,seen,snapshot,inspect,cut,*,clock=time.monotonic,sleep=time.sleep):
    need(type(cut) is float and math.isfinite(cut) and clock()<cut and all(callable(x)
         for x in (shell,seen,snapshot,inspect)),"WMS_EPOCH_SCOPE")
    viewport=None
    latest=-1
    count=0
    read_xml=0
    interrupted=False
    completed=[]
    def identity(phase_end):
        need(clock()+.12<phase_end and seen() is True and clock()+.12<phase_end,"WMS_EPOCH_OWNER_OR_CUT")
    def read(phase_end):
        nonlocal viewport,latest,count
        identity(phase_end)
        need(count<MAX_PACKETS,"WMS_EPOCH_PACKET_BOUND")
        count+=1
        value=M["read_packet"](shell,focus,min(phase_end,clock()+2.35),clock=clock,decode_packet=decode)
        identity(phase_end)
        need(value.state in ("READY","LAYOUT_PENDING"),"WMS_EPOCH_WINDOW_DEFERRED")
        need(value.epoch>=latest,"WMS_EPOCH_MOVED_BACK")
        latest=value.epoch
        if viewport is None:viewport=value.metrics
        need(value.metrics==viewport,"WMS_EPOCH_DISPLAY_CHANGED")
        return value
    def ready(value):
        if value.state=="READY":
            return value
        floor=value.epoch
        for pause in MOVES:
            need(clock()+pause+.45<cut,"WMS_EPOCH_SETTLE_BUDGET")
            sleep(pause)
            value=read(cut)
            if value.state=="READY" and value.epoch>floor:
                return value
        # AOSP can clear mLayoutNeeded without doing a layout (abort
        # repeat). A same-sequence flag change is not positive evidence.
        raise ValueError("A06_CATEGORY_SIZE_WMS_EPOCH_NO_COMPLETED_LAYOUT")
    start=read(cut)
    while read_xml<MAX_XML:
        current=ready(start)
        interrupted=interrupted or current!=start
        if completed and completed[-1][0]!=current.epoch:
            interrupted=True
            completed.clear()
        limit=min(cut,clock()+16.5)
        identity(limit)
        data=snapshot()
        read_xml+=1
        identity(limit)
        need(data is not None,"WMS_EPOCH_CATEGORY_SURFACE")
        after=read(limit)
        if after.state!="READY" or current.epoch!=after.epoch:
            interrupted=True
            completed.clear()
            start=after
            continue
        at=clock()
        value=inspect(data,after.metrics,at)
        identity(limit)
        completed.append((after.epoch,value))
        if len(completed)==2:
            return completed[0][1],completed[1][1],interrupted
        need(clock()+.38<cut,"WMS_EPOCH_SAMPLE_BUDGET")
        sleep(.25)
        start=read(cut)
    raise ValueError("A06_CATEGORY_SIZE_WMS_EPOCH_RESTABLE_UNWITNESSED")
