"""Ordinary TV test-only HistoryDialog navigation for three invented source labels."""
from dataclasses import dataclass
from math import isfinite
import re
import xml.etree.ElementTree as ET

APP="com.fongmi.android.tv"
LABELS=("Atlas QA History B","Atlas QA History C")
MISSING="Atlas QA History A"  # active source should not be in editable history
OWNER=re.compile(r"[a-f0-9]{2,16}")
PID=re.compile(r"[1-9][0-9]{0,7}")
BOUND=re.compile(r"\[([0-9]{1,4}),([0-9]{1,4})\]\[([0-9]{1,4}),([0-9]{1,4})\]")

def one(xs):
 a=list(xs)
 return a[0] if len(a)==1 else None

def rect(node):
 m=BOUND.fullmatch(node.get("bounds",""))
 if not m:return None
 x,y,X,Y=map(int,m.groups())
 if 0<=x<X<=3840 and 0<=y<Y<=2160:return x,y,X,Y
 return None

def visible(node):
 return node.get("package")==APP and node.get("enabled")=="true" and node.get("visible-to-user","true")=="true" and rect(node) is not None

def selectable(node):
 return visible(node) and node.get("focusable")=="true" and node.get("clickable")=="true"

@dataclass(frozen=True)
class History:
 window:str
 pid:str
 items:tuple
 focus:tuple
 areas:tuple
 at:float

def read(raw,*,window,pid,settings_window,since,at,mode="before",exact_labels=None):
 if (type(raw) is not str or len(raw)>262144 or "<!" in raw or not OWNER.fullmatch(window) or
     not OWNER.fullmatch(settings_window) or settings_window==window or not PID.fullmatch(pid)
     or type(at) not in (int,float) or type(since) not in (int,float) or not isfinite(at)
     or not isfinite(since) or not 0<=at-since<=32 or mode not in ("before","after")):
  return None
 try:top=ET.fromstring(raw)
 except ET.ParseError:return None
 r=one(top.findall("node")) if top.tag=="hierarchy" else None
 if r is None or not visible(r):return None
 if exact_labels is None:exact_labels={k:k for k in (MISSING,*LABELS)}
 if type(exact_labels) is not dict or set(exact_labels)!={MISSING,*LABELS} or len(set(exact_labels.values()))!=3:
  return None
 nodes=[n for n in r.iter("node") if visible(n)]
 if any(n.get("text")==exact_labels[MISSING] for n in nodes):return None
 table=one(n for n in nodes if n.get("resource-id")==APP+":id/recycler")
 if table is None:return None
 actionable=[n for n in table.iter("node") if selectable(n)]
 parent={child:p for p in table.iter("node") for child in p.findall("node")}
 expected=LABELS if mode=="before" else LABELS[1:]
 if len(actionable)!=2*len(expected):return None
 rows={}
 for label in expected:
  a=one(n for n in actionable if n.get("resource-id")==APP+":id/text" and n.get("text")==exact_labels[label])
  p=parent.get(a)
  if p is None or not visible(p) or len(p.findall("node"))!=2:return None
  d=one(n for n in p.findall("node") if selectable(n) and n.get("resource-id")==APP+":id/delete" and n.get("text","")=="")
  if d is None:return None
  l,t,R,b=rect(a);x,y,X,Y=rect(d)
  if not (0<=x-R<=84 and min(b,Y)-max(t,y)>=.65*min(b-t,Y-y) and x>l):return None
  rows[label]=(a,d)
 if len(rows)>1:
  first=rect(rows[LABELS[0]][0]);second=rect(rows[LABELS[1]][0])
  if not first[3]<=second[1] or abs(first[0]-second[0])>12:return None
 active=one(n for n in nodes if n.get("focused")=="true")
 focus=one((label,kind) for label,(a,d) in rows.items() for kind in ("text","delete")
           if (a if kind=="text" else d) is active)
 if focus is None:return None
 return History(window,pid,expected,focus,tuple((rect(a),rect(d)) for a,d in rows.values()),float(at))

def stable(a,b):
 return (type(a) is History and type(b) is History and a.window==b.window and a.pid==b.pid
         and a.items==b.items and a.focus==b.focus and a.areas==b.areas and .15<=b.at-a.at<=4.)

def first(a,b):
 if not stable(a,b) or b.items!=LABELS:return None
 label,role=b.focus
 if (label,role)==(LABELS[0],"text"):return "DPAD_RIGHT"
 if (label,role)==(LABELS[1],"text"):return "DPAD_UP"
 # Explicitly refuse input from another row's delete button rather than guessing horizontal focus.
 return None

def confirmed_delete(previous,first_sample,last):
 # No Center for initial right-hand focus or a reused/changed dialog.
 if (not stable(first_sample,last) or type(previous) is not History or
     previous.window!=last.window or previous.pid!=last.pid or previous.items!=last.items or
     previous.focus!=(LABELS[0],"text") or last.focus!=(LABELS[0],"delete") or
     last.areas!=previous.areas or not 0.15<=first_sample.at-previous.at<=6.):
  return None
 return "DPAD_CENTER"

def after(confirmed,a,b):
 return (stable(a,b) and type(confirmed) is History and confirmed.focus==(LABELS[0],"delete")
         and confirmed.items==LABELS and a.window==confirmed.window and a.pid==confirmed.pid
         and .15<=a.at-confirmed.at<=6. and b.items==LABELS[1:])
