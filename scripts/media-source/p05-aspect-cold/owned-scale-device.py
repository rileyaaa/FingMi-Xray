"""Ordinary DPAD / read-only controls adapter for the private aspect journey.

A supplied TV actor must already have verified that this is the disposable,
stock-signed, API30 ARM64 install with the original permitted WholeProof.
"""
from pathlib import Path
from runpy import run_path
import re,secrets,time

D=Path(__file__).parent
PILOT=run_path(str(D/"ordinary-scale-pilot.py"))
R=run_path(str(D/"scoped-rail-read.py"))
GEOM=run_path(str(D/"paused-viewport.py"))
SHUTTER=run_path(str(D/"owned-shutter.py"))
APP="com.fongmi.android.tv"
# Exact stock VideoActivity sets Constant.INTERVAL_HIDE to five seconds.
# Leave the final 280 ms unused before attempting any post-MENU command.
RAIL_ACTIVE=4.72

def need(ok,why):
    if not ok:raise ValueError(why)

WIRE_OWNER_FIELDS=("activity_record","wms_window","root","video_session","pid","title","state")

def adapt_owner(obj,src,dst):
    need(type(obj) is src,"P05_OWNED_ROLE_TYPE")
    return dst(*(getattr(obj,n) for n in WIRE_OWNER_FIELDS))

def display_size(physical, views):
    # Android 11's wm size is the panel configuration, not the active
    # coordinate system. The raw pipe must still match the latter exactly.
    need(type(physical) is type(views) is str and physical.isascii() and
         1<=len(physical)<=100 and 80<=len(views)<=180000,"P05_DISPLAY_SIZE_UNWITNESSED")
    dim=r"([1-9][0-9]{2,3})x([1-9][0-9]{2,3})"
    p=re.fullmatch("Physical size: "+dim+r"(?:\nOverride size: "+dim+")?",physical)
    need(p is not None,"P05_DISPLAY_SIZE_UNWITNESSED")
    initial=tuple(map(int,p.groups()[:2]))
    base=tuple(map(int,p.groups()[-2:])) if p[3] is not None else initial
    heads=list(re.finditer(r"(?m)^[ 	]*Display: mDisplayId=([0-9]+) stacks=[0-9]+[ 	]*$",views))
    need(len(heads)==1 and heads[0][1]=="0","P05_DISPLAY_SIZE_UNWITNESSED")
    block=views[heads[0].end():]
    m=re.match(r"\n[ \t]+init="+dim+r" [1-9][0-9]{1,3}dpi(?: base="+dim+
               r" [1-9][0-9]{1,3}dpi)? cur="+dim+r" app="+dim+r" rng="+
               dim+r"-"+dim+r"[ \t]*\n",block)
    need(m is not None and tuple(map(int,m.groups()[:2]))==initial,
         "P05_DISPLAY_SIZE_UNWITNESSED")
    wm_base=tuple(map(int,m.groups()[2:4])) if m[3] is not None else initial
    w,h,aw,ah=map(int,m.groups()[4:8])
    need(wm_base==base and sorted((w,h))==sorted(base) and
         640<=w<=1920 and 360<=h<=1920 and w>h and 16+4*w*h<=8_000_000
         and 500<=aw<=w and 240<=ah<=h,"P05_DISPLAY_SIZE_UNWITNESSED")
    return w,h

class Actor:
    def __init__(self,tv,vod,codec,proof,controls,owned_sha,installed,scope,active,cleanup,
                 capture,pixels,*,clock=time.monotonic,sleep=time.sleep):
        self.tv=tv;self.vod=vod;self.codec=codec;self.proof=proof;self.controls=controls
        self.scope=scope;self.clock=clock;self.sleep=sleep;self.capture_bytes=capture
        self.classify=pixels;self.active=active;self.cleanup=cleanup
        need(scope.engine=="EXO" and scope.episode==vod["EPISODES"][1] and owned_sha==scope.apk
             and installed(tv["shell"],APP)==owned_sha,"P05_ACTOR_APK")
        self.base_tv={**tv,"shell":self.shell}
        self.viewport=None
        self.nonce=secrets.token_hex(8)
        self.installed=installed
        self.snapshot=None; self.scale_keys=0;self.geo_owner=None;self.read_cut=None
        self.last_rail=None
        self.rail_cut=None
    def shell(self,*a,timeout=3,**kw):
        left=self.active-self.clock()
        need(left>.20,"P05_ACTOR_TIMEOUT")
        r=self.tv["shell"](*a,timeout=min(timeout,left-.12),**kw)
        need(self.clock()<self.active,"P05_ACTOR_TIMEOUT")
        return r
    def window(self):
        if self.shell("pidof",APP,timeout=2)!=str(self.scope.pid):return False
        found=self.vod["current_window"](self.base_tv,"VideoActivity")
        if found!=self.scope.wms:return False
        activities=self.shell("dumpsys","activity","activities",timeout=3)
        return R["RESUMED"].findall(activities)==[self.scope.activity]
    def session(self):
        need(self.window(),"P05_ACTOR_WINDOW")
        raw=self.shell("dumpsys","media_session",timeout=3)
        data=self.vod["observed_episode"](raw,self.scope.episode,self.proof)
        if data is None:data=self.vod["observed_episode"](raw,self.scope.episode,self.proof,paused=True)
        need(data is not None and data.owner==(self.scope.pid,self.scope.uid,0)
             and data.record_tag==self.scope.record and data.status in ("PLAYING","PAUSED")
             and data.active is True and type(data.updated) is type(data.position) is int
             and data.updated>0 and data.position>=0 and self.window(),"P05_ACTOR_PLAYER_OWNER")
        out=PILOT["Pub"](self.scope.pid,self.scope.uid,self.scope.activity,self.scope.wms,self.scope.record,
                         self.scope.episode,data.status,data.updated,data.position)
        self.snapshot=(out,data.speed)
        return out
    def full(self):
        if not self.window():return False
        left=self.active-self.clock()
        need(left>.2,"P05_ACTOR_TIMEOUT")
        r=self.controls("OWNED_FULLSCREEN",timeout=min(5.,left-.1))
        return bool(r and self.window())
    def read(self):
        # Don't open a second reader with the same lease file names.
        return self.read_cut()
    def read_rail(self):
        # Compare only typed observed fields, not a replacement process/window.
        need(self.rail_cut is not None and self.clock()<self.rail_cut,"P05_RAIL_AUTO_HIDE_BOUND")
        a,x=self.read_cut("PLAYING")
        seen=self.clock()
        need(seen<self.rail_cut,"P05_RAIL_AUTO_HIDE_BOUND")
        self.last_rail=(adapt_owner(a,R["K"]["Owner"],PILOT["P"]["Owner"]),x,seen)
        return self.last_rail[:2]
    def get_display(self):
        physical=self.shell("wm","size",timeout=2)
        views=self.shell("dumpsys","window","displays",timeout=3)
        return display_size(physical,views)
    def get_viewport_while_paused(self):
        need(self.snapshot is not None and self.snapshot[0].state=="PAUSED" and self.full(),
             "P05_ACTOR_PAUSED_VIEWPORT")
        g=self.get_display()
        target=lambda a:adapt_owner(a,R["K"]["Owner"],GEOM["P"]["Owner"])
        a,ax=self.read(); b,bx=self.read()
        extent=GEOM["two"]((target(a),ax),(target(b),bx),g,True,self.active,self.clock)
        need(self.get_display()==g and self.full(),"P05_ACTOR_PAUSED_VIEWPORT")
        self.viewport=extent
        # This is a semantic layout fingerprint, not an accessibility root ID.
        self.geo_owner=SHUTTER["Owner"](self.scope.pid,self.scope.uid,self.scope.wms,
                    int(extent.owner.root,16),self.scope.record,self.scope.episode,self.scope.engine)
    def anchor_viewport(self):
        need(self.viewport is None and self.session().state=="PAUSED","P05_ACTOR_PAUSED_VIEWPORT")
        self.get_viewport_while_paused()
        return self.geo_owner is not None

    def key(self,code,context):
        valid={
            "FULLSCREEN_PAUSE":("DPAD_CENTER",),"OPEN_RAIL":("MENU",),
            "OWNED_RAIL_NAVIGATION":("DPAD_LEFT","DPAD_RIGHT"),"OWNED_SCALE_WRITE":("DPAD_CENTER",),
            "FULLSCREEN_RESUME":("DPAD_CENTER",),
        }
        need(context in valid and code in valid[context] and self.window(),"P05_ACTOR_KEY_SCOPE")
        want="PAUSED" if context=="FULLSCREEN_RESUME" else "PLAYING"
        p=self.session()
        need(p.state==want,"P05_ACTOR_KEY_PLAYBACK_STATE")
        if context=="OPEN_RAIL":
            need(self.viewport is not None and self.geo_owner is not None and self.full(),
                 "P05_ACTOR_OBSERVED_FULLSCREEN_REQUIRED")
        elif context in ("FULLSCREEN_PAUSE","FULLSCREEN_RESUME"):
            need(self.full(),"P05_ACTOR_KEY_FULLSCREEN")
        last=None
        if context in ("OWNED_SCALE_WRITE","OWNED_RAIL_NAVIGATION"):
            # Use the newest of the stable ordered observations just made by
            # the planner. A redundant full wait-for-idle here can outlive the
            # stock 5s rail and send a media key instead of a control key.
            need(self.last_rail is not None and self.rail_cut is not None
                 and self.clock()<self.rail_cut,"P05_RAIL_AUTO_HIDE_BOUND")
            person,xml,last=self.last_rail
            need((person.pid,person.wms_window,person.activity_record,person.video_session,person.title,person.state)==
                 (p.pid,p.window,p.activity,p.record,p.title,p.state),"P05_ACTOR_KEY_OWNER_CHANGED")
            rail=PILOT["P"]["read"](person,xml)
            if context=="OWNED_SCALE_WRITE":
                need(self.scale_keys==0 and self.allow_write and
                     PILOT["P"]["pick"](rail,"Original") is None,"P05_ACTOR_KEY_NOT_OWNED_SCALE")
                self.scale_keys+=1
            else:
                step=PILOT["P"]["pick"](rail,self.expected)
                need(step is not None and code=="DPAD_"+step[0],"P05_ACTOR_KEY_NOT_ADJACENT")
        need(self.window() and (last is None or self.clock()-last<=1.6),"P05_ACTOR_KEY_OWNER_CHANGED")
        started=self.clock()
        self.last_rail=None
        if last is None:
            self.vod["dpad_key"](self.base_tv,code,"P05_ACTOR_KEY_UNACKNOWLEDGED")
        else:
            # Constant.INTERVAL_HIDE is 5s in stock; keep extra time unused
            # and cap the actual handoff, not just the last XML parse.
            stop=self.rail_cut
            need(stop-started>=.30,"P05_RAIL_AUTO_HIDE_BOUND")
            def timely(*a,timeout=6,**opts):
                left=stop-self.clock()
                need(left>=.28 and self.clock()-last<=1.6,"P05_RAIL_AUTO_HIDE_BOUND")
                r=self.shell(*a,timeout=min(timeout,left-.10),**opts)
                need(self.clock()<stop,"P05_RAIL_AUTO_HIDE_BOUND")
                return r
            self.vod["dpad_key"]({**self.base_tv,"shell":timely},code,"P05_ACTOR_KEY_UNACKNOWLEDGED")
        if context in ("OPEN_RAIL","OWNED_RAIL_NAVIGATION","OWNED_SCALE_WRITE"):
            self.rail_cut=started+RAIL_ACTIVE
        return True
    def wait(self,fn,why,seconds):
        end=min(self.active,self.clock()+seconds)
        while self.clock()<end:
            found=fn()
            if self.clock()<end and found:return found
            self.sleep(.32)
        raise ValueError(why)
    def adjust(self,expected,change):
        need(type(change) is bool and self.read_cut is None,"P05_ACTOR_RELATION")
        self.allow_write=change
        self.expected=expected
        self.read_cut=R["scoped_reader"](self.tv,self.vod,self.proof,apk=self.scope.apk,
           pid=self.scope.pid,uid=self.scope.uid,episode=self.scope.episode,nonce=self.nonce,
           installed=self.installed,limit=self.active,release_limit=self.cleanup,clock=self.clock)
        value,_sample=PILOT["control"](self,expected,write=change,deadline=self.active,clock=self.clock)
        need(self.geo_owner is not None and self.scale_keys==int(change)
             and self.clock()<self.active,"P05_ACTOR_CONTROL_BOUNDARY")
        return value,self.scale_keys
    def poll(self):
        p=self.session()
        need(self.geo_owner is not None and p.state=="PLAYING" and self.snapshot[1]==1,
             "P05_ACTOR_PUBLICATION_NO_PLAYING")
        return SHUTTER["Poll"](self.geo_owner,p.pos,p.updated,self.guest(),1,True)
    def guest(self):return self.codec["guest_tick"](self.shell)
    def still(self,owner,box):
        return (owner==self.geo_owner and self.viewport is not None and box==self.viewport.player
                and self.get_display()==self.viewport.geometry and self.full() and self.get_display()==self.viewport.geometry)
    def capture(self,end):
        return self.capture_bytes(self.viewport.geometry,end)
    def compose(self,mode,cut):
        need(self.viewport is not None and self.geo_owner is not None,"P05_ACTOR_VIEWPORT_NOT_WITNESSED")
        at=self.guest()
        need(type(at) is int and at>0,"P05_ACTOR_GUEST_CLOCK")
        return SHUTTER["run"](self,self.geo_owner,mode,self.viewport.player,
                              lambda data,box:self.classify(data,self.viewport.geometry,box),
                              after=at,wall_cut=cut,now=self.clock,sleep=self.sleep)
