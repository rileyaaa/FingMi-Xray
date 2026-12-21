"""A05 exact ownership and D-pad Settings/History adapter. No UI bypass or table writes."""
from pathlib import Path
import re,runpy,time,xml.etree.ElementTree as ET
D=Path(__file__).resolve().parent
J=runpy.run_path(str(D/"journey.py"))
G=J["G"];APP=G["APP"];NAMES=J["NAMES"];PATHS=J["PATHS"]
UPDOWN=("DPAD_UP","DPAD_DOWN");LR=("DPAD_LEFT","DPAD_RIGHT")
BASE=D.parent
N=runpy.run_path(str(BASE/"v09-local/normal.py"))
OwnedSnapshot=runpy.run_path(str(D/"bounded-snapshot.py"))["viewer"](N["Normal"],N["locally_scoped"])
V=runpy.run_path(str(BASE/"tv-ci-vod.py"))
BLANK={"","Please enter the config…","請輸入配置…","请输入配置…"}
LOOP=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})")
SHA=re.compile(r"[a-f0-9]{64}")
class Stock:
 def __init__(self,tv,origin,deadline,cmd_identity,verified,ledger):
  J["check"](LOOP.fullmatch(origin) and int(origin.rsplit(":",1)[1])<=65535
       and 610<=deadline-time.monotonic()<=1120 and callable(cmd_identity) and verified is True and type(ledger) is J["Journal"],
       "A05_STOCK_BOUNDARY")
  self.tv=tv;self.sh=tv["shell"];self.start=tv["start"];self.wait=tv["wait"]
  self.origin=origin;self.cut=deadline;self.identity=cmd_identity;self.name="FongMi-Xray";self.ledger=ledger
  self.addresses={v:origin+PATHS[k] for k,v in NAMES.items()}
  self.p=self.get_pid()
  self.active=None;self.config_cut=time.monotonic();self.history_cut=None;self.settings_win=None
  self.D=OwnedSnapshot(tv,V,int(self.p),deadline)
 def get_pid(self):
  p=self.sh("pidof",APP,timeout=3)
  J["check"](type(p) is str and G["PID"].fullmatch(p),"A05_STOCK_PID")
  return p
 def verified_owned(self):
  return self.identity() is True and self.D.token() is not None and self.D.token()[0]=="HomeActivity"
 def setting(self):
  d=self.D; d.phase="HOME"; owner=d.until(lambda:d.token(),"A05_STOCK_HOME")
  J["check"](owner[0]=="HomeActivity","A05_STOCK_HOME")
  def home():
   r=d.snap("HomeActivity")
   return V["home_state"](r[1],source=self.name) if r and r[0]==owner[1] else None
  x=d.until(home,"A05_STOCK_HOME_MENU")
  for _ in range(7):
   J["check"](home()==x and x.focus in (*x.roles,"title") and "setting" in x.roles,"A05_STOCK_HOME_FOCUS")
   if x.focus=="setting":
    d.key(*owner,"DPAD_CENTER");break
   if x.focus=="title":k="DPAD_DOWN";wanted=x.roles[0]
   else:
    current=x.roles.index(x.focus);target=x.roles.index("setting");del_=1 if target>current else -1
    wanted=x.roles[current+del_];k=LR[1 if del_>0 else 0]
   d.key(*owner,k)
   x=d.until(lambda:r if (r:=home()) and r.focus==wanted else None,"A05_STOCK_HOME_ADJACENCY",5)
  else:raise ValueError("A05_STOCK_HOME_SETTINGS_MISSING")
  s=d.until(lambda:r if (r:=d.token()) and r[0]=="SettingActivity" and r[1]!=owner[1] else None,"A05_STOCK_SETTINGS")
  return owner[1],s[1]
 def surface(self,win,ids,*,require=None):
  r=self.D.snap("SettingActivity")
  if not r or r[0]!=win:return None
  nodes=r[1]; present={}
  for name in ids:
   item=N["resource"](nodes,name)
   if item is None or not N["focusable"](item) or item.get("clickable")!="true":return None
   present[name]=item
  active=N["one"](n for n in nodes if n.get("focused")=="true" and N["focusable"](n))
  current=N["one"](k for k,v in present.items() if v is active)
  if current is None or (require is not None and current!=require):return None
  return current,tuple((k,N["bounds"](v),N["named"](v)) for k,v in present.items())
 def choose(self,win,ids,dest):
  driver=self.D
  driver.phase="EDITOR" if ids==("text","positive") else "SETTING"
  r=driver.until(lambda:self.surface(win,ids),"A05_STOCK_SETTING_ROLE")
  J["check"](self.surface(win,ids)==r and dest in ids,"A05_STOCK_SETTING_CHANGED")
  for _ in range(len(ids)):
   if r[0]==dest:break
   a,b=ids.index(r[0]),ids.index(dest)
   step=1 if b>a else -1
   wanted=ids[a+step]
   direction=(UPDOWN if ids==("text","positive") else LR)[int(step>0)]
   driver.key("SettingActivity",win,direction)
   r=driver.until(lambda:self.surface(win,ids,require=wanted),"A05_STOCK_SETTING_NO_MOVE",6)
   J["check"](self.surface(win,ids)==r,"A05_STOCK_SETTING_CHANGED")
  J["check"](r[0]==dest,"A05_STOCK_SETTING_NOT_ADJACENT")
  driver.key("SettingActivity",win,"DPAD_CENTER")
 def itext(self,win):
  self.D.phase="EDITOR"
  r=self.D.snap("SettingActivity")
  if not r or r[0]!=win:return None
  n=N["resource"](r[1],"text")
  if n is None or n.get("focused")!="true" or n.get("class")!="android.widget.EditText" or not N["focusable"](n):
   return None
  return (N["named"](n),N["bounds"](n))
 def apply_text(self,dialog,url,prior):
  D=self.D
  def exactly(options):
   x=D.until(lambda:v if (v:=self.itext(dialog)) is not None and v[0] in options else None,"A05_STOCK_EDITOR_VALUE")
   J["check"](self.itext(dialog)==x and D.token()==("SettingActivity",dialog),"A05_STOCK_EDITOR_CHANGED")
   return x
  exactly(BLANK if prior is None else {prior})
  if prior is not None:
   J["check"](prior in self.addresses.values() and 15<=len(prior)<=96,"A05_STOCK_COPY_OLD_VALUE")
   out=self.sh("input","keyevent","KEYCODE_MOVE_END",*(["KEYCODE_DEL"]*len(prior)),timeout=9,check=False)
   J["check"](out.returncode==0 and not out.stdout.strip(),"A05_STOCK_CLEAR_NOT_ACKNOWLEDGED")
   exactly(BLANK)
  out=self.sh("input","text","h",timeout=4,check=False)
  J["check"](out.returncode==0 and not out.stdout.strip(),"A05_STOCK_PREFIX_NOT_ACKNOWLEDGED")
  exactly({"http://"})
  out=self.sh("input","text",url[7:],timeout=4,check=False)
  J["check"](out.returncode==0 and not out.stdout.strip(),"A05_STOCK_ADDRESS_NOT_ACKNOWLEDGED")
  exactly({url})
 def home_seen(self,expected):
  if self.D.phase!="COLD_HOME":self.D.phase="HOME"
  q=self.D.snap("HomeActivity")
  if not q:return None
  title=N["resource"](q[1],"title")
  if title is None or N["named"](title)!=expected:return None
  return q[0]
 def save_source(self,name,url):
  J["check"](name in self.addresses and self.addresses[name]==url and url!=self.active,
       "A05_STOCK_INPUT_SCOPE")
  home,setting=self.setting()
  self.choose(setting,("vod",),"vod")
  editor=self.D.until(lambda:o if (o:=self.D.token()) and o[0]=="SettingActivity" and o[1]!=setting else None,"A05_STOCK_EDITOR")
  self.apply_text(editor[1],url,self.active)
  selected=time.monotonic()
  target,=[k for k,v in NAMES.items() if name==v]
  self.choose(editor[1],("text","positive"),"positive")
  def stored():
   self.D.phase="SETTING"
   q=self.D.snap("SettingActivity")
   n=N["resource"](q[1],"vodUrl") if q and q[0]==setting else None
   return n is not None and N["named"](n)==url
  self.D.until(stored,"A05_STOCK_SETTING_ACTIVE")
  J["check"](stored(),"A05_STOCK_SETTING_ACTIVE_CHANGED")
  self.D.key("SettingActivity",setting,"BACK")
  self.D.until(lambda:self.home_seen(name) is not None and self.ledger.own(selected,time.monotonic(),target),
       "A05_STOCK_SITE_HOME_CATALOG_NOT_WITNESSED",16)
  self.active=url;self.name=name
  return name,time.monotonic()
 def history_pair(self,mode):
  if self.history_cut is None:
   _,self.settings_win=self.setting()
   self.history_cut=time.monotonic()
   self.choose(self.settings_win,("vod","vodHome","vodHistory"),"vodHistory")
  self.D.phase="HISTORY"
  def read():
   q=self.D.snap("SettingActivity")
   if q is None or q[0]==self.settings_win:return None
   # Normal stocks snapshots already prove exact package/owner and do not retain exported XML.
   head=N["one"](n for n in q[1] if not any(n is k for g in q[1] for k in g.findall("node")))
   if head is None:return None
   top=ET.Element("hierarchy");top.append(head)
   return G["read"](ET.tostring(top,encoding="unicode"),window=q[0],pid=self.p,
       settings_window=self.settings_win,since=self.history_cut,at=time.monotonic(),
       mode=mode,exact_labels=self.addresses)
  a=self.D.until(read,"A05_STOCK_OWNED_HISTORY",8)
  time.sleep(.2)
  b=self.D.until(read,"A05_STOCK_OWNED_HISTORY",6)
  J["check"](G["stable"](a,b),"A05_STOCK_HISTORY_MOVED")
  return a,b
 def key(self,frame,key):
  J["check"](self.history_cut is not None and frame.pid==self.p,
       "A05_STOCK_HISTORY_WRONG_PID")
  self.D.key("SettingActivity",frame.window,key)
 def leave_history(self,frame,name):
  self.key(frame,"BACK")
  J["check"](self.D.until(lambda:self.D.token()==("SettingActivity",self.settings_win),
       "A05_STOCK_HISTORY_BACK")==True,"A05_STOCK_SETTINGS_RETURN")
  self.D.key("SettingActivity",self.settings_win,"BACK")
  result=self.D.until(lambda:self.home_seen(name),"A05_STOCK_HOME_RETURN")
  self.history_cut=None;self.settings_win=None
  return result is not None
 def cold_home(self,name):
  J["check"](self.identity() is True and self.home_seen(name) and self.name==name
      and self.active==self.addresses[name],"A05_STOCK_COLD_SCOPE")
  old=self.p
  self.sh("am","force-stop",APP,timeout=6)
  self.wait(lambda:not self.sh("pidof",APP,timeout=3,check=False).stdout.strip(),"A05_STOCK_COLD_OLD_PID",7)
  fresh=time.monotonic()
  new=self.start()
  J["check"](type(new) is str and G["PID"].fullmatch(new) and new!=old and new==self.get_pid(),
       "A05_STOCK_COLD_NEW_PID")
  self.p=new;self.D=OwnedSnapshot(self.tv,V,int(new),self.cut);self.D.phase="COLD_HOME"
  self.D.until(lambda:self.home_seen(name) and self.ledger.own(fresh,time.monotonic(),"A",config_required=False),
       "A05_STOCK_COLD_HOME_CATALOG_NOT_WITNESSED",16)
  return self.p,name,time.monotonic()
