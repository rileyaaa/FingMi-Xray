from pathlib import Path
from types import SimpleNamespace
import runpy
import xml.etree.ElementTree as ET

H=Path(__file__).resolve().parent
M=runpy.run_path(str(H/"tv-ci-subtitle-preload.py"))
P=M["PKG"]
PRE=M["SCREEN"]
NAMES=("HomeActivity","SettingActivity","SettingPlayerActivity",PRE)


class Driver:
    def __init__(self,case):
        self.case=case
        self.window=NAMES[0]
        self.history=[]
        self.reads=0
        self.pid=""
        self.public=[]
        self.engine_reads=0

    def screen(self,name):
        assert name==self.window
        return ("w"+str(NAMES.index(name)),P,name)

    def shell(self,*args,timeout):
        assert args==("pidof",P)
        return "4200" if self.case=="owner" and self.window==PRE else "2500"

    def settings(self):
        assert self.window==NAMES[0]
        self.window=NAMES[1]

    def open_option(self,name):
        assert self.window==NAMES[1] and name=="player"
        self.history.append(("CENTER",NAMES[1]))
        self.window=NAMES[2]

    def wait(self,read,reason,timeout):
        for _ in range(4):
            observed=read()
            if observed:return observed
        raise ValueError(reason)

    def click(self,check,*,cls):
        assert self.window==cls
        i=NAMES.index(cls)
        assert i in (1,2)
        n=ET.Element("node",{"resource-id":P+":id/"+("player" if i==1 else "preload")})
        assert check(n)
        self.history.append(("CENTER",cls))
        self.window=NAMES[i+1]

    def snapshot(self,pkg,cls):
        assert self.window==PRE and pkg==P and cls==PRE
        self.reads+=1
        if self.case=="shift" and self.reads==2:return SimpleNamespace(owner=("different",P,PRE),nodes=[])
        tree=ET.Element("node",{"resource-id":P+":id/preload"})
        label="On" if self.case=="on" or (self.case=="change" and self.reads==2) else "Off"
        text=ET.SubElement(tree,"node",{"resource-id":P+":id/preloadText","text":label})
        nodes=[tree,text]
        if self.case=="wrong-child":
            tree.remove(text)
        if self.case=="duplicate":
            nodes.append(ET.SubElement(tree,"node",{"resource-id":P+":id/preloadText","text":label}))
        return SimpleNamespace(owner=self.screen(PRE),nodes=nodes)

    def back(self,owner):
        assert owner==self.screen(self.window)
        self.history.append(("BACK",self.window))
        self.window=NAMES[NAMES.index(self.window)-1]

    def control(self,name,timeout):
        assert self.window==NAMES[2] and name=="ENGINE_SETTING"
        self.engine_reads+=1
        if self.case=="unwitnessed-engine" or self.case=="fresh-token" and self.engine_reads==1:
            return None
        return SimpleNamespace(engine="MPV" if self.case=="wrong-engine" else "EXO")

    def requirement(self,b,f):
        if not b:raise ValueError(f)

    def run(self):
        tv={"require":self.requirement,"wait":self.wait,"shell":self.shell,"settings":self.settings,"open_option":self.open_option}
        try:return M["read"](tv,self,self.control,report=lambda k,v:self.public.append((k,v)))
        except ValueError as why:return str(why)


good=Driver("good")
assert good.run()==(True,True)
assert good.window==NAMES[0] and good.reads==2
assert good.history==[("CENTER",NAMES[1]),("CENTER",NAMES[2]),
    ("BACK",PRE),("BACK",NAMES[2]),("BACK",NAMES[1])]
assert good.public==[("SRT_ENGINE_AND_PRELOAD_UI","VERIFIED")]
assert Driver("fresh-token").run()==(True,True)
for case in ("duplicate","owner","wrong-engine","unwitnessed-engine","wrong-child","shift","change","on"):
    actual=Driver(case)
    assert isinstance(actual.run(),str) and not actual.public
    assert not any(key=="CENTER" and at==PRE for key,at in actual.history)
print("P08_NORMAL_PRELOAD_READBACK=10/10; fake Android, no setting writes")
