from pathlib import Path
import runpy
import sys

a=runpy.run_path(str(Path(__file__).with_name("owned_navigation.py")))
proof=runpy.run_path(str(Path(sys.argv[1])))
pkg=proof["PKG"]
def dump(title,status="PLAYING",pid=93,updated="1300"):
    state={"PLAYING":3,"PAUSED":2}.get(status,0)
    return f"""MEDIA SESSION SERVICE (dumpsys media_session)
Record for full_user=0
  Sessions Stack - have 1 sessions:
    media {pkg}/media (userId=0)
      ownerPid={pid}, ownerUid=10056, userId=0
      package={pkg}
      active=true
      state=PlaybackState {{state={status}({state}), position=1320, buffered position=0, speed=1.0, updated={updated}}}
      metadata: size=4, description={title}, null, null
Audio playback (lastly played comes first)
"""
class Test:
    def __init__(self):
        self.time=20.
        self.keys=[];self.commands=[];self.pid=93
        self.window="stable";self.station="Fixture0";self.overlay=None;self.block=None
        self.next_owner=False;self.bad_dump=None
        self.actor=a["Actor"](self.owner,self.read,self.query,self.key,(93,"stable"),
                             clock=lambda:self.time,cut=210.)
    def owner(self):return self.pid,self.window
    def read(self,label,*,timeout):
        self.commands.append(("read",label))
        self.time+=.05
        raw=dump(self.station) if self.bad_dump is None else self.bad_dump
        return proof["_parse_scoped"](raw,label)
    def query(self,mode,*,timeout):
        self.commands.append(("query",mode))
        self.time+=.08
        if self.next_owner:self.window="other";self.next_owner=False
        if mode==self.block:return False
        if mode in ("LG_PLAYER","LNAV"):return self.overlay is None
        if mode in ("LG_LIST","LG_SECOND_LIST"):
            return self.overlay=="LIST" and ("Fixture0" if mode=="LG_LIST" else "Fixture1")==self.station
        return self.overlay=="ROWS" and ("Fixture0" if mode=="LG_ROWS" else "Fixture1")==self.station
    def key(self,name):
        self.keys.append(name);self.time+=.04
        if name=="DPAD_DOWN":self.station="Fixture1"
        elif name=="DPAD_UP":self.station="Fixture0"
        elif name=="DPAD_CENTER":self.overlay="LIST"
        elif name=="DPAD_RIGHT":self.overlay="ROWS"
        elif name=="BACK":self.window="home";self.overlay=None
        else:raise AssertionError("nonordinary operation")
    def closed(self):
        self.time+=6.;self.overlay=None
def no(test,op,why,keys=()):
    try:op()
    except a["Refused"] as e:assert str(e)==f"L06_SAME_CHANNEL_{why}",str(e)
    else:raise AssertionError("unsafe path accepted")
    assert test.keys==list(keys),test.keys

t=Test(); x=t.actor
assert x.current("A",200.).active and x.shift("A","B")>20.
row=x.open_rows("B")
assert row.station=="B" and row.titles==a["E"]["PROGRAMMES"]["B"]
t.closed();assert x.shift("B","A")>20.
row=x.open_rows("A")
assert row.station=="A" and row.titles==a["E"]["PROGRAMMES"]["A"]
want=["DPAD_DOWN","DPAD_CENTER","DPAD_RIGHT","DPAD_UP","DPAD_CENTER","DPAD_RIGHT"]
assert t.keys==want
t.time+=.02; release=t.time; t.time+=.02
fresh=x.read_after_release(release)
assert fresh.at>release and fresh.titles==row.titles and t.keys==want
no(t,lambda:x.read_after_release(release),"RECHECK_SCOPE",want)
no(t,lambda:x.open_rows("A"),"GUIDE_TRANSITION",want)
no(t,x.exit_live,"EXIT_NAVIGATION_SCOPE",want)
t.closed()
assert x.exit_live()>20. and t.keys==[*want,"BACK"]
no(t,x.exit_live,"EXIT_NAVIGATION_SCOPE",(*want,"BACK"))
t=Test();no(t,lambda:t.actor.shift("B","A"),"DUPLICATE_TRANSITION")
t=Test();t.bad_dump=dump("Fixture1");no(t,lambda:t.actor.shift("A","B"),"EXACT_STATION_UNWITNESSED")
t=Test();t.bad_dump=dump("Fixture0","PAUSED");no(t,lambda:t.actor.shift("A","B"),"EXACT_STATION_UNWITNESSED")
t=Test();t.bad_dump=dump("Fixture0",pid=98);no(t,lambda:t.actor.shift("A","B"),"EXACT_STATION_UNWITNESSED")
t=Test();t.bad_dump=dump("Fixture0",updated="0");no(t,lambda:t.actor.shift("A","B"),"EXACT_STATION_UNWITNESSED")
t=Test();t.block="LNAV";no(t,lambda:t.actor.shift("A","B"),"STOCK_CONTROL_UNWITNESSED")
t=Test();t.next_owner=True;no(t,lambda:t.actor.shift("A","B"),"OWNER_OR_DEADLINE")
t=Test();t.time=200.;no(t,lambda:t.actor.shift("A","B"),"OWNER_OR_DEADLINE")
t=Test();t.actor.shift("A","B");t.block="LG_SECOND_LIST"
no(t,lambda:t.actor.open_rows("B"),"STOCK_CONTROL_UNWITNESSED",("DPAD_DOWN","DPAD_CENTER"))
t=Test();t.actor.shift("A","B");t.block="LG_SECOND_ROWS"
no(t,lambda:t.actor.open_rows("B"),"STOCK_CONTROL_UNWITNESSED",("DPAD_DOWN","DPAD_CENTER","DPAD_RIGHT"))
t=Test();t.actor.shift("A","B");no(t,lambda:t.actor.shift("A","B"),"DUPLICATE_TRANSITION",("DPAD_DOWN",))
t=Test();x=t.actor;x.shift("A","B");x.open_rows("B");t.closed();x.shift("B","A");x.open_rows("A")
t.time+=.03;release=t.time;t.closed()
no(t,lambda:x.read_after_release(release),"RECHECK_SCOPE",want)
t=Test();t.actor.shift("A","B");t.block="LG_SECOND_LIST"
no(t,lambda:t.actor.open_rows("B"),"STOCK_CONTROL_UNWITNESSED",("DPAD_DOWN","DPAD_CENTER"))
t.block=None;t.overlay=None
no(t,lambda:t.actor.open_rows("B"),"GUIDE_TRANSITION",("DPAD_DOWN","DPAD_CENTER"))
print("L06_SAME_CHANNEL_STOCK_NORMAL_KEYS 18/18; actual AOSP-format MediaSession parser, fake Android; no device")
