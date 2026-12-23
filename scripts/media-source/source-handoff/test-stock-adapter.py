from pathlib import Path
import runpy,unittest
from types import SimpleNamespace as Obj
from xml.etree.ElementTree import Element
D=Path(__file__).resolve().parent
P=runpy.run_path(str(D/"late.py"))
V=runpy.run_path(str(D.parent/"tv-ci-vod.py"))
APP=P["APP"]
class Guest:
    def __init__(self,mode):
        self.mode=mode;self.active="HOME";self.profile="south";self.action=[];self.target=None;self.ops=0
    def need(self,ok):
        if not ok:raise P["Refused"]("real adapter refused synthetic owner")
    def screen(self,cls):
        self.need(self.owns(APP,cls) is not None)
        return self.active
    def owns(self,pkg,cls):
        allowed=(pkg==APP and cls=={"HOME":"HomeActivity","SETTING":"SettingActivity",
                "HISTORY":"SettingActivity","PROGRESS":"SettingActivity","CATEGORY":"VodActivity"}.get(self.active))
        return self.active if allowed else None
    def node(self,res=None,**kw):
        args={"package":APP,"bounds":"[0,0][1024,576]","enabled":"true",**kw}
        if res:args["resource-id"]=APP+":id/"+res
        return Element("node",args)
    def snapshot(self,pkg,cls):
        if self.owns(pkg,cls) is None:return None
        if self.active=="SETTING":
            nodes=[self.node("vodHistory",clickable="true")]
        elif self.active=="HISTORY":
            grid=self.node("recycler");toward="north" if self.profile=="south" else "south"
            lab=self.node("text",text=P["TARGETS"][toward],clickable="true",bounds="[10,10][150,38]")
            grid.append(lab);nodes=[grid,lab]
            if self.mode=="two_targets":
                clone=self.node("text",text=P["TARGETS"][toward],clickable="true",bounds="[10,48][150,68]")
                grid.append(clone);nodes.append(clone)
        elif self.active=="PROGRESS":
            ns={"class":"android.widget."+("Button" if self.mode=="foreign_progress" else "ProgressBar")}
            nodes=[self.node(**ns)]
        else:nodes=[self.node()]
        return Obj(owner=self.active,nodes=tuple(nodes))
    def click(self,which,*,cls,anchor):
        x=self.snapshot(APP,cls);self.need(x is not None and x.owner==anchor)
        cand=[n for n in x.nodes if which(n)];self.need(len(cand)==1)
        self.action.append("HISTORY" if self.active=="SETTING" else cand[0].get("text"))
        if self.active=="SETTING":self.active="HISTORY"
        else:
            self.profile="north" if self.profile=="south" else "south"
            self.active="PROGRESS" if self.profile=="north" else "SETTING"
    def key(self,win,key):
        self.need(win==self.active=="PROGRESS" and key=="BACK")
        self.action.append("PROGRESS_BACK")
        self.active="SETTING"
    def back(self,owner):
        self.need(self.active==owner=="CATEGORY")
        self.active="HOME";self.action.append("BACK")
    def menu(self,source,role):
        self.need(self.active=="HOME" and source==P["TARGETS"][self.profile])
        self.active={"setting":"SETTING","vod":"CATEGORY"}[role]
    def stable(self,call,code,secs=10):
        a=call()
        self.need(a is not None and call()==a)
        return a
    def end_settings(self,win,target):
        self.need(win==self.active=="SETTING" and target==self.profile=="south")
        self.active="HOME"
    def home(self,target):
        self.need(self.active=="HOME" and target==self.profile=="south")
        return "HOME"
class Test(unittest.TestCase):
    def test_normal(self):
        g=Guest("normal");g.d=g
        d=P["Normal"](g,V)
        win=d.select("north","south")
        d.dismiss_progress_once(win)
        self.assertEqual(win,d.select("south","north",from_settings=True))
        d.confirm_warm_b(win);d.proceed_category_b();self.assertTrue(d.exit_same_owner())
        self.assertEqual(g.action,["HISTORY","Atlas North TV","PROGRESS_BACK","HISTORY","Atlas South TV","BACK"])
    def test_unknown_never_acts(self):
        g=Guest("two_targets");g.d=g
        d=P["Normal"](g,V)
        with self.assertRaises(P["Refused"]):d.select("north","south")
        self.assertEqual(g.action,["HISTORY"])
        g=Guest("foreign_progress");g.d=g
        d=P["Normal"](g,V)
        win=d.select("north","south")
        with self.assertRaises(P["Refused"]):d.dismiss_progress_once(win)
        self.assertEqual(g.action,["HISTORY","Atlas North TV"])
if __name__=="__main__":unittest.main(verbosity=2)
