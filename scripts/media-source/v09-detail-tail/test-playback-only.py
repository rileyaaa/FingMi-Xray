"""Known auto-first-clip with stock key sequence and true loopback, fake Android."""
from pathlib import Path
from runpy import run_path
from urllib.error import HTTPError
import time

P=Path(__file__).resolve().parent
T=run_path(str(P/"detail-tail.py"));B=run_path(str(P/"test-tail.py"));MP4=run_path(str(P/"stock-tail.py"))["checked_clip"]()

class IdleDenied(B["Driver"]):
    def __init__(self,o,f):
        super().__init__(o,f,MP4); self.qml=[]
    def pair(self,read,*,win,stage,data):
        if stage=="DETAIL":
            self.qml.append("VIDEO_XML")
            raise ValueError("V09_TAIL_VIDEO_XML_DEVICE_IDLE")
        return super().pair(read,win=win,stage=stage,data=data)
    def synopsis(self,*args):
        self.qml.append("SYNOPSIS_TOUCH")
        raise AssertionError("No synopsis read or key in playback-only")
    def select_card(self,profile):
        w=super().select_card(profile)
        if self.fault=="wrong-window":self.window="990a"
        return w

def perform(bad,mode="cold-only"):
    with T["fixture"](B["PNG"],MP4,hold_detail=bad=="held") as(o,j):
        d=IdleDenied(o,bad);player=[];released=[];notes=[]
        def play(w,title,episode):
            if bad=="record-changed":d.window="999b"
            player.append((w,title,episode))
            return bad!="clock-unseen" and (w,title,episode)==("0d","V09 South Detail","South 1")
        def gone(home):
            released.append(home)
            return bad!="release-unseen" and d.token()==("HomeActivity",home)
        call=T["playback_only"] if mode=="cold-only" else T["trial"]
        try:x=call(d,j,len(MP4),play,gone,notes.append)
        except (ValueError,HTTPError) as e:x=str(e)
        return x,notes,player,released,d.qml,j

out=perform(None)
assert out[:5]==("a5",[T["PLAYBACK_ONLY"][0]],[("0d","V09 South Detail","South 1")],["a5"],[])
assert out[5].release_at is None and set(out[5].done)==set(T["WIRE"])
legacy=perform(None,mode="old")
assert legacy[:5]==("V09_TAIL_VIDEO_XML_DEVICE_IDLE",[],[],[],["VIDEO_XML"])
cases=(
 ("no-media","V09_TAIL_MEDIA_COVERAGE",0,False),("head","V09_TAIL_MEDIA_COVERAGE",0,False),
 ("partial","V09_TAIL_MEDIA_COVERAGE",0,False),("wrong-window","V09_TAIL_ONLY_WINDOW_CHANGED",0,False),
 ("clock-unseen","V09_TAIL_NO_OWNED_FORWARDS_POSITION",0,True),
 ("record-changed","V09_TAIL_ONLY_WINDOW_CHANGED",0,True),
 ("unexpected-provider","V09_TAIL_UNEXPECTED_PROVIDER_QUERY",0,False),
 ("wrong-return","V09_TAIL_COLLECT_WRONG_WINDOW",1,True),
 ("release-unseen","V09_TAIL_EXIT_UNWITNESSED",1,True),
 ("held","V09_TAIL_ONLY_SCOPE",0,False),
)
for bad,code,count,witness in cases:
    r=perform(bad)
    assert (r[0],r[1],bool(r[2]),r[4])==(code,list(T["PLAYBACK_ONLY"][:count]),witness,[]),(bad,r[:5])
    if bad not in ("release-unseen",):assert not r[3]
assert all(not code.startswith("V09_TAIL_SOUTH") for code in T["PLAYBACK_ONLY"])
print("V09_OWNED_AUTOPLAY_HOST 12/12: real local clip, same selection and Back gates, no Video XML or synopsis")
