"""Scope the Android 11 stock read-only hierarchy to the owned V09 tail."""
import math,re,time
from itertools import count
from xml.etree import ElementTree as ET

LABEL={"HomeActivity":"HOME","SearchActivity":"EDITOR","CollectActivity":"RESULT",
       "VideoActivity":"VIDEO"}
TOKEN=re.compile(r"/data/local/tmp/fm593-v09-owned-[0-9]{2,21}-[0-9]{1,3}\Z")
ALLOCATION='umask 077; mkdir -- "$1" && printf "%s\\n" V09_XML_OWNED'
RETIRE='test -d "$1" && test ! -L "$1" && rm -f -- "$1/read.xml" && rmdir -- "$1"'
CAPTURE='''umask 077
d="$1"; p="$d/read.xml"
test -d "$d" && test ! -L "$d" && test ! -e "$p" && test ! -L "$p" || exit 35
o=$(uiautomator dump "$p" 2>&1); c=$?
case "$o" in
  "ERROR: could not get idle state.") printf "%s\\n" V09_XML_DEVICE_IDLE; exit 0 ;;
  "ERROR: null root node returned by UiTestAutomationBridge.") printf "%s\\n" V09_XML_DEVICE_ROOT; exit 0 ;;
esac
test "$c" = 0 && test "$o" = "UI hierchary dumped to: $p" && test -f "$p" && test ! -L "$p" || exit 36
n=$(wc -c <"$p"); test "$n" -ge 20 && test "$n" -le 180000 || exit 37
printf "%s\\n" V09_XML_PAYLOAD
cat -- "$p"
'''

def reader(base,*,clock=time.monotonic,nonce=time.monotonic_ns):
    def need(ok,reason):
        if not ok:raise ValueError(reason)
    class Tail(base["Normal"]):
        def __init__(self,tv,vod,pid,deadline):
            super().__init__(tv,vod,pid,deadline)
            self.n=count(1)

        def snap(self,activity):
            if activity not in LABEL:return self.miss("V09_SNAPSHOT_ACTIVITY_UNWITNESSED")
            pre="V09_TAIL_"+LABEL[activity]+"_XML_"
            stop=self.tv.get("Stop",ValueError)
            def fixed(state):return ValueError(pre+state)
            def timed(op,stage):
                try:return op()
                except stop as wrong:
                    if str(wrong)=="ADB_SHELL_TIMEOUT":raise fixed(stage) from None
                    raise
            if not math.isfinite(self.deadline) or self.deadline<=clock()+49:
                raise fixed("TIME_BUDGET")
            cutoff=min(self.deadline-24.,clock()+26.)
            initial=timed(self.token,"BEFORE_OWNER_TIMEOUT")
            if initial is None or initial[0]!=activity:
                return self.miss("V09_SNAPSHOT_ACTIVITY_UNWITNESSED")
            n=next(self.n)
            path="/data/local/tmp/fm593-v09-owned-"+str(nonce())+"-"+str(n)
            need(n<=99 and TOKEN.fullmatch(path),pre+"PATH_SCOPE")
            sh=self.tv["shell"]
            if cutoff-clock()<17:raise fixed("TIME_BUDGET")
            created=timed(lambda:sh("sh","-c",ALLOCATION,"v09",path,timeout=3.,check=False),"ALLOC_ACK_TIMEOUT")
            if created.returncode!=0 or created.stdout.strip()!="V09_XML_OWNED":
                raise fixed("ALLOC_ACK")
            try:
                limit=min(14.,cutoff-clock()-6.)
                if limit<11.0:raise fixed("TIME_BUDGET")
                answer=timed(lambda:sh("sh","-c",CAPTURE,"v09",path,timeout=limit,check=False),"HOST_TIMEOUT")
                if clock()>=cutoff:raise fixed("EXPIRED")
                out=answer.stdout if answer.returncode==0 else ""
                if type(out) is not str or len(out)>180100:raise fixed("UNWITNESSED")
                if out.strip()=="V09_XML_DEVICE_IDLE":raise fixed("DEVICE_IDLE")
                if out.strip()=="V09_XML_DEVICE_ROOT":raise fixed("DEVICE_ROOT")
                label,mark,body=out.partition("\n")
                if (label!="V09_XML_PAYLOAD" or not mark or not 20<=len(body)<=180000 or
                    not body.strip().endswith("</hierarchy>") or "<!" in body):
                    raise fixed("UNWITNESSED")
                try:root=ET.fromstring(body)
                except ET.ParseError:raise fixed("UNWITNESSED") from None
                nodes=tuple(root.iter("node"))
                if root.tag!="hierarchy" or not base["locally_scoped"](nodes):
                    return self.miss("V09_SNAPSHOT_TREE_UNWITNESSED")
                if timed(self.token,"AFTER_OWNER_TIMEOUT")!=initial:
                    raise fixed("OWNER_CHANGED")
            finally:
                retired=timed(lambda:sh("sh","-c",RETIRE,"v09",path,timeout=4.,check=False),"CLEANUP_UNWITNESSED")
                need(retired.returncode==0 and not retired.stdout.strip(),pre+"CLEANUP_UNWITNESSED")
            if clock()>=cutoff:raise fixed("EXPIRED")
            return initial[1],nodes
    return Tail
