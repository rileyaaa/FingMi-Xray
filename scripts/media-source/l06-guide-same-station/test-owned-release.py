from pathlib import Path
import runpy
import sys
x=runpy.run_path(str(Path(__file__).with_name("owned_release.py")))
exact=runpy.run_path(sys.argv[1])
shared=runpy.run_path(str(Path(__file__).with_name("same_channel_proof.py")))
class Case:
    def __init__(self,issue=""):
        self.t=12.;self.issue=issue;self.reads=0;self.record="owned-home"
    def clock(self):return self.t
    def sleep(self,n):self.t+=n
    def home(self):
        return "foreign-home" if self.issue=="owner" and self.reads%2==1 else self.record
    def shell(self,*args,timeout):
        assert 0.<timeout<=3.
        self.t+=.06
        if args[0]=="pidof":
            return "94" if self.issue=="pid" else "93"
        if args[1]=="media_session":
            if self.issue=="cut":self.t+=5.
            complete="\n".join(("MEDIA SESSION SERVICE (dumpsys media_session)","","0 sessions listeners.",
               "Global priority session is null","User Records:","Record for full_user=0",
               *(f+("0 listener(s)" if f.endswith("added ") else "null") for f in exact["USER_FIELDS"]),
               "  Sessions Stack - have 0 sessions:","Audio playback (lastly played comes first)"))
            if self.issue=="truncated":return complete.split("Audio playback",1)[0]
            if self.issue=="other-user":return complete.replace("full_user=0","full_user=10")
            return complete
        assert args[1:]==("activity","services",x["SERVICE"])
        self.reads+=1
        if self.issue=="service":return x["ABSENT"][0]+"\nLive ServiceRecord"
        return "\n".join(x["ABSENT"])
    def run(self):
        return x["read_pair"](shell=self.shell,home=self.home,gone=exact["complete_stack_absent"],
                             pid=93,cut=17.,evidence=shared,clock=self.clock,sleep=self.sleep)
c=Case();p=c.run();assert p and type(p[0]) is shared["Exit"] and p[1].at-p[0].at>=.30
for k in ("pid","owner","truncated","service","other-user","cut"):
    c=Case(k);assert c.run() is None,k
print("L06_SAME_CHANNEL_NORMAL_RELEASE 7/7; exact Android11 MediaSession tail parser, fake ADB")
