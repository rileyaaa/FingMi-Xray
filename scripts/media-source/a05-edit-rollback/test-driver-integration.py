"""Exact stock A05 device methods + future guarded edit path, with fake ADB and true loopback."""
from pathlib import Path
from types import SimpleNamespace as NS
from urllib.request import urlopen
import runpy,sys,time,unittest
import xml.etree.ElementTree as ET

H=Path(__file__).resolve().parent
A=runpy.run_path(str(H/"rollback-stock-driver.py"))
R=Path(sys.argv.pop()).resolve() if len(sys.argv)>1 else H.parent/"a05-selective-history"
EX=runpy.run_path(str(R/"test-bounded-snapshot.py"))
BASE=EX["P"]
J=BASE["J"]
APP=A["APP"]

def get(url):
 with urlopen(url,timeout=2) as r:
  assert r.status==200 and len(r.read())==int(r.headers["Content-Length"])
 time.sleep(.035)

class Guest(EX["FullStock"]):
 def __init__(self,origin,case):
  super().__init__(origin,"normal");self.case=case
  self.rejected=False;self.editing=False;self.edits=0;self.modal_calls=0
  self.cold_calls=0
  self.probes=0
 def check_helper(self):
  self.probes+=1
  return self.case!="unowned-helper"
 def xml(self):
  raw=super().xml()
  if self.stage!="editor" or not self.editing:return raw
  element=ET.fromstring(raw)
  positive,=[n for n in element.iter("node") if n.get("resource-id")==APP+":id/positive"]
  positive.set("text","OK" if self.case=="not-edit-ui" else "Edit")
  return ET.tostring(element,encoding="unicode")
 def shell(self,*p,timeout,check=True):
  if p[:2]==("am","instrument"):
   assert p==("am","instrument","-w","-r","-e","mode",A["MODE"],A["INST"])
   assert not check and self.stage=="settings" and self.focus=="vod" and self.title==A["SOURCE"]
   self.modal_calls+=1
   self.editing=True;self.stage,self.focus,self.editor="editor","text",self.active
   return NS(stdout="INSTRUMENTATION_STATUS: probe=EDIT_AND_HELD_RELEASE\nINSTRUMENTATION_STATUS_CODE: 1\n"
                 "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n",returncode=0)
  if p==("dumpsys","notification"):
   assert self.rejected and self.stage=="settings"
   pid=self.pid if self.case!="foreign-toast" else "986"
   return ("Current Notification Manager state:\n  Toast Queue:\n"+
      f"    TextToastRecord{{a413 {pid}:{APP}/u0a61 token=synthetic text=Configuration get failed\\n"+
      A["J"]["REJECTED"]+" duration=1}\n\n  Notification List:\n")
  if self.editing and self.stage=="editor" and p==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
   assert self.focus=="positive" and self.editor==self.origin+A["REJECT_PATH"]
   self.edits+=1
   self.keys.append(("edit-modal","DPAD_CENTER"))
   get(self.editor)
   self.active=self.editor
   self.stage,self.focus,self.title="settings","vod","FongMi-Xray" # no warm rollback
   self.rejected=True;return NS(stdout="",returncode=0)
  return super().shell(*p,timeout=timeout,check=check)
 def start(self):
  assert self.stage=="stopped" and self.rejected and self.edits==1
  self.cold_calls+=1
  self.stage,self.pid,self.epoch="home","809","bc"
  if self.case=="invalid-default":
   get(self.origin+A["REJECT_PATH"]);return self.pid
  self.active,self.title=self.origin+A["J"]["A"],A["SOURCE"]
  self.fetch("A",site=True)
  return self.pid

class Test(unittest.TestCase):
 def run_mode(self,case,why,seen):
  with A["J"]["fixture"](J) as (origin,ledger):
   g=Guest(origin,case)
   end=time.monotonic()+650.
   owner=BASE["Stock"](g.tv,origin,end,lambda:True,True,ledger)
   d=A["StockDriver"](owner,BASE["N"],origin,view_tool=g.check_helper)
   proof=[]
   def go():return A["J"]["flow"](d,origin,ledger,proof.append,deadline=end)
   if why:
    with self.assertRaisesRegex(ValueError,"^"+why+"$"):go()
   else:
    out=go();self.assertEqual(out[:2],("809",A["SOURCE"]))
    self.assertEqual(g.keys.count(("edit-modal","DPAD_CENTER")),1)
    self.assertEqual(g.cold_calls,1)
    self.assertEqual(g.http,[("A","CONFIG"),("A","SITE"),("A","SITE")])
   self.assertEqual(len(proof),seen)
   return g
 def test_full_real_stock_adapter_over_fake_adb_true_http(self):
  g=self.run_mode("good",None,2)
  self.assertEqual(g.modal_calls,1);self.assertEqual(g.probes,2)
 def test_wrong_helper_or_ordinary_nonedit_ui_do_not_confirm(self):
  g=self.run_mode("unowned-helper","A05_EDIT_HELPER_NOT_OWNED",1)
  self.assertEqual(g.modal_calls,0);self.assertEqual(g.edits,0)
  g=self.run_mode("not-edit-ui","A05_EDIT_NEW_DIALOG_NOT_WITNESSED",1)
  self.assertEqual(g.modal_calls,1);self.assertEqual(g.edits,0)
 def test_wrong_toast_and_persisted_bad_target_remain_incomplete(self):
  g=self.run_mode("foreign-toast","A05_EDIT_OWNED_SOURCE_ERROR_NOT_WITNESSED",1)
  self.assertEqual(g.edits,1);self.assertEqual(g.cold_calls,0)
  g=self.run_mode("invalid-default","A05_EDIT_COLD_SOURCE_A_NOT_WITNESSED",2)
  self.assertEqual(g.edits,1);self.assertEqual(g.cold_calls,1)
if __name__=="__main__":unittest.main(verbosity=2)
