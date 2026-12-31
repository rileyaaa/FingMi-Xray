"""A05 valid changed source, normal remote input then warm and cold readback."""
from pathlib import Path
import math
import re
import runpy
import time

H=Path(__file__).resolve().parent
D=runpy.run_path(str(H/"rollback-stock-driver.py"))
O=D["J"]
A,B="/a05/known-a.json","/a05/known-b.json"
TITLE="Atlas QA History B"
PROOFS=("A05_VALID_EDIT_A_SEEDED","A05_VALID_EDIT_B_WARM","A05_VALID_EDIT_B_COLD")
P=O["require"]

def b_config(j,start,end):
    with j.lock:
        work=[(k,a,b) for k,a,b in j.entries if start<=a<=end]
    return (1<=len(work)<=4 and any(k=="CONFIG_B" for k,_,_ in work) and
            all(k in ("CONFIG_B","SITE_B") and a<=b<=end for k,a,b in work))

def flow(d,origin,j,mark,*,deadline,clock=time.monotonic):
    uri=re.fullmatch(O["ROOT"],origin)
    P(uri and 1024<=int(uri[1])<=65535 and type(deadline) is float and math.isfinite(deadline)
      and 610<=deadline-clock()<=1120 and d.safe_owned(),"A05_VALID_EDIT_SCOPE")
    cut=deadline-45.
    start=clock()
    pid,label,seeded=d.save_a(origin+A)
    P(start<=seeded<=clock()<cut and O["PID"].fullmatch(pid) and label==O["SOURCE"]
      and j.own(start,seeded,"A"),"A05_VALID_EDIT_A_UNWITNESSED")
    mark(PROOFS[0])
    P(cut-clock()>=220.,"A05_VALID_EDIT_BEFORE_MODAL_BUDGET")
    view=d.enter_edit_owned(origin+A,pid)
    P(type(view) is tuple and len(view)==2 and view[0]==pid and O["TOKEN"].fullmatch(view[1]),
      "A05_VALID_EDIT_MODAL_OWNER")
    d.type_valid(view,origin+B)
    P(not j.seen(0.,"CONFIG_B") and not j.seen(0.,"SITE_B"),"A05_VALID_EDIT_PREMATURE_B")
    saved=clock()
    d.confirm_valid(view,origin+B)
    when=d.warm_settings(pid,origin+B,lambda: b_config(j,saved,clock()), cut)
    P(saved<=when<=clock()<cut and b_config(j,saved,when),"A05_VALID_EDIT_B_CONFIG_UNWITNESSED")
    P(d.leave_settings_home(pid),"A05_VALID_EDIT_BACK_UNWITNESSED")
    warm=d.home_b(pid,saved,lambda: j.own(saved,clock(),"B"),cut)
    P(when<=warm<=clock()<cut and j.own(saved,warm,"B"),"A05_VALID_EDIT_WARM_B_UNWITNESSED")
    mark(PROOFS[1])
    P(cut-clock()>=55.,"A05_VALID_EDIT_BEFORE_COLD_BUDGET")
    new,boot,elapsed=d.cold_b(pid,cut)
    P(O["PID"].fullmatch(new) and new!=pid and warm<=boot<elapsed<=clock()<cut and
      j.own(boot,elapsed,"B",config_required=False),"A05_VALID_EDIT_COLD_B_UNWITNESSED")
    # Final phase is only for the existing outer owner/cleanup gate.
    return new,TITLE,elapsed

class Stock(D["StockDriver"]):
    def enter_edit_owned(self,old,pid):
        return super().enter_edit_owned(old,pid,observe_after_released=True)

    def type_valid(self,view,b):
        s=self.stock
        P(view==(self.edit_pid,self.editor) and s.get_pid()==view[0]
          and b==self.origin+B and self.edited_url is None,"A05_VALID_EDIT_TEXT_SCOPE")
        s.apply_text(view[1],b,self.origin+A)
        self.edited_url=b

    def confirm_valid(self,view,b):
        s=self.stock
        P(not self.confirmed and view==(self.edit_pid,self.editor) and s.get_pid()==view[0]
         and b==self.origin+B==self.edited_url,"A05_VALID_EDIT_CONFIRM_SCOPE")
        observed=s.itext(view[1])
        P(observed is not None and observed[0]==b,"A05_VALID_EDIT_CONFIRM_CHANGED")
        self.confirmed=True
        s.choose(view[1],("text","positive"),"positive")

    def warm_settings(self,pid,b,server,cut):
        s=self.stock;v=s.D;v.phase="SETTING"
        def read():
            if not self.confirmed or self.backed or s.get_pid()!=pid or not server():return None
            if v.token()!=("SettingActivity",self.setting):return None
            body=v.snap("SettingActivity")
            label=self.n["resource"](body[1],"vodUrl") if body and body[0]==self.setting else None
            return True if label is not None and self.n["named"](label)==b else None
        P(v.until(read,"A05_VALID_EDIT_SETTINGS_B_UNWITNESSED",18) and read() and self.now()<cut,
          "A05_VALID_EDIT_SETTINGS_B_CHANGED")
        return self.now()

    def home_b(self,pid,after,server,cut):
        s=self.stock;v=s.D
        def read():
            if s.get_pid()!=pid or s.identity() is not True or not server():return None
            win=s.home_seen(TITLE)
            return win if win is not None and v.token()==("HomeActivity",win) else None
        seen=v.until(read,"A05_VALID_EDIT_HOME_B_UNWITNESSED",18)
        P(seen==read() and after<self.now()<cut,"A05_VALID_EDIT_HOME_B_CHANGED")
        return self.now()

    def cold_b(self,pid,cut):
        s=self.stock;v=s.D
        P(self.backed and pid==self.edit_pid==s.get_pid() and s.identity() is True,
          "A05_VALID_EDIT_COLD_RESTART_SCOPE")
        own=s.home_seen(TITLE)
        P(own is not None and v.token()==("HomeActivity",own),"A05_VALID_EDIT_COLD_START_OWNER")
        s.sh("am","force-stop",D["APP"],timeout=6)
        s.wait(lambda:not s.sh("pidof",D["APP"],timeout=3,check=False).stdout.strip(),
               "A05_VALID_EDIT_OLD_PID_STILL_PRESENT",7)
        started=self.now()
        new=s.start()
        P(type(new) is str and O["PID"].fullmatch(new) and new!=pid and new==s.get_pid(),
          "A05_VALID_EDIT_COLD_NEW_PROCESS")
        s.p=new;s.D=type(v)(s.tv,v.vod,int(new),cut);s.D.phase="COLD_HOME"
        now=self.home_b(new,started,lambda: s.ledger.own(started,self.now(),"B",config_required=False),cut)
        return new,started,now
