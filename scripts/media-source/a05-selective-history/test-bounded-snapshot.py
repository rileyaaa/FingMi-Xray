import runpy,time,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from urllib.request import urlopen
import xml.etree.ElementTree as ET

D=Path(__file__).resolve().parent
N=runpy.run_path(str(D/"bounded-snapshot.py"))
X=runpy.run_path(str(D.parent/"v09-local/normal.py"))
P=runpy.run_path(str(D/"stock.py"))
APP=X["PKG"]

def wms(win,role,*,p=APP,user="0",absolute=False):
 return f"  mCurrentFocus=Window{{{win} u{user} {p}/"+(p if absolute else "")+f".ui.activity.{role}}}"

def node(parent,name,bounds,*,class_="",text="",focus=False,action=False):
 return ET.SubElement(parent,"node",{"package":APP,"resource-id":APP+":id/"+name if name else "",
  "enabled":"true","bounds":bounds,"class":class_,"text":text,"focused":str(focus).lower(),
  "focusable":str(action).lower(),"clickable":str(action).lower(),"visible-to-user":"true"})

def settings():
 root=ET.Element("hierarchy"); panel=node(root,"","[0,0][600,380]")
 node(panel,"text","[0,0][100,30]",text="http://")
 return ET.tostring(root,encoding="unicode")

def home(source="FongMi-Xray"):
 root=ET.Element("hierarchy"); panel=node(root,"","[0,0][600,380]")
 node(panel,"title","[10,10][320,30]",text=source)
 grid=node(panel,"recycler","[0,40][600,380]")
 row=node(grid,"row_content","[10,62][579,300]",class_="androidx.leanback.widget.HorizontalGridView")
 for i,t in enumerate(("Vod","Setting")):
  x=20+i*105
  card=node(row,"",f"[{x},66][{x+100},190]",focus=i==1,action=True)
  node(card,"text",f"[{x+10},102][{x+90},148]",text=t)
 return ET.tostring(root,encoding="unicode")

class Device:
 def __init__(self,mode,stage="settings"):
  self.mode,self.stage=mode,stage
  self.reads,self.keys,self.transport=[],[],[]
  self.p="732"
  self.tv={"shell":self.shell,"Stop":ValueError,"wait":self.wait}
 def wait(self,probe,why,seconds):
  for _ in range(3):
   if v:=probe():return v
  raise ValueError(why)
 def shell(self,*argv,timeout,check=True):
  self.transport.append(argv)
  if argv==("pidof",APP):return self.p
  if argv==("dumpsys","window"):
   if self.stage=="home":return wms("ab12","HomeActivity")
   data={"self":wms("ab12","SettingActivity"),"home":wms("ab13","HomeActivity"),"other":wms("ab13","SearchActivity"),
      "foreign-activity":wms("ab13","SettingActivity",p="org.external.other"),
      "other-user":wms("ab13","SettingActivity",user="10"),
      "ambiguous":wms("ab13","SettingActivity")+"\n"+wms("ab19","SettingActivity"),
      "no-window":"mCurrentFocus=null","owner":wms("ab19" if len(self.reads) else "ab13","SettingActivity")}
   return data.get(self.mode,wms("ab13","SettingActivity",absolute=True))
  if argv==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
   assert self.stage=="home";self.keys.append("OK");self.stage="settings"
   if self.mode=="changed-pid":self.p="733"
   return NS(stdout="",returncode=0)
  assert argv[:2]==("sh","-c")
  self.reads.append((self.stage,timeout)); assert not check
  if self.mode=="host-hung" or (self.mode=="slow" and timeout<=11.2):raise ValueError("ADB_SHELL_TIMEOUT")
  if self.stage=="home":return NS(stdout=home(),returncode=0)
  payload={"idle":"A05_ANDROID_IDLE","null":"A05_ANDROID_NO_ROOT","missing":"A05_TREE_MISSING",
    "broken":"<hierarchy>bad</h>","foreign":settings().replace(APP,"some.other")}
  return NS(stdout=payload.get(self.mode,settings()),returncode=0)

def install(device,which="new",budget=800):
 base=X["Normal"]
 if which=="new":base=N["viewer"](base,X["locally_scoped"])
 ob=base(device.tv,P["V"],732,time.monotonic()+budget)
 ob.phase="EDITOR"
 s=P["Stock"].__new__(P["Stock"]);s.D=ob;s.name="FongMi-Xray"
 return s

class Tests(unittest.TestCase):
 def test_exact_normal_token_cannot_recognize_settings_but_a05_can(self):
  d=Device("normal")
  self.assertIsNone(install(d,"old").D.token())
  self.assertEqual(install(d).D.token(),("SettingActivity","ab13"))
  self.assertEqual(d.keys,[]);self.assertEqual(d.reads,[])
 def test_same_actual_stock_setting_and_real_vod_home_parser(self):
  # Same synthetic ADB transport, real Stock.setting and legacy V09 token.
  # The old actual predicate fails *after* one ordinary D-pad OK.
  d=Device("normal","home")
  old=install(d,"old")
  with self.assertRaisesRegex(ValueError,"^A05_STOCK_SETTINGS$"):
   old.setting()
  self.assertEqual(d.keys,["OK"]);self.assertEqual(d.reads,[("home",11),("home",11)])
  d=Device("normal","home")
  new=install(d)
  self.assertEqual(new.setting(),("ab12","ab13"))
  self.assertEqual(d.keys,["OK"]);self.assertEqual(d.reads,[("home",15),("home",15)])
  new.D.phase="SETTING";self.assertEqual(new.D.snap("SettingActivity")[0],"ab13")
 def test_rejected_next_owners_do_not_emit_fallback_or_second_key(self):
  for fault in ("self","home","other","foreign-activity","other-user","ambiguous","no-window","changed-pid"):
   with self.subTest(fault=fault):
    d=Device(fault,"home")
    s=install(d)
    with self.assertRaisesRegex(ValueError,"^A05_STOCK_SETTINGS$"):s.setting()
    self.assertEqual(d.keys,["OK"]);self.assertEqual(d.reads,[("home",15),("home",15)])
 def test_same_latency_old_loses_capture_bounded_new_keeps_only_exact_owned(self):
  d=Device("slow","home")
  with self.assertRaisesRegex(ValueError,"V09_SNAPSHOT_ADB_TIMEOUT"):install(d,"old").D.snap("HomeActivity")
  d=Device("slow")
  self.assertEqual(install(d).D.snap("SettingActivity")[0],"ab13")
  self.assertEqual(d.reads,[("settings",15)])
 def test_finite_boundary_no_raw_and_no_foreign_window_success(self):
  cases={"idle":"ANDROID_NOT_IDLE","null":"ANDROID_NULL_ROOT","missing":"TREE_MISSING","broken":"TREE_UNWITNESSED",
    "foreign":"TREE_SCOPE","owner":"OWNER_CHANGED","host-hung":"HOST_UI_DUMP_TIMEOUT"}
  for kind,cause in cases.items():
   with self.subTest(kind=kind):
    d=Device(kind)
    with self.assertRaisesRegex(ValueError,"^A05_EDITOR_"+cause+"$"):install(d).D.snap("SettingActivity")
    self.assertEqual(d.reads,[("settings",15)]);self.assertEqual(d.keys,[])
 def test_tight_budget_never_reads_or_sends(self):
  d=Device("normal")
  with self.assertRaisesRegex(ValueError,"V09_TIME_BUDGET"):install(d,budget=25).D.snap("SettingActivity")
  self.assertEqual(d.transport,[])
class FullStock:
 def __init__(self,origin,expect):
  self.origin,self.expect=origin,expect
  self.stage,self.pid,self.epoch="home","732","ab"
  self.active="";self.title="FongMi-Xray";self.editor=""
  self.history=[];self.focus="vod";self.hot="";self.keys=[]
  self.proof=[];self.http=[]
  self.tv={"shell":self.shell,"Stop":ValueError,"wait":self.wait,"start":self.start}
 def wait(self,fn,why,seconds):
  for _ in range(3):
   if (q:=fn()):return q
   time.sleep(.04)  # emulate ordinary poll yielding to fixture's post-flush journal
  raise ValueError(why)
 def start(self):
  assert self.stage=="stopped" and self.active==self.origin+P["PATHS"]["A"]
  self.stage,self.pid,self.epoch="home","809","bc"
  self.fetch("A",site=True)
  return self.pid
 def fetch(self,k,*,site):
  path=(P["J"]["SITES"] if site else P["PATHS"])[k]
  with urlopen(self.origin+path,timeout=2) as response:
   assert response.status==200 and len(response.read())==int(response.headers["Content-Length"])
  self.http.append((k,"SITE" if site else "CONFIG"))
 def xml(self):
  if self.stage=="home":return home(self.title)
  assert self.stage in ("settings","editor","history")
  h=ET.Element("hierarchy")
  panel=node(h,"","[0,0][600,520]")
  if self.stage=="settings":
   for i,name in enumerate(("vod","vodHome","vodHistory")):
    x=12+i*160
    node(panel,name,f"[{x},60][{x+140},115]",action=True,focus=name==self.focus)
   node(panel,"vodUrl","[14,126][465,180]",text=self.active)
  elif self.stage=="editor":
   node(panel,"text","[12,60][515,120]",action=True,focus=self.focus=="text",
        class_="android.widget.EditText",text=self.editor)
   node(panel,"positive","[230,154][370,215]",action=True,focus=self.focus=="positive")
  else:
   table=node(panel,"recycler","[18,60][544,350]")
   active_read=list(self.history)
   if self.expect=="unexpected-history" and self.epoch=="ab":active_read.append("A")
   for i,k in enumerate(active_read):
    y=70+i*68;row=node(table,"",f"[25,{y}][538,{y+60}]")
    node(row,"text",f"[28,{y+2}][453,{y+57}]",action=True,
        focus=self.hot==(k,"text"),text=self.origin+P["PATHS"][k])
    node(row,"delete",f"[472,{y+2}][525,{y+57}]",action=True,focus=self.hot==(k,"delete"))
  return ET.tostring(h,encoding="unicode")
 def shell(self,*p,timeout,check=True):
  if p==("pidof",APP):
   return self.pid if check else NS(stdout=self.pid,returncode=0 if self.pid else 1)
  if p==("dumpsys","window"):
   n={"home":"12","settings":"13","editor":"14","history":"15"}[self.stage]
   return wms(self.epoch+n,"HomeActivity" if self.stage=="home" else "SettingActivity")
  if p[:2]==("sh","-c"):
   assert timeout==15 and not check
   if self.stage=="history":time.sleep(.16)
   return NS(stdout=self.xml(),returncode=0)
  if p==("am","force-stop",APP):
   assert self.stage=="home";self.stage="stopped";self.pid=""
   return ""
  if p[:2]==("input","text"):
   assert self.stage=="editor" and self.focus=="text"
   self.editor="http://" if p[2]=="h" else self.editor+p[2]
   return NS(stdout="",returncode=0)
  if p[:3]==("input","keyevent","KEYCODE_MOVE_END"):
   assert self.stage=="editor" and self.focus=="text" and p[3:]==tuple(["KEYCODE_DEL"]*len(self.editor))
   self.editor="";return NS(stdout="",returncode=0)
  assert p[:3]==("input","dpad","keyevent"),p
  key=p[3].removeprefix("KEYCODE_")
  self.keys.append((self.stage,key))
  if self.stage=="home":
   assert key=="DPAD_CENTER";self.stage,self.focus="settings","vod"
  elif self.stage=="settings":
   line=("vod","vodHome","vodHistory")
   if key=="BACK":self.stage="home"
   elif key=="DPAD_RIGHT":self.focus=line[line.index(self.focus)+1]
   elif key=="DPAD_CENTER" and self.focus=="vod":
    self.stage,self.focus,self.editor="editor","text",self.active
   elif key=="DPAD_CENTER" and self.focus=="vodHistory":
    assert self.history;self.stage="history";self.hot=(self.history[0],"text")
   else:raise AssertionError(key)
  elif self.stage=="editor":
   if key=="DPAD_DOWN":assert self.focus=="text";self.focus="positive"
   else:
    assert key=="DPAD_CENTER" and self.focus=="positive"
    k,=[k for k in P["NAMES"] if self.editor==self.origin+P["PATHS"][k]]
    if self.active:
     prior,=[z for z in P["NAMES"] if self.active==self.origin+P["PATHS"][z]]
     self.history.insert(0,prior)
    self.active,self.title=self.editor,P["NAMES"][k]
    self.stage="settings";self.fetch(k,site=False);self.fetch(k,site=True)
  else:
   assert self.stage=="history"
   if key=="DPAD_RIGHT":
    assert self.hot==("B","text") and self.history==["B","C"]
    self.hot=("B","delete")
   elif key=="DPAD_CENTER":
    assert self.hot==("B","delete");self.history.remove("B");self.hot=("C","text")
   elif key=="BACK":self.stage,self.focus="settings","vodHistory"
   else:raise AssertionError(key)
  return NS(stdout="",returncode=0)

class Journey(unittest.TestCase):
 def test_actual_stock_and_fixture_cross_home_settings_edits_delete_and_cold_ownership(self):
  j=P["J"]
  with j["fixture"]() as (origin,ledger):
   d=FullStock(origin,"normal")
   cut=time.monotonic()+950.
   s=P["Stock"](d.tv,origin,cut,lambda:True,True,ledger)
   self.assertTrue(j["flow"](s,origin,ledger,d.proof.append,deadline=cut))
   self.assertEqual(d.proof,list(j["PHASES"]))
   self.assertEqual(d.history,["C"]);self.assertEqual(d.pid,"809");self.assertEqual(d.stage,"home")
   self.assertEqual(d.title,P["NAMES"]["A"])
   self.assertEqual(d.http,[("C","CONFIG"),("C","SITE"),("B","CONFIG"),("B","SITE"),("A","CONFIG"),("A","SITE"),("A","SITE")])
   self.assertEqual([k for st,k in d.keys if st=="history"],["DPAD_RIGHT","DPAD_CENTER","BACK","BACK"])
 def test_unexpected_active_row_is_not_edited_by_real_stock(self):
  j=P["J"]
  with j["fixture"]() as (origin,ledger):
   d=FullStock(origin,"unexpected-history")
   cut=time.monotonic()+950.
   s=P["Stock"](d.tv,origin,cut,lambda:True,True,ledger)
   with self.assertRaisesRegex(ValueError,"^A05_STOCK_OWNED_HISTORY$"):
    j["flow"](s,origin,ledger,d.proof.append,deadline=cut)
   self.assertEqual(d.proof,[j["PHASES"][0]])
   self.assertEqual(d.history,["B","C"]);self.assertEqual(d.pid,"732")
   self.assertFalse([k for st,k in d.keys if st=="history"])

if __name__=="__main__":unittest.main(verbosity=2)
