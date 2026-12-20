"""Exercised using the exact public stock clock parser and finite staged protocol."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
import hashlib, runpy
M=runpy.run_path("dual-case.py")
C=runpy.run_path("../tv-ci-vod-codec.py")
W=M["CUES"]
S=M["Scope"]
happy=S(1,30,"arm64-v8a",True,True,"1"*64,"2"*64)
for extra in ({"attempt":2},{"abi":"armeabi-v7a"},{"sdk":28},{"armed":False},{"disposable":False},
              {"stock_sha":"wrong"},{"helper_sha":"1"*64},{"attempt":True}):
 assert not M["admits"](replace(happy,**extra),800.,now=0.,only_loopback=lambda:True)
assert not M["admits"](happy,624.9,now=0.,only_loopback=lambda:True)
assert not M["admits"](happy,800.,now=0.,only_loopback=lambda:False)
assert M["admits"](happy,800.,now=0.,only_loopback=lambda:True)
raw=M["pinned"](Path("dual-distinct-glyphs.mkv"),M["E02"])
assert hashlib.sha256(raw).hexdigest()==M["E02"][1]
def media(t,**update):
 p=dict(owner=(461,10297,0),record_tag="exact-episode",active=True,status="PLAYING",title="TITLE_MATCH",
        speed=1.,position=t-10000,updated=t)
 return NS(**(p|update))
def wire(probe, returncode=0):
 return NS(stdout="INSTRUMENTATION_STATUS: probe="+probe+"\nINSTRUMENTATION_STATUS_CODE: 1\n"+
           "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n",returncode=returncode)
class Faux:
 def __init__(self,error=None):
  self.window="player-1";self.index=0;self.error=error;self.clock=100.;self.chrono=30000;self.calls=[]
 def before_phase(self):return media(self.chrono,title="TITLE_OTHER" if self.error=="OTHER" else "TITLE_MATCH")
 def open_settings(self):
  self.calls.append("gear");self.window="settings-77"
  return "another-settings" if self.error=="DIALOG" else self.window
 def current_window(self):return self.window
 def instrument(self,mode,cap):
  self.calls.append(mode)
  assert cap==15 and mode==M["UI"][M["MODES"][self.index]][0]
  probe=M["UI"][M["MODES"][self.index]][1]
  return wire("P08_DUAL_REMOTE_NO_ROUTE" if self.error=="NO_ACTION" else probe)
 def same_playing(self,s):return self.error!="PID"
 def close_settings(self,dialog,main):
  self.calls.append("back_settings")
  assert dialog==self.window and main=="player-1"
  self.window=main;return self.error!="BACK"
 def capture(self,variant,mode,cut):
  self.calls.append("frames")
  t=self.chrono
  assert variant==M["UI"][mode][2] and cut-self.clock>20
  p,e,q,r=t+1000,t+1100,t+2200,t+2300
  if self.error=="HARD_CLOCK":r=t+9900
  kind=W["MODES"][mode] if self.error!="GLYPH" else "UPPER_ONLY"
  pair=wire(f"DUAL_SYNTHETIC_PAIR;{kind};{p},{e},{q},{r}")
  S=W["Sample"]
  vals=(S(t+860,t+890,t/1000+.9,media(t+700)),S(t+1250,t+1300,t/1000+1.3,media(t+1200)),
        S(t+2100,t+2140,t/1000+2.14,media(t+2000)),S(t+2400,t+2440,t/1000+2.44,media(t+2300)))
  if self.error=="FROZEN":vals=tuple(replace(f,media=media(t+800)) for f in vals)
  if self.error=="SECOND" and self.index==1:pair=wire("P08_DUAL_OPTICAL_GLYPH_UNWITNESSED")
  self.index+=1;self.clock+=8.;self.chrono=t+6700
  return pair,vals,t+10000
 def normal_exit(self,census):
  self.calls.append("back_player")
  return self.window==census and self.error!="RELEASE"
def run(f):
 out=[]
 try:
  result=M["journey"](f,out.append,cut=600.,uid=10297,pid=461,codec=C,origin=media(29000),
                      census="player-1",run_clock=lambda:f.clock)
  return out,result
 except ValueError as error:return out,str(error)
f=Faux();out,done=run(f)
assert out==list(M["STEPS"]) and done is True and f.calls.count("back_player")==1
for cut,npassed,call in (
 ("DIALOG",0,"gear"),("OTHER",0,None),("PID",0,"P08_DUAL_READ_DEFAULT"),
 ("NO_ACTION",0,"P08_DUAL_READ_DEFAULT"),("BACK",0,"back_settings"),
 ("GLYPH",0,"frames"),("FROZEN",0,"frames"),("HARD_CLOCK",0,"frames"),
 ("SECOND",1,"frames"),("RELEASE",3,"back_player")
):
 f=Faux(cut);out,reason=run(f)
 assert len(out)==npassed and reason is not True and (f.calls[-1] if f.calls else None)==call,(cut,out,reason)
print("P08_DUAL_ORDINARY_STOCK_JOURNEY synthetic host 1 complete / 10 failure prefixes; 11 admission gates; no Android")
