"""Fixed private wire under the existing stock P05-aspect-present signer/actor."""
import re

VIEW="PV_COLD_VIEW"
ORIGINAL="PV_COLD_READ_ORIGINAL"
SET_FILL="PV_COLD_SET_FILL"
FILL="PV_COLD_READ_FILL"
MODES=(VIEW,ORIGINAL,SET_FILL,FILL)
EXPECTED={ORIGINAL:("Original","Original",0),SET_FILL:("Original","Fill",1),
          FILL:("Fill","Fill",0)}
HEAD="P05_COLD_COMPACT_PRIVATE;"
STOP="P05_COLD_COMPACT_UNWITNESSED"
BAD={"HIDDEN_OWNER_UNWITNESSED","CONTROL_OWNER_UNWITNESSED","FOCUS_UNWITNESSED","MODE_REFUSED",
     "KEY_UNACKNOWLEDGED","MODE_UNWITNESSED","RESTORE_UNWITNESSED","TIMEOUT"}
RECT=re.compile(r"(0|[1-9][0-9]{0,3}),(0|[1-9][0-9]{0,3}),(0|[1-9][0-9]{0,3}),(0|[1-9][0-9]{0,3})\Z")
TIME=re.compile(r"0|[1-9][0-9]{0,11}\Z")

def box(s):
    hit=RECT.fullmatch(s)
    if not hit:return None
    x,y,u,v=map(int,hit.groups())
    return (x,y,u,v) if 0<=x<u<=1920 and 0<=y<v<=1920 and u-x>=640 and v-y>=360 else None

def contains(v,p):
    return (v[0]<=p[0]<p[2]<=v[2] and v[1]<=p[1]<p[3]<=v[3] and
            (p[2]-p[0])*100>=(v[2]-v[0])*96 and (p[3]-p[1])*100>=(v[3]-v[1])*96)

def packet(mode,reply):
    if mode not in MODES:raise ValueError("P05_COLD_COMPACT_SCOPE")
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or type(raw) is not str or not 0<len(raw)<=512:
        raise ValueError("P05_COLD_COMPACT_COMMAND")
    rows=raw.splitlines();lead="INSTRUMENTATION_STATUS: probe="
    if len(rows)!=4 or not rows[0].startswith(lead) or rows[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        raise ValueError("P05_COLD_COMPACT_PACKET")
    token=rows[0][len(lead):]
    if rows[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        if token==STOP or token.startswith(STOP+"_") and token.removeprefix(STOP+"_") in BAD:
            raise ValueError(token)
    if not token.startswith(HEAD) or rows[2:]!=["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        raise ValueError("P05_COLD_COMPACT_PACKET")
    values=token[len(HEAD):].split(";")
    if mode==VIEW:
        if len(values)!=3 or values[0]!="VIEW":raise ValueError("P05_COLD_COMPACT_VIEW_PACKET")
    else:
        if len(values)!=6 or values[:3]!=[*(EXPECTED[mode][:2]),str(EXPECTED[mode][2])] or not TIME.fullmatch(values[3]):
            raise ValueError("P05_COLD_COMPACT_ACTION_PACKET")
        if bool(int(values[3]))!=bool(EXPECTED[mode][2]):
            raise ValueError("P05_COLD_COMPACT_KEY_PROOF")
    geometry=tuple(box(s) for s in values[-2:])
    if any(x is None for x in geometry) or not contains(*geometry):
        raise ValueError("P05_COLD_COMPACT_GEOMETRY")
    # Use only primitive tuples across runpy modules.
    return (mode,"","",0,0,*geometry) if mode==VIEW else (mode,*EXPECTED[mode],int(values[3]),*geometry)
