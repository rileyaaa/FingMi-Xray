"""Ordinary DPAD / read-only controls adapter for the private aspect journey.

A supplied TV actor must already have verified that this is the disposable,
stock-signed, API30 ARM64 install with the original permitted WholeProof.
"""
from pathlib import Path
from runpy import run_path
from dataclasses import dataclass
from hashlib import sha256
import re,time

D=Path(__file__).parent
PILOT=run_path(str(D/"ordinary-scale-pilot.py"))
R=run_path(str(D/"scoped-rail-read.py"))
WIRE=run_path(str(D/"compact-aspect-wire.py"))
SHUTTER=run_path(str(D/"owned-shutter.py"))
APP="com.fongmi.android.tv"
@dataclass(frozen=True)
class Bounds:
    geometry:tuple
    viewport:tuple
    player:tuple

def need(ok,why):
    if not ok:raise ValueError(why)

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
        self.installed=installed
        self.snapshot=None; self.scale_keys=0;self.geo_owner=None;self.adjusted=False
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
    def compact_packet(self,mode,timeout):
        need(mode in WIRE["MODES"] and self.window(),"P05_ACTOR_COMPACT_SCOPE")
        left=self.active-self.clock()
        need(left>=timeout+.2,"P05_ACTOR_TIMEOUT")
        value=self.controls(mode,timeout=timeout)
        need(type(value) is tuple and len(value)==7 and value[0]==mode and
             self.window() and self.clock()<self.active,"P05_ACTOR_COMPACT_WINDOW")
        return value
    def get_display(self):
        physical=self.shell("wm","size",timeout=2)
        views=self.shell("dumpsys","window","displays",timeout=3)
        return display_size(physical,views)
    def get_viewport_while_paused(self):
        need(self.snapshot is not None and self.snapshot[0].state=="PAUSED" and self.full(),
             "P05_ACTOR_PAUSED_VIEWPORT")
        g=self.get_display()
        m,original,destination,keys,sent,vp,video=self.compact_packet(WIRE["VIEW"],4.0)
        need((original,destination,keys,sent)==("","",0,0) and
             vp[2]<=g[0] and vp[3]<=g[1] and WIRE["contains"](vp,video) and
             self.get_display()==g and self.session().state=="PAUSED" and self.full(),
             "P05_ACTOR_PAUSED_VIEWPORT")
        self.viewport=Bounds(g,vp,video)
        # Semantic binding, not an Android cross-instrumentation root token.
        # ScaleReader itself requires the same platform node + scope twice.
        identifier=int(sha256(repr((g,vp,video)).encode("ascii")).hexdigest()[:12],16)
        self.geo_owner=SHUTTER["Owner"](self.scope.pid,self.scope.uid,self.scope.wms,
                    identifier,self.scope.record,self.scope.episode,self.scope.engine)
    def anchor_viewport(self):
        need(self.viewport is None and self.session().state=="PAUSED","P05_ACTOR_PAUSED_VIEWPORT")
        self.get_viewport_while_paused()
        return self.geo_owner is not None

    def key(self,code,context):
        allowed={"FULLSCREEN_PAUSE":"PLAYING","FULLSCREEN_RESUME":"PAUSED"}
        need(code=="DPAD_CENTER" and context in allowed and self.window() and
             self.session().state==allowed[context] and self.full() and self.window(),
             "P05_ACTOR_KEY_FULLSCREEN")
        self.vod["dpad_key"](self.base_tv,code,"P05_ACTOR_KEY_UNACKNOWLEDGED")
        return True
    def compact(self,expected,write):
        admitted={("Original",False):WIRE["ORIGINAL"],("Original",True):WIRE["SET_FILL"],
                  ("Fill",False):WIRE["FILL"]}
        need((expected,write) in admitted and type(write) is bool and self.viewport is not None
             and self.geo_owner is not None and self.scale_keys==0 and
             self.session().state=="PLAYING" and self.snapshot[1]==1 and self.full(),
             "P05_ACTOR_COMPACT_PLAYING")
        begin=self.guest()
        packet=self.compact_packet(admitted[(expected,write)],8.6)
        finish=self.guest()
        _,original,destination,count,sent,vp,video=packet
        need(type(begin) is type(finish) is int and 0<begin<finish and
             original==expected and destination==("Fill" if write else expected) and
             count==int(write) and (begin<=sent<=finish if write else sent==0) and
             (vp,video)==(self.viewport.viewport,self.viewport.player) and
             self.session().state=="PLAYING" and self.snapshot[1]==1 and self.full(),
             "P05_ACTOR_COMPACT_EVIDENCE")
        self.scale_keys=count
        return destination
    def wait(self,fn,why,seconds):
        end=min(self.active,self.clock()+seconds)
        while self.clock()<end:
            found=fn()
            if self.clock()<end and found:return found
            self.sleep(.32)
        raise ValueError(why)
    def adjust(self,expected,change):
        need(type(change) is bool and not self.adjusted,"P05_ACTOR_RELATION")
        self.adjusted=True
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
