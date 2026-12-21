from dataclasses import replace
import runpy,time,urllib.request
from pathlib import Path
J=runpy.run_path(str(Path(__file__).with_name("journey.py")))
S=J["G"]
L=S["LABELS"];History=S["History"];N=J["NAMES"];test=J["flow"]
class Clock:
 def __init__(self):self.t=time.monotonic()
 def __call__(self):return max(time.monotonic(),self.t)
 def hop(self,by=.3):self.t=self()+by;return self.t
class Fake:
 def __init__(self,mode,origin,clock,j):
  self.mode,self.origin,self.clock,self.j=mode,origin,clock,j
  self.keys=[];self.p="325";self.w="a8a8";self.focus= (L[1] if mode=="from-c" else L[0],"text")
  self.n=0;self.deletes=0
 def pull(self,url,mark):
  start=time.monotonic()
  with urllib.request.urlopen(url,timeout=3) as response:
   body=response.read()
   assert response.status==200 and len(body)==int(response.headers["Content-Length"])
  end=start+1.
  while not self.j.seen(start,mark):
   assert time.monotonic()<end,"fixture did not record genuine completion"
   time.sleep(.002)
 def verified_owned(self):return self.mode!="foreign"
 def save_source(self,name,address):
  self.n+=1
  # Use live time for real HTTP accounting and reset the fake elapsed view.
  self.clock.t=time.monotonic()
  if self.mode!="old-body":
   key,=[k for k,path in J["PATHS"].items() if address==self.origin+path]
   self.pull(address,"CONFIG_"+key);self.pull(self.origin+J["SITES"][key],"SITE_"+key)
  return name,time.monotonic()
 def history_pair(self,mode):
  boxes=(((120,100,390,160),(410,100,460,160)),((120,170,390,230),(410,170,460,230)))
  when=self.clock.hop(.45)
  expected=L if mode=="before" else L[1:]
  role=self.focus if mode=="before" else (L[1],"text")
  if mode=="after" and self.mode=="wrong-survivor":expected=L
  a=History(self.w,self.p,expected,role,boxes if mode=="before" else boxes[:1],when-.25)
  b=replace(a,at=when)
  if self.mode=="changed" and self.focus[1]=="delete":b=replace(b,window="de12")
  return a,b
 def key(self,frame,key):
  self.keys.append(key)
  if key=="DPAD_UP":self.focus=(L[0],"text")
  if key=="DPAD_RIGHT":self.focus=(L[0],"delete")
  if key=="DPAD_CENTER":self.deletes+=1
 def leave_history(self,frame,name):return self.mode!="bad-back"
 def cold_home(self,name):
  time.sleep(max(0,self.clock.t-time.monotonic())+.02)
  self.clock.t=time.monotonic()
  if self.mode=="late-reload":return "626",name,time.monotonic()
  key="A" if self.mode!="wrong-cold" else "B"
  self.pull(self.origin+J["SITES"][key],"SITE_"+key)
  if self.mode!="same-pid":self.p="626"
  self.w="a9a9"
  return self.p,name,time.monotonic()
cases={"ok":("P",3,1),"from-c":("P",3,1),"foreign":("A05_HISTORY_RUNNER_SCOPE",0,0),
       "old-body":("A05_HISTORY_SOURCE_NOT_SEEDED",0,0),"changed":("A05_HISTORY_OWNER_OR_SHAPE",1,0),
       "wrong-survivor":("A05_HISTORY_SURVIVOR_NOT_WITNESSED",1,1),"bad-back":("A05_HISTORY_DID_NOT_RETURN_NORMALLY",2,1),
       "wrong-cold":("A05_HISTORY_COLD_SOURCE_SCOPE",2,1),"same-pid":("A05_HISTORY_COLD_SOURCE_SCOPE",2,1),
       "late-reload":("A05_HISTORY_COLD_SOURCE_SCOPE",2,1)}
for mode,(expect,count,deletions) in cases.items():
 with J["fixture"]() as (origin,j):
  clock=Clock();d=Fake(mode,origin,clock,j);stages=[]
  try:
   test(d,origin,j,stages.append,deadline=clock()+900.,clock=clock)
   result="P"
  except ValueError as e:result=str(e)
  assert (result,len(stages),d.deletes)==(expect,count,deletions),(mode,result,stages,d.deletes)
print("A05_HISTORY_SELECTIVE_DELETE_JOURNEY 10/10 REAL_LOOPBACK_FAKE_GUEST")
