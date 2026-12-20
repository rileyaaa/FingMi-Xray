"""Only WindowManager's live default display; no stale recovery snapshots."""
import re

PKG="com.fongmi.android.tv"
HEADER="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)"
DISPLAY=re.compile(r"^  Display: mDisplayId=([0-9]{1,5}) stacks=[0-9]{1,4}(?: mSingleTaskInstance)?$")
FOCUS=re.compile(r"^  mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 "+re.escape(PKG)+
                 r"/(?:(?:"+re.escape(PKG)+r")?\.ui\.activity\.)(LiveActivity|HomeActivity)\}$")
PID=re.compile(r"[1-9][0-9]{0,9}")

def decode(raw,activity):
    if activity not in ("LiveActivity","HomeActivity") or type(raw) is not str or not 0<len(raw)<=350000 or "\x00" in raw:
        return None,"GUIDE_LATE_DISPLAY_OUTPUT"
    rows=tuple(line.rstrip() for line in raw.splitlines())
    # 'dumpsys window displays' returns only current state. Avoid using a raw
    # unscoped dump or more than one display on this disposable API30 guest.
    if not rows or rows[0]!=HEADER or rows.count(HEADER)!=1:
        return None,"GUIDE_LATE_DISPLAY_OUTPUT"
    displays=tuple((i,DISPLAY.fullmatch(line)) for i,line in enumerate(rows) if line.startswith("  Display: "))
    if len(displays)!=1 or displays[0][1] is None or displays[0][1][1]!="0":
        return None,"GUIDE_LATE_DISPLAY_SCOPE"
    fields=tuple((i,line) for i,line in enumerate(rows) if line.lstrip().startswith("mCurrentFocus="))
    if len(fields)!=1 or fields[0][0]<=displays[0][0]:
        return None,"GUIDE_LATE_DISPLAY_FOCUS_AMBIGUOUS"
    _,value=fields[0]
    if value=="  mCurrentFocus=null":return None,"GUIDE_LATE_DISPLAY_FOCUS_NULL"
    m=FOCUS.fullmatch(value)
    if m is None or m[2]!=activity:
        return None,"GUIDE_LATE_DISPLAY_OTHER_WINDOW"
    return m[1],None

def window(tv,activity):
    return decode(tv["shell"]("dumpsys","window","displays",timeout=4),activity)[0]

def live(tv):
    token,err=decode(tv["shell"]("dumpsys","window","displays",timeout=4),"LiveActivity")
    if token is None:return None,err
    pid=tv["shell"]("pidof",PKG,timeout=3)
    if type(pid) is not str or PID.fullmatch(pid) is None:
        return None,"GUIDE_LATE_DISPLAY_PROCESS_UNKNOWN"
    return (int(pid),token),None
