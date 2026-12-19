"""Bounded test-only typed witness for a synthetic TV episode row."""
import re
from typing import NamedTuple

MODE="V10_REDRAW_ROWS"
READY="V10_REDRAW_ROW_READY;"
KNOWN=frozenset(("V10_REDRAW_ROW_CHANGED","V10_REDRAW_ROW_NOT_READY","V10_REDRAW_ROW_UNAVAILABLE"))
LABELS=("Atlas Episode One","Atlas Episode Two","Atlas Episode Three")
BOX=re.compile(r"(0|[1-9][0-9]{0,3}),(0|[1-9][0-9]{0,3}),(0|[1-9][0-9]{0,3}),(0|[1-9][0-9]{0,3})")

class Rows(NamedTuple):
    accessibility_window:int
    frame:tuple
    rail:tuple
    boxes:tuple
    selected:str
    focus:tuple

class Evidence(NamedTuple):
    verified:bool
    reason:str
    row:Rows|None=None
    def __bool__(self):return self.verified

def parse_box(value):
    found=BOX.fullmatch(value)
    if found is None:return None
    a,b,c,d=map(int,found.groups())
    return (a,b,c,d) if 0<=a<c<=4096 and 0<=b<d<=4096 else None

def contains(a,b):
    return a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]

def parse(result):
    if getattr(result,"returncode",None)!=0:return Evidence(False,"COMMAND_FAILED")
    text=getattr(result,"stdout",None)
    if type(text) is not str or not 0<len(text)<=512:return Evidence(False,"PROTOCOL")
    lines=text.splitlines()
    head="INSTRUMENTATION_STATUS: probe="
    if len(lines)!=4 or not lines[0].startswith(head) or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return Evidence(False,"PROTOCOL")
    message=lines[0][len(head):]
    if message in KNOWN and lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return Evidence(False,message)
    if not message.startswith(READY) or lines[2:]!=["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        return Evidence(False,"PROTOCOL")
    parts=message[len(READY):].split(";")
    if len(parts)!=4:return Evidence(False,"PROTOCOL")
    wid,chosen,focus,coords=parts
    if not re.fullmatch("[1-9][0-9]{0,9}",wid) or int(wid)>2147483647 or chosen not in ("1","2","3"):
        return Evidence(False,"PROTOCOL")
    if focus=="V":f=("video","")
    elif focus=="F":f=("flag","AtlasFixture")
    elif focus in ("E1","E2","E3"):f=("episode",LABELS[int(focus[1])-1])
    else:return Evidence(False,"PROTOCOL")
    g=tuple(map(parse_box,coords.split("/")))
    if len(g)!=5 or any(x is None for x in g):return Evidence(False,"PROTOCOL")
    frame,rail,*boxes=g
    if (frame[2]-frame[0]<320 or frame[3]-frame[1]<180 or not contains(frame,rail) or
            not all(contains(rail,b) for b in boxes) or
            any(a[2]>b[0] or max(a[1],b[1])>=min(a[3],b[3]) for a,b in zip(boxes,boxes[1:]))):
        return Evidence(False,"PROTOCOL")
    return Evidence(True,"VERIFIED",Rows(int(wid),frame,rail,tuple(boxes),LABELS[int(chosen)-1],f))
