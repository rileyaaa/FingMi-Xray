"""Normal Back aftermath. Use only exact Home/owner, MediaSession, and service reads."""
import time
ABSENT=("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)")
APP="com.fongmi.android.tv"
SERVICE=APP+"/.service.PlaybackService"

def read_pair(*,shell,home,gone,pid,cut,evidence,clock=time.monotonic,sleep=time.sleep):
    first=None
    if type(evidence) is not dict or "Exit" not in evidence or type(pid) is not int or pid<=0 or type(cut) is not float or not 2.5<cut-clock()<=25.:
        return None
    def s(*argv):
        limit=min(3.,cut-clock())
        if limit<=.25:raise TimeoutError
        return shell(*argv,timeout=limit)
    while cut-clock()>.9:
        try:
            outer=home()
            if (not isinstance(outer,str) or not outer or len(outer)>200 or
                s("pidof",APP)!=str(pid)):
                first=None
                sleep(.2);continue
            raw=s("dumpsys","media_session"); service=s("dumpsys","activity","services",SERVICE)
            confirmed=(gone(raw,0) is True and isinstance(service,str) and
                    tuple(x.strip() for x in service.splitlines() if x.strip())==ABSENT and
                    home()==outer and s("pidof",APP)==str(pid) and clock()<cut)
        except (ValueError,TimeoutError):
            return None
        if not confirmed:
            first=None
            sleep(.2);continue
        at=clock();q=evidence["Exit"](pid,at,True,True,True)
        if first is not None and first[0]==outer:
            if .30<=at-first[1].at<=7.:return first[1],q
            if at-first[1].at<.30:
                sleep(.18);continue
        first=outer,q
        sleep(.17)
    return None
