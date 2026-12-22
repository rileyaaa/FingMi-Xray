"""Exact User-Agent window and input at a synthetic Android boundary."""
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
import xml.etree.ElementTree as ET

D=Path(__file__).resolve().parent
A=run_path(str(D/"ua-settings-sidecar.py"))
PKG=A["PKG"];P=A["PLAYER"];S=A["Snapshot"];R=A["ROUTE"]
T=A["TYPED"];C=A["DISCARDED"]
def bits(role,pos,focus,value="",pkg=PKG,clazz="android.widget.TextView",related=None):
    b=dict(package=pkg,enabled="true",focusable="true",clickable="true",
           password="false",text=value,**{"class":clazz,"resource-id":pkg+":id/"+role,"bounds":pos})
    b["focused"]=str(focus==role).lower()
    if related:b.update(related)
    return ET.Element("node",b)
def screen(focus,modal,value="",part="good"):
    x=ET.Element("hierarchy")
    root=ET.SubElement(x,"node",{"package":PKG,"class":"android.widget.LinearLayout","bounds":"[0,0][1700,900]"})
    if modal:
        row=(bits("text","[390,210][1140,280]",focus,value or "User-Agent",clazz="android.widget.EditText"),
             bits("phone","[610,312][778,370]",focus,"Phone"),
             bits("positive","[796,312][936,370]",focus,"OK"),
             bits("negative","[954,312][1135,370]",focus,"Cancel"))
        root.extend(row)
        if part=="without-negative":root.remove(row[-1])
        if part=="wrong-label":row[-1].set("text","Approve")
        if part=="password":row[0].set("password","true")
        if part=="swap":row[-1].set("bounds","[530,312][609,370]")
        if part=="extra":root.append(bits("positive","[120,132][210,195]","no","OK"))
        if part=="foreign-focus":root.append(bits("foreign","[20,20][80,80]","foreign","OK","com.other.example"))
        if part=="foreign-root":root.set("package","com.other.example")
    else:
        # API30 may clip the other rows in a real TV viewport. Only the
        # actually focused role is used and each adjacent new focus is proved.
        if focus not in R:return ""
        root.append(bits(focus,"[70,100][900,160]",focus))
    return ET.tostring(x,encoding="unicode")

class Fake:
    def __init__(self,tmp,mode):
        self.mode=mode;self.temp=tmp;self.pid="5714";self.win="e71a";self.ix=0
        self.modal=False;self.modalno=16;self.focus="engine";self.value="";self.actions=[];self.rec=[]
        self.mailmen=0
        self.f=tmp/"synthetic-local-prefs";self.f.write_text("","ascii")
    def snapshot(self):
        p=self.pid;w=self.win if not self.modal else f"ef{self.modalno:x}"
        if self.mode=="owner-changed" and self.modal:p="5814"
        if self.mode=="old-dialog-token" and self.modal:w=self.win
        if self.mode=="foreign-process" and self.ix>=2:p="5881"
        part=self.mode if self.mode in ("swap","extra","foreign-focus","foreign-root","wrong-label","password","without-negative") else "good"
        return S(w,p,P,screen(self.focus,self.modal,self.value,part))
    def wait(self,f,why,s):
        assert s==8
        for _ in range(3):
            if (r:=f()) is not None:return r
        raise ValueError(why)
    def key(self,proof,key):
        assert A["observe"](self.snapshot())==proof
        self.actions.append((self.modal,self.focus,key))
        if self.focus=="phone":raise AssertionError("PHONE NOT ALLOWED")
        if not self.modal:
            if key=="DPAD_DOWN":
                self.ix+=1
                self.focus=R[self.ix] if self.mode!="focus-skip" else R[self.ix+1]
            elif key=="DPAD_CENTER":
                assert self.focus=="ua"
                self.modal=True;self.modalno+=1
                self.focus="phone" if self.mode=="phone-focused" else "text"
                self.value=self.f.read_text("ascii")
            else:raise AssertionError(key)
        elif key=="DPAD_DOWN":
            assert self.focus=="text"
            self.focus="positive"
        elif key=="DPAD_RIGHT":
            assert self.focus=="positive"
            self.focus="negative"
            if self.mode=="same-row-race":self.value=""
        elif key=="DPAD_CENTER":
            assert self.focus in ("positive","negative")
            if self.focus=="positive" or self.mode=="cancel-writes":
                self.f.write_text(self.value,"ascii")
            self.modal=False;self.focus="ua"
        else:raise AssertionError(key)
    def type(self,proof,value):
        assert A["observe"](self.snapshot())==proof and self.focus=="text" and self.value=="" and value in (T,C)
        self.actions.append(("TYPE",value))
        if self.mode!="typing-dropped":self.value=value
    def clear(self,proof):
        assert A["observe"](self.snapshot())==proof and self.focus=="text" and self.value==T
        if self.mode!="clear-dropped":self.value=""
        self.actions.append(("CLEAR",))
    def cold_player(self,proof):
        assert A["observe"](self.snapshot())==proof and not self.modal
        self.actions.append(("COLD_OWNER_REPLACEMENT",))
        if self.mode=="cold-lost":self.f.write_text("","ascii")
        if self.mode!="same-pid":self.pid="5715"
        self.win="e71b";self.ix=0;self.focus="engine"
        return self.pid
    def run(self):return A["journey"](self,"5714",self.rec.append)

class Tests(TestCase):
    def test_full_plain_stock_four_phases(self):
        with TemporaryDirectory(prefix="ua-stock-review-") as t:
            x=Fake(Path(t),"good");self.assertTrue(x.run())
            self.assertEqual(x.rec,list(A["RESULTS"]))
            self.assertEqual(x.f.read_text("ascii"),"")
            self.assertEqual(sum(row==("COLD_OWNER_REPLACEMENT",) for row in x.actions),1)
            self.assertEqual([row for row in x.actions if row[0]=="TYPE"],[("TYPE",C),("TYPE",T)])
            self.assertFalse(any("phone" in row for row in x.actions))
            self.assertEqual(len([row for row in x.actions if row==(True,"positive","DPAD_CENTER")]),2)
            self.assertEqual(len([row for row in x.actions if row==(True,"negative","DPAD_CENTER")]),3)
    def test_failures_guard_owner_action_and_ordinary_setting(self):
        table={
          "focus-skip":("A06_UA_OWNED_FOCUS_NOT_READ",0,1),
          "foreign-process":("A06_UA_OWNER_CHANGED",0,2),
          "phone-focused":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "owner-changed":("A06_UA_OWNER_CHANGED",0,6),
          "old-dialog-token":("A06_UA_DIALOG_NOT_NEW",0,6),
          "wrong-label":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "without-negative":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "password":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "foreign-focus":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "foreign-root":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "extra":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "swap":("A06_UA_OWNED_FOCUS_NOT_READ",0,6),
          "typing-dropped":("A06_UA_EDITOR_VALUE_NOT_READ",0,7),
          "same-row-race":("A06_UA_DIALOG_CHANGED",0,9),
          "cancel-writes":("A06_UA_CANCEL_PERSISTED",0,11),
          "same-pid":("A06_UA_NEW_PID_NOT_READ",2,19),
          "cold-lost":("A06_UA_RESTORE_NOT_READ",2,25),
          "clear-dropped":("A06_UA_CLEAR_NOT_READ",3,26),
        }
        for mode,(reason,stage,num) in table.items():
            with self.subTest(mode=mode),TemporaryDirectory(prefix="ua-stock-negative-") as t:
                x=Fake(Path(t),mode)
                with self.assertRaisesRegex(ValueError,"^"+reason+"$"):x.run()
                self.assertEqual(len(x.rec),stage)
                self.assertEqual(len(x.actions),num)
                self.assertFalse(any("phone" in a for a in x.actions))
if __name__=="__main__":
    result=main(verbosity=2,exit=False).result
    if not result.wasSuccessful():raise SystemExit(1)
    print("A06_UA_NORMAL_EDITOR_OWNER 19/19, actual pure window/completion logic, Android models only")
