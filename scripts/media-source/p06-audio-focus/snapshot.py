"""One bounded, read-only public Android shell packet for the owned P06 case."""
import re

APP="com.fongmi.android.tv"
# Shell commands are deliberately literal. There is no raw command, URL,
# arbitrary package argument, permission change, log result, or file write.
SLOTS=(
    ("P06_OBS_WIN_A",("dumpsys","window")),
    ("P06_OBS_PID_A",("pidof",APP)),
    ("P06_OBS_AUDIO",("dumpsys","audio")),
    ("P06_OBS_SESSION",("dumpsys","media_session")),
    ("P06_OBS_WIN_B",("dumpsys","window")),
    ("P06_OBS_PID_B",("pidof",APP)),
)
END="P06_OBS_END"
SCRIPT="set -e\n"+"".join(
    ("printf '\\n%s\\n' '%s'\n" % ("%s",k))+" ".join(command)+"\n" for k,command in SLOTS
)+("printf '\\n%s\\n' '%s'\n" % ("%s",END))
OBS=re.compile(r"(?m)^P06_OBS_[A-Z_]+$")
PID=re.compile(r"[1-9][0-9]{0,8}")

REFUSED=frozenset(("P06_SNAPSHOT_SHELL_UNWITNESSED","P06_SNAPSHOT_PACKET_UNWITNESSED",
                   "P06_SNAPSHOT_OWNER_CHANGED","P06_SNAPSHOT_LATE"))


def parse(out,win,pid,window_pattern):
    raw=getattr(out,"stdout",None)
    if getattr(out,"returncode",None)!=0 or type(raw) is not str:
        return "P06_SNAPSHOT_SHELL_UNWITNESSED"
    if not 0<len(raw)<=4*1024*1024 or "\0" in raw:return "P06_SNAPSHOT_PACKET_UNWITNESSED"
    tags=list(OBS.finditer(raw))
    if (tuple(q[0] for q in tags)!=(*[tag for tag,_ in SLOTS],END)
            or raw[:tags[0].start()].strip() or raw[tags[-1].end():].strip()):
        return "P06_SNAPSHOT_PACKET_UNWITNESSED"
    parts=tuple(raw[a.end():b.start()].strip("\r\n") for a,b in zip(tags,tags[1:]))
    before,owner,audio,session,after,owner_after=parts
    w1=window_pattern.findall(before);w2=window_pattern.findall(after)
    if (type(win) is not tuple or len(win)!=3 or win[1]!=APP or type(pid) is not int
            or not PID.fullmatch(owner) or owner!=str(pid) or owner_after!=owner
            or w1!=[win] or w2!=[win]):
        return "P06_SNAPSHOT_OWNER_CHANGED"
    if not audio or not session or len(audio)>1024*1024 or len(session)>1024*1024:
        return "P06_SNAPSHOT_PACKET_UNWITNESSED"
    return win[0],pid,audio,session
