"""Private status join: an ordinary input ACK is never a completed play fact."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Sample:
    clock:float
    window:str
    read:object

@dataclass(frozen=True)
class Ack:
    clock:float
    window:str
    result:str

ON_CANCEL="P07_CANCEL_KEY_ACK"
ON_COMMIT="P07_COMMIT_KEY_ACK"
MIN_TAIL=1.24
MAX_GAP=7.0
JUMP=10_000
HOLD=90

def tick(x):
    return type(x) is float and math.isfinite(x) and x>=0

def owned(prior,pt,base):
    # MediaSession record tag is distinct from visible activity; neither alone is enough.
    return (type(pt) is Sample and tick(pt.clock) and bool(pt.window) and pt.window==prior.window and
            pt.read is not None and pt.read.active is True and pt.read.title=="TITLE_MATCH" and
            bool(pt.read.record_tag) and pt.read.record_tag==base.record_tag and
            type(pt.read.owner) is tuple and pt.read.owner==base.owner and
            len(pt.read.owner)==3 and type(pt.read.owner[0]) is int and pt.read.owner[0]>0 and
            type(pt.read.owner[1]) is int and 10000<=pt.read.owner[1]<=19999 and pt.read.owner[2]==0 and
            type(pt.read.position) is int and pt.read.position>=0 and type(pt.read.updated) is int and pt.read.updated>0)

def envelope(proof,base,cancel,after_a,after_b,pre_commit,commit,play_a,play_b,*,cut):
    if not (type(base) is Sample and tick(cut) and owned(base,base,base.read) and base.read.status=="PAUSED" and
            5000<=base.read.position<=52_000 and all(owned(base,s,base.read) for s in (after_a,after_b,pre_commit,play_a,play_b))):
        return ()
    if not (type(cancel) is Ack and type(commit) is Ack and cancel.result==ON_CANCEL and commit.result==ON_COMMIT and
            cancel.window==commit.window==base.window and tick(cancel.clock) and tick(commit.clock) and
            base.clock<cancel.clock<after_a.clock<after_b.clock<=pre_commit.clock<commit.clock<
            play_a.clock<play_b.clock<cut):
        return ()
    if not (MIN_TAIL<=after_a.clock-cancel.clock<=4.5 and
            proof["paused_hold"](after_a.read,after_b.read,after_b.clock-after_a.clock) and
            proof["paused_consistent"](base.read,after_a.read) and
            proof["paused_consistent"](after_b.read,pre_commit.read) and
            pre_commit.clock-after_b.clock<=MAX_GAP and
            max(abs(a.read.position-base.read.position) for a in (after_a,after_b,pre_commit))<=HOLD):
        return ()
    facts=("BACK_CANCELLED_PREVIEW_POSITION_HELD",)
    if not (0<play_a.clock-commit.clock<=MAX_GAP and play_a.read.status==play_b.read.status=="PLAYING" and
            play_a.read.speed==play_b.read.speed==1.0 and
            pre_commit.read.updated<play_a.read.updated<play_b.read.updated and
            JUMP-950<=play_a.read.position-pre_commit.read.position <= JUMP+1400+round((play_a.clock-commit.clock)*1000) and
            proof["publication_pair"](play_a.read,play_b.read,play_b.clock-play_a.clock)=="POSITION_ADVANCED"):
        return facts
    return (*facts,"CONFIRMED_PREVIEW_SEEK_AND_ACTUAL_PROGRESS")
