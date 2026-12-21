import runpy
from pathlib import Path
m=runpy.run_path(str(Path(__file__).with_name("normal-history.py")))
r=m["read"]; P=m["APP"]; labs=m["LABELS"]
def xml(which=(0,"text"), *, ids=(0,1), outer=P, wrong=False, other=False, disabled=False, duplicate=False, outside=False):
 lines=[f'<hierarchy><node package="{outer}" enabled="true" bounds="[0,0][1280,800]"><node package="{P}" enabled="true" resource-id="{P}:id/recycler" bounds="[390,200][890,600]">']
 def row(idx,label,order):
  y=240+120*order
  z=[f'<node package="{P}" enabled="true" bounds="[410,{y}][870,{y+75}]">']
  for k in ("text","delete"):
   x,X=(430,730) if k=="text" else ((210,275) if wrong else (760,820))
   b="true" if which==(idx,k) else "false"
   p="false" if disabled and k=="delete" else "true"
   t=label if k=="text" else ""
   z.append(f'<node package="{P}" enabled="{p}" resource-id="{P}:id/{k}" text="{t}" clickable="true" focusable="true" focused="{b}" bounds="[{x},{y}][{X},{y+60}]" />')
  return "".join(z)+"</node>"
 for order,idx in enumerate(ids):lines.append(row(idx,labs[idx],order))
 if other:lines.append(row(2,m["MISSING"],2))
 if duplicate:lines.append(row(0,labs[0],2))
 lines.append("</node>")
 if outside:lines.append(f'<node package="{P}" enabled="true" bounds="[5,5][15,15]" focused="true"/>')
 lines.append("</node></hierarchy>")
 return "".join(lines)
def sample(raw=None,at=1.,window="ab12",pid="891",mode="before"):
 return r(xml() if raw is None else raw,window=window,pid=pid,settings_window="cc12",since=.3,at=at,mode=mode)
a=sample();b=sample(at=1.3)
assert m["first"](a,b)=="DPAD_RIGHT"
c=sample(xml((0,"delete")),at=1.7);d=sample(xml((0,"delete")),at=2.)
assert m["confirmed_delete"](b,c,d)=="DPAD_CENTER"
after=xml((1,"text"),ids=(1,))
assert m["after"](d,sample(after,2.5,mode="after"),sample(after,2.9,mode="after"))
assert m["first"](sample(xml((1,"text"))),sample(xml((1,"text")),1.3))=="DPAD_UP"
for k in (dict(wrong=True),dict(other=True),dict(disabled=True),dict(duplicate=True),dict(outside=True),dict(outer="other")):assert sample(xml(**k)) is None
assert sample(window="cc12") is None
assert m["first"](a,sample(at=1.2,pid="893")) is None
assert m["confirmed_delete"](b,c,sample(xml((0,"delete")),at=2.,window="ab13")) is None
assert m["confirmed_delete"](c,c,d) is None
assert not m["after"](d,sample(after,2.5,mode="after"),sample(after,2.9,mode="after",pid="892"))
assert m["first"](sample(xml((1,"delete"))),sample(xml((1,"delete")),1.5)) is None
assert m["confirmed_delete"](b,sample(xml((0,"delete")),at=12.),sample(xml((0,"delete")),at=12.4)) is None
print("A05_NORMAL_HISTORY_DIALOG_SELECTIVE_DELETE_GATE 17/17 SYNTHETIC_UI_NOT_ANDROID")
