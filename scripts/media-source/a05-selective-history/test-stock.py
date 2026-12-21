import runpy,unittest
from pathlib import Path
from types import SimpleNamespace as NS
import xml.etree.ElementTree as ET
P=runpy.run_path(str(Path(__file__).with_name("stock.py")))
APP=P["APP"]; valid="http://127.0.0.1:12345"; names=P["NAMES"]
class Driver:
 def __init__(self,mode,buttons=("vod","vodHome","vodHistory"),first=None):
  self.buttons=buttons;self.focus=first or buttons[0];self.win="ac19";self.mode=mode
  self.keys=[];self.raw="";self.events=[];self.count=0
 def key(self,activity,win,key):
  assert (activity,win)==("SettingActivity",self.win)
  self.keys.append(key)
  if key=="DPAD_CENTER":return
  q=self.buttons.index(self.focus)
  if self.mode=="same":return
  if self.mode=="jump":q=0 if q else len(self.buttons)-2
  if self.mode=="window-after":self.win="bc20"
  move=-1 if key in ("DPAD_LEFT","DPAD_UP") else 1
  self.focus=self.buttons[q+move]
 def token(self):return "SettingActivity",self.win
 def snap(self,activity):
  if activity!="SettingActivity":return None
  tree=ET.Element("hierarchy")
  for i,role in enumerate(self.buttons):
   l=20+160*i
   ET.SubElement(tree,"node", {"package":APP,"enabled":"true","focusable":"true","clickable":"true",
    "focused":"true" if self.focus==role else "false","visible-to-user":"true","bounds":f"[{l},25][{l+155},90]",
    "resource-id":APP+":id/"+role,"class":"android.widget.EditText" if role=="text" else "android.widget.TextView",
    "text":self.raw if role=="text" else ""})
  return self.win,tuple(tree.iter("node"))
 def until(self,f,reason,*args):
  for _ in range(4):
   if x:=f():return x
  raise ValueError(reason)
 def shell(self,*args,timeout,check):
  self.events.append(args)
  if args[:3]==("input","keyevent","KEYCODE_MOVE_END"):
   assert args[3:]==tuple(["KEYCODE_DEL"]*len(self.raw))
   self.raw=""
  elif args==("input","text","h"):
   self.raw="http://" if self.mode!="no-prefix" else "h"
  elif args[:2]==("input","text"):self.raw+=args[2]
  else:raise AssertionError(args)
  return NS(returncode=0,stdout="")
def stock(d):
 v=P["Stock"].__new__(P["Stock"]);v.D=d;v.sh=d.shell;
 v.addresses={name:valid+P["PATHS"][k] for k,name in names.items()};return v
class Tests(unittest.TestCase):
 def test_actual_window_shape_advances_each_vod_history_button(self):
  d=Driver("normal");s=stock(d);s.choose(d.win,d.buttons,"vodHistory")
  self.assertEqual(d.keys,["DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER"])
  d=Driver("normal",first="vodHistory");s=stock(d);s.choose(d.win,d.buttons,"vod")
  self.assertEqual(d.keys,["DPAD_LEFT","DPAD_LEFT","DPAD_CENTER"])
 def test_wrong_window_wrong_step_not_confirmed(self):
  for name in ("window-after","same","jump"):
   with self.subTest(fault=name):
    d=Driver(name)
    with self.assertRaisesRegex(ValueError,"A05_STOCK_SETTING_NO_MOVE"):
     stock(d).choose(d.win,d.buttons,"vodHistory")
    self.assertEqual(d.keys,["DPAD_RIGHT"])
 def test_replaces_only_exact_loopback_editor_by_stock_keys(self):
  d=Driver("normal",("text","positive"));s=stock(d);d.raw=s.addresses[names["B"]]
  before=d.raw;url=s.addresses[names["A"]]
  s.apply_text(d.win,url,before)
  self.assertEqual(d.raw,url)
  self.assertEqual(d.events[0],("input","keyevent","KEYCODE_MOVE_END",*(["KEYCODE_DEL"]*len(before))))
  self.assertEqual(d.events[1:],[("input","text","h"),("input","text",url[7:])])
 def test_unexpected_field_no_key_and_wrong_prefix_no_suffix(self):
  d=Driver("normal",("text","positive"));s=stock(d);d.raw="private state simulated"
  with self.assertRaisesRegex(ValueError,"A05_STOCK_EDITOR_VALUE"):
   s.apply_text(d.win,s.addresses[names["A"]],s.addresses[names["B"]])
  self.assertFalse(d.events)
  d=Driver("no-prefix",("text","positive"));s=stock(d)
  with self.assertRaisesRegex(ValueError,"A05_STOCK_EDITOR_VALUE"):
   s.apply_text(d.win,s.addresses[names["A"]],None)
  self.assertEqual(d.events,[("input","text","h")])
if __name__=="__main__":unittest.main(verbosity=2)
