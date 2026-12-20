from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from runpy import run_path
import hashlib
p=(Path(__file__).resolve().parent.parent/"tv-ci-media-proof.py")
raw=p.read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="bc82f73cf90b7ae00e05805a3ece38f1eec51807"
proof=run_path(str(p));D=run_path("seek-preview-ledger.py")
S,A=D["Sample"],D["Ack"]
win="synthetic-video-window"
def item(clock,status,position,updated,**kw):
    return S(float(clock),win,NS(**(dict(owner=(910,10147,0),record_tag="only_synthetic_episode",active=True,
                status=status,title="TITLE_MATCH",speed=0. if status=="PAUSED" else 1.,position=position,updated=updated)|kw)))
t=[item(1,"PAUSED",12000,2500),A(2.,win,D["ON_CANCEL"]),item(3.4,"PAUSED",12000,2500),
   item(4.65,"PAUSED",12000,2500),item(5.2,"PAUSED",12000,2500),A(6.,win,D["ON_COMMIT"]),
   item(6.45,"PLAYING",22250,6770),item(7.52,"PLAYING",23320,7840)]
def verdict(tt):return D["envelope"](proof,*tt,cut=12.)
assert len(verdict(t))==2
tests=[
 (2,replace(t[2],clock=3.1),0),(2,item(3.4,"PLAYING",22300,4150),0),
 (2,item(3.4,"PAUSED",22000,4150),0),(3,item(4.65,"PAUSED",12000,2500,title="TITLE_OTHER"),0),
 (4,item(5.2,"PAUSED",12000,2530,record_tag="other"),0),(1,A(2.0,"another",D["ON_CANCEL"]),0),
 (5,A(6.,win,"UNKNOWN"),0),(6,item(6.45,"PAUSED",22150,6770),1),(6,item(6.45,"PLAYING",13250,6770),1),
 (7,item(7.52,"PLAYING",22250,6770),1),(7,item(7.52,"PLAYING",22400,7840),1),
 (7,replace(t[7],window="foreign"),0),(0,item(1,"PAUSED",0,2500),0),
]
for i,v,n in tests:
    x=t.copy();x[i]=v
    assert len(verdict(x))==n,(i,v,n,verdict(x))
print("P07_MEDIASESSION_JOIN 1 full / 13 refusal or partial; cancel position hold and post-OK actual advancing same session")
