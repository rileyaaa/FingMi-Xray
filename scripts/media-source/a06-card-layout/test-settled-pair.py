"""Verify the exact existing strict geometry oracle and private bounded resampling on owned XML."""
from dataclasses import replace
from pathlib import Path
from runpy import run_path
from xml.etree.ElementTree import Element,SubElement,tostring
import contextlib,io

P=Path(__file__).resolve().parent
J=run_path(str(P/"stock-layout-journey.py"))
F=J["F"]
prove=J["settle_large_pair"]
def node(parent,i,b,**a):
    options={"resource-id":F["PKG"]+":id/"+i,"bounds":"[%d,%d][%d,%d]"%b,
       "package":F["PKG"],"enabled":"true","visible-to-user":"true",
       "clickable":"false","focusable":"false","focused":"false"}
    return SubElement(parent,"node",{**options,**a})
def sample(t,dy=0,dx=0,*,skew=0,index=2,wide=0):
    view=(1280,720); size=F["design"](view,320,index);w,h=size
    root=Element("hierarchy");front=node(root,"frame",(0,0,*view))
    node(front,"title",(17,12,190,58),focused="true",focusable="true")
    strip=node(front,"strip",(5,70,1125,685))
    for k,n in enumerate(F["TITLES"]):
        x=50+290*k+dx;y=100+dy+(skew if k else 0)
        card=node(strip,"poster_card",(x,y,x+w+wide,y+h+44),clickable="true",focusable="true")
        node(card,"image",(x,y,x+w+wide,y+h),**{"class":"android.widget.ImageView"})
        node(card,"name",(x,y+h+2,x+w+wide,y+h+37),text=n)
    return F["inspect"](tostring(root,encoding="unicode"),pid="4132",window="abaaa1",screen=view,
        density=320,source="ATLAS_CARD_LAYOUT",index=index,time=float(t),verified_header=True)
first=sample(3);base=sample(5)
delayed=sample(7.4);timed_good=sample(9.6)
shifted=sample(5,dy=8);shifted_confirmed=sample(7.1,dy=8)
assert not F["stable"](first,delayed) and not F["stable"](first,shifted)
assert F["stable"](delayed,timed_good) and F["stable"](shifted,shifted_confirmed)
# Modeled standard dump idle period is above 3.4s yet inside actual shell's bounded read window.
cases=[
 ("original stable",first,base,None,True,True,34.25, (first,base),0),
 ("ordinary idle timing",first,delayed,timed_good,True,True,34.25,(delayed,timed_good),1),
 ("same-window scroll settling",first,shifted,shifted_confirmed,True,True,34.25,(shifted,shifted_confirmed),1),
 ("owner changed",first,replace(shifted,pid="5137"),None,True,True,34.25,"PAIR_OWNER_CHANGED",0),
 ("source changed",first,replace(shifted,source="OTHER"),None,True,True,34.25,"PAIR_OWNER_CHANGED",0),
 ("too close",first,sample(3.1),None,True,True,34.25,"PAIR_TIME_UNRELATED",0),
 ("too distant",first,sample(17.),None,True,True,34.25,"PAIR_TIME_UNRELATED",0),
 ("different card geometry",first,sample(5,dx=8),None,True,True,34.25,"PAIR_GEOMETRY_DIFFERENT",0),
 ("differential scroll",first,sample(5,skew=1),None,True,True,34.25,"PAIR_GEOMETRY_DIFFERENT",0),
 ("different card width",first,sample(5,wide=1),None,True,True,34.25,"PAIR_GEOMETRY_DIFFERENT",0),
 ("too little time",first,shifted,None,True,True,8.3,"PAIR_RECHECK_NOT_ADMITTED",0),
 ("changed token before read",first,shifted,None,False,True,34.25,"PAIR_RECHECK_NOT_ADMITTED",0),
 ("third moved",first,shifted,sample(7.1,dy=12),True,True,34.25,"PAIR_RECHECK_UNWITNESSED",1),
 ("third too late",first,delayed,sample(11.3),True,True,34.25,"PAIR_RECHECK_UNWITNESSED",1),
 ("stale token after read",first,shifted,shifted_confirmed,True,False,34.25,"PAIR_RECHECK_UNWITNESSED",1),
 ("shape missing",first,None,None,True,True,34.25,"PAIR_WITNESS_TYPE",0),
 ("extra unchanged policy",sample(3,index=3),sample(7.4,index=3),None,True,True,34.25,"PAIR_OWNER_CHANGED",0),
]
for label,a,b,c,k1,k2,end,want,count in cases:
    calls=[];checks=[]
    now=[b.time if b is not None else 4.]
    def read():
        calls.append(1)
        assert c is not None
        now[0]=c.time
        return c
    def check():
        checks.append(1)
        return k1 if len(checks)==1 else k2
    with contextlib.redirect_stdout(io.StringIO()):
        try:result=prove(F,a,b,read,check,end,clock=lambda:now[0],sleep=lambda t:now.__setitem__(0,now[0]+t))
        except ValueError as e:result=str(e).removeprefix("A06_LAYOUT_")
    assert (result,len(calls))==(want,count),(label,result,len(calls))
    if type(result) is tuple:assert F["stable"](*result) is True
print("A06_EXACT_PAIR_CONTRAST 17/17: real pinned geometry parser / strict final pair; synthetic time and XML only")
