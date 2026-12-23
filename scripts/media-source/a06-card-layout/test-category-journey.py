"""Normal settings mock + four new owned VOD page readbacks; no Android."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as N
D=Path(__file__).resolve().parent
L=run_path(str(D/"category-journey.py"))
V=L["V"];C=L["C"];P=V["P"]
W=(V["PKG"],"HomeActivity","af01")

class Stock:
    def __init__(self,bad):
        self.bad=bad;self.no=0;self.pid="100";self.index=2
        self.loc="HomeActivity";self.time=10.;self.actions=[];self.cold_count=0
        self.first_request=False
    def advance(self,v=.5):self.time+=v;return self.time
    def now(self):return self.time
    def owns(self,pkg,cl):return W if self.loc=="HomeActivity" and cl=="HomeActivity" and pkg==V["PKG"] else None
    def screen(self,c):assert self.loc==c;return W
    def settings(self):assert self.loc=="HomeActivity";self.loc="SettingActivity";self.actions.append("SETTINGS")
    def stable(self,d,val):
        assert d is self and self.loc=="SettingActivity"
        if val!=(False,self.index):raise ValueError("PREF_UNWITNESSED")
        self.advance()
        return N(pid=self.pid,locale="en",values=val)
    def change(self,d,o,field):
        assert o.pid==self.pid and o.values==(False,self.index) and field=="size"
        self.index=(self.index+1)%4
        self.actions.append(("SIZE",self.index));self.advance()
        return N(pid=self.pid,values=(False,self.index),locale="en")
    def home(self,d,o):
        assert d is self and o.pid==self.pid and self.loc=="SettingActivity"
        self.actions.append("BACK")
        self.loc="HomeActivity"
        self.advance()
    def cold(self,d,o):
        assert d is self and o.pid==self.pid and self.loc=="SettingActivity"
        self.cold_count+=1
        if self.bad!="same-pid":self.pid=str(100+100*self.cold_count)
        if self.bad=="lost-value":self.index=2
        self.time+=8
        self.actions.append("COLD")
    def seed(self,uri,label,pid,cut):
        assert self.first_request and self.pid==pid and self.loc=="HomeActivity"
        assert uri=="http://127.0.0.1:31111"+C["CONFIG"] and label==C["TITLE"]
        self.actions.append("SEED");self.advance()
        return self.bad!="seed"
    def arm(self,epoch,when):
        assert epoch==0 and when==self.time
        self.first_request=True
    def observe(self,pid,index,cut):
        assert self.loc=="HomeActivity" and pid==self.pid and index==self.index
        self.no+=1
        names={1:"a11",2:"b22",3:"c33",4:"d44"}
        win=names[self.no]
        self.actions.append(("CATEGORY",index))
        a=self.advance();b=self.advance();c=self.advance()
        if self.bad=="unexpected-phase" and self.no==2:index=2
        dims=P["design"]((1280,720),320,index)
        cards=((None,None,dims),(None,None,dims))
        first=V["Reading"](win,pid,(1280,720),320,index,a,b,c,cards)
        last=V["Reading"](win,pid,(1280,720),320,index,a,b,self.advance(),cards)
        return first,last

for bad,n,terminal in (
 ("ok",3,True),("seed",0,False),("same-pid",2,False),("lost-value",2,False),
 ("unexpected-phase",1,False),
):
    g=Stock(bad);facts=[]
    prefs={"stable":g.stable,"change":g.change,"home":g.home,"cold":g.cold}
    try:z=L["journey"](prefs,g,g.observe,g.seed,"http://127.0.0.1:31111",g,lambda:True,
                      deadline=1050.,clock=g.now,emit=facts.append)
    except ValueError as e:z=str(e)
    assert (z==L["STEPS"][-1])==terminal and facts==list(L["STEPS"][:n]),(bad,z,facts,g.actions)
    if terminal:
        assert [a for a in g.actions if type(a) is tuple and a[0]=="CATEGORY"]==[
            ("CATEGORY",2),("CATEGORY",3),("CATEGORY",3),("CATEGORY",2)]
        assert [a for a in g.actions if type(a) is tuple and a[0]=="SIZE"]==[
            ("SIZE",3),("SIZE",0),("SIZE",1),("SIZE",2)]
        assert g.index==2 and g.cold_count==2
print("A06_CATEGORY_RESIZE_WARM_COLD_RESTORE_JOURNEY_HOST_5_OF_5; actual Android untested")
