"""Exact host receipt for the self-target helper's normal, read-only compact focus."""
MODE="P06_COMPACT_READ_ONLY"
PREFIX="P06_COMPACT_READ_"
FOCUSED="FOCUSED"
REFUSALS=frozenset(("OWNER_ROOT_MISSING","OWNER_ROOT_FOREIGN","OWNER_ROOT_DISAGREES","OWNER_WINDOW",
  "OWNER_WINDOW_EMPTY","OWNER_WINDOW_FOCUS","OWNER_WINDOW_OCCLUDER","OWNER_GEOMETRY",
  "ROLE_AMBIGUOUS","ROLE_MISSING","TITLE","GEOMETRY","OBSCURED","NO_INPUT_FOCUS","FOCUS_DIFFERENT",
  "OWNER_CHANGED","DEADLINE","CHANGED"))

def compact_packet(reply):
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or type(raw) is not str or len(raw)>410 or not raw.isascii():
        return "PROTOCOL"
    lines=raw.splitlines()
    prefix="INSTRUMENTATION_STATUS: probe="+PREFIX
    if len(lines)!=4 or not lines[0].startswith(prefix) or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return "PROTOCOL"
    label=lines[0][len(prefix):]
    if label==FOCUSED and lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        return label
    if label in REFUSALS and lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return label
    return "PROTOCOL"

def enter(g,anchor,deadline):
    if g.clock()+20>=deadline or not g.same_player(anchor):return "BEFORE_FULL_OWNER"
    observed=g.fullscreen_state()
    if observed=="FULL":return "ALREADY_FULL" if g.same_player(anchor) else "FULL_OWNER_CHANGED"
    if observed!="NOT_FULL":return "FULLSCREEN_HELPER_UNAVAILABLE"
    a=g.compact_focus(anchor,deadline-8)
    if a!=FOCUSED:return "COMPACT_DIRECT_"+(a if a in REFUSALS else "PROTOCOL")
    if not g.same_player(anchor) or g.clock()+7>=deadline:return "VIEW_COMPACT_PREKEY_CHANGED"
    if not g.center(anchor):return "VIEW_CENTER_ACK_UNWITNESSED"
    return "VIEW_FULLSCREEN_WITNESSED" if g.confirm_fullscreen(anchor,deadline) else "VIEW_FULLSCREEN_NOT_WITNESSED"
