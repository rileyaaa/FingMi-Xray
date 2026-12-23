"""Exact A05 production-like normal TV path, gated by a disposable existing runner."""
from pathlib import Path
import re,runpy,time

HERE=Path(__file__).resolve().parent
J=runpy.run_path(str(HERE/"rollback-journey.py"))
APP=J["PACKAGE"]
INST="org.fingmi593.wholeproof/.WholeProof"
ASSISTANT="org.fingmi593.wholeproof"
MODE="A05_STAGE_VOD_EDIT"
SOURCE=J["SOURCE"]
REJECT_PATH=J["REJECT_PATH"]
STEPS=J["PROOFS"]
SHA=re.compile(r"[0-9a-f]{64}")
P=J["require"]
EDIT={"Edit","修改"}
PRECHECK_REASONS=frozenset("PRECHECK_"+reason for reason in (
 "ROOT","SETTLE_ROOT_CHANGED","WINDOW_LIST","WINDOW_FOCUS","WINDOW_ROOT","WINDOW_BOUNDS","OCCLUDER",
 "ROW_ROLE","ROW_INPUT_FOCUS","EDIT_ROLE","SOURCE_VALUE","SOURCE_BOUNDS","ROOT_CHANGED",
 "ROW_TREE_BOUND","ROW_TREE_UNAVAILABLE","ROW_TREE_FOREIGN","ROW_TREE_EDIT_PRESENT",
 "ROW_TREE_DUPLICATE","ROW_TREE_ANCESTRY","ROW_TREE_MISSING","ROW_TREE_BOUNDS"))
NO_MATCH=PRECHECK_REASONS|frozenset(("PRECHECK_UNWITNESSED","PRECHECK_UNSTABLE","RELEASE_UNWITNESSED",
 "DOWN_UNWITNESSED","EDIT_WINDOW_UNWITNESSED","EDIT_POST_RELEASE_WINDOW_UNWITNESSED","EDIT_RELEASED_SAFE_UI_PENDING",
 "EDIT_WINDOW_LATE","EDIT_WINDOW_CHANGED_AFTER_RELEASE",
 "EDIT_RECHECK_INTERRUPTED","A05_EDIT_HOLD_UNAVAILABLE"))
def held_status(result):
 raw=getattr(result,"stdout",None)
 if getattr(result,"returncode",None)!=0 or type(raw) is not str or len(raw)>1200 or not raw.isascii():
  return "A05_EDIT_OWNED_HOLD_NOT_PROVEN"
 lines=raw.splitlines();prefix="INSTRUMENTATION_STATUS: probe="
 if len(lines)!=4 or not lines[0].startswith(prefix) or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
  return "A05_EDIT_OWNED_HOLD_NOT_PROVEN"
 label=lines[0][len(prefix):]
 if label=="EDIT_AND_HELD_RELEASE" and lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
  return label
 if label in NO_MATCH and lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
  return "A05_EDIT_HELD_"+label
 return "A05_EDIT_OWNED_HOLD_NOT_PROVEN"

def held_ack(result):return held_status(result)=="EDIT_AND_HELD_RELEASE"

class StockDriver:
 def __init__(self,stock,helpers,origin,*,view_tool,clock=time.monotonic):
  self.stock,self.n,self.origin,self.view_tool,self.now=stock,helpers,origin,view_tool,clock
  self.setting=None;self.editor=None;self.edit_pid=None;self.edited_url=None
  self.confirmed=False;self.backed=False
 def safe_owned(self):return self.stock.verified_owned()
 def save_a(self,old):
  P(old==self.origin+J["A"],"A05_EDIT_ORIGINAL_URL_SCOPE")
  name,at=self.stock.save_source(SOURCE,old)
  return self.stock.get_pid(),name,at
 def enter_edit_owned(self,old,pid,*,observe_after_released=False):
  P(self.stock.identity() is True and old==self.origin+J["A"] and pid==self.stock.get_pid()
    and SOURCE==self.stock.name and old==self.stock.active and self.editor is None and self.setting is None,
    "A05_EDIT_HELD_START_OWNED")
  _,start=self.stock.setting();self.setting=start
  v=self.stock.D;v.phase="SETTING"
  scoped=self.stock.surface(start,("vod",),require="vod")
  P(scoped is not None,"A05_EDIT_HELD_VOD_ROW_NOT_FOCUSED")
  snap=v.snap("SettingActivity")
  actual=self.n["resource"](snap[1],"vodUrl") if snap and snap[0]==start else None
  P(actual is not None and self.n["named"](actual)==old and v.token()==("SettingActivity",start)
     and self.stock.surface(start,("vod",),require="vod")==scoped,"A05_EDIT_HELD_TARGET_CHANGED")
  # Name of the one approved private test-only UiAutomation mode, no URL argument.
  P(self.view_tool() is True,"A05_EDIT_HELPER_NOT_OWNED")
  receipt=self.stock.sh("am","instrument","-w","-r","-e","mode",MODE,INST,timeout=5,check=False)
  label=held_status(receipt)
  observe=(observe_after_released is True and label=="A05_EDIT_HELD_EDIT_RELEASED_SAFE_UI_PENDING")
  # The exact helper's safe NO_MATCH is only permission to observe, not
  # proof of an edit, success of a long press, or another injected key.
  P(label=="EDIT_AND_HELD_RELEASE" or observe,label)
  P(self.stock.get_pid()==pid and self.view_tool() is True and
    (not observe or self.stock.identity() is True),"A05_EDIT_HELD_OWNER_CHANGED")
  def opened():
   if observe and self.stock.get_pid()!=pid:return None
   v.phase="EDITOR"
   token=v.token()
   if token is None or token[0]!="SettingActivity" or token[1]==start:return None
   read=v.snap("SettingActivity")
   if read is None or read[0]!=token[1]:return None
   field=self.n["resource"](read[1],"text")
   positive=self.n["resource"](read[1],"positive")
   if field is None or positive is None or self.n["named"](field)!=old or self.n["named"](positive) not in EDIT:return None
   if field.get("class")!="android.widget.EditText" or field.get("focused")!="true" or not self.n["focusable"](field):return None
   return token[1]
  result=v.until(opened,"A05_EDIT_NEW_DIALOG_NOT_WITNESSED",17)
  P(opened()==result and (not observe or (self.stock.get_pid()==pid and self.stock.identity() is True
                                         and self.view_tool() is True)),"A05_EDIT_NEW_DIALOG_CHANGED")
  if observe:print("A05_VALID_EDIT_POST_RELEASE_VISIBLE_MODAL_OWNED")
  self.editor=result;self.edit_pid=pid
  return pid,result
 def type_as_user(self,view,old,bad):
  P(view==(self.edit_pid,self.editor) and self.stock.get_pid()==view[0] and
    (old,bad)==(self.origin+J["A"],self.origin+REJECT_PATH) and self.edited_url is None,
    "A05_EDIT_TEXT_OWNERSHIP")
  self.stock.apply_text(view[1],bad,old)
  self.edited_url=bad
 def confirm_edit_once(self,view,bad):
  P(not self.confirmed and view==(self.edit_pid,self.editor) and self.stock.get_pid()==view[0] and
     bad==self.edited_url==self.origin+REJECT_PATH,"A05_EDIT_CONFIRM_SCOPE")
  field=self.stock.itext(view[1])
  P(field is not None and field[0]==bad,"A05_EDIT_CONFIRM_VALUE_CHANGED")
  self.confirmed=True
  self.stock.choose(view[1],("text","positive"),"positive")
 def rejection_after(self,pid):
  st=self.stock;v=st.D
  if not self.confirmed or self.backed or pid!=self.edit_pid or st.get_pid()!=pid:return None
  if v.token()!=("SettingActivity",self.setting):return None
  raw=st.sh("dumpsys","notification",timeout=4)
  if v.token()!=("SettingActivity",self.setting) or not J["owned_toast"](raw,pid):return None
  return self.now()
 def wait(self,check,why,seconds):
  return self.stock.D.until(check,why,seconds)
 def leave_settings_home(self,pid):
  st=self.stock;v=st.D;v.phase="SETTING"
  P(self.confirmed and not self.backed and pid==self.edit_pid==st.get_pid() and
     v.token()==("SettingActivity",self.setting),"A05_EDIT_BACK_SCOPE")
  v.key("SettingActivity",self.setting,"BACK")
  def home():
   t=v.token()
   return t if t and t[0]=="HomeActivity" else False
  self.backed=bool(v.until(home,"A05_EDIT_BACK_DID_NOT_REACH_HOME",12))
  return self.backed
 def cold_open_expected(self,pid,uri,label):
  s=self.stock;v=s.D
  P(self.backed and pid==self.edit_pid==s.get_pid() and s.identity() is True and uri==self.origin+J["A"] and label==SOURCE,
     "A05_EDIT_COLD_RESTART_SCOPE")
  own=v.token()
  P(own is not None and own[0]=="HomeActivity","A05_EDIT_COLD_START_OWNER")
  s.sh("am","force-stop",APP,timeout=6)
  s.wait(lambda:not s.sh("pidof",APP,timeout=3,check=False).stdout.strip(),"A05_EDIT_OLD_PID_STILL_PRESENT",7)
  started=self.now()
  new=s.start()
  P(type(new) is str and J["PID"].fullmatch(new) and new!=pid and new==s.get_pid(),"A05_EDIT_COLD_NEW_PROCESS")
  s.p=new;s.D=type(v)(s.tv,v.vod,int(new),s.cut);s.D.phase="COLD_HOME"
  P(s.D.until(lambda:s.home_seen(label) is not None and s.ledger.own(started,self.now(),"A",config_required=False),
       "A05_EDIT_COLD_SOURCE_A_NOT_WITNESSED",17),"A05_EDIT_COLD_SOURCE_A_NOT_WITNESSED")
  P(s.identity() is True and s.get_pid()==new,"A05_EDIT_COLD_PID_REPLACED")
  return new,label,self.now()
