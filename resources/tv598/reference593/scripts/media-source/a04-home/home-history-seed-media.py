"""Owned A04 seed playback checks. No package install or inputs."""
import math
import re
import time

PKG="com.fongmi.android.tv"
FILMS=("Atlas Watched North","Atlas Watched South")
FIRST="Atlas Episode One"
CLIPS=("/qa-history-north.mp4","/qa-history-south.mp4")
DETAIL=("detail-atlas-north","detail-atlas-south")
PARTS=re.compile(r"(?m)^[ \t]*package=([^\r\n]*)\r?$")
METADATA=re.compile(r"(?m)^[ \t]*metadata: [^\r\n]*?\bdescription=([^\r\n]*)\r?$")

def owned(raw,proof,title,pid):
    if title not in FILMS or type(raw) is not str or not 0<len(raw)<=32500:return None
    all_parts=list(PARTS.finditer(raw))
    chosen=[i for i,line in enumerate(all_parts) if line[1].strip()==PKG]
    if len(chosen)!=1:return None
    i,=chosen
    metadata=METADATA.findall(raw[all_parts[i].end():all_parts[i+1].start() if i+1<len(all_parts) else len(raw)])
    if len(metadata)!=1:return None
    labels=tuple(x.strip() for x in metadata[0].split(","))
    if len(labels)<2 or labels[:2]!=(title,FIRST):return None
    sample=proof["parse"](raw,title)
    if (sample.active is not True or sample.owner is None or sample.owner[0]!=pid or sample.owner[2]!=0 or
            sample.record_tag is None or sample.position is None or sample.updated is None or
            not proof["same_control_target"](sample)):
        return None
    return sample

def advance(proof,journal,owner,title,detail_gate,media_gate,window,read,wait,need,*,deadline,clock=time.monotonic):
    """No receipt otherwise: exact bodies + two fresh known publications."""
    need(type(deadline) is float and math.isfinite(deadline) and deadline-clock()>=20 and
         type(owner) is tuple and len(owner)==4 and type(owner[0]) is str and
         re.fullmatch(r"[1-9][0-9]{0,9}",owner[0]) is not None and
         type(owner[1]) is str and re.fullmatch(r"[a-f0-9]{1,16}",owner[1]) is not None and owner[2]==PKG and
         owner[3] in (".ui.activity.VideoActivity",PKG+".ui.activity.VideoActivity") and
         title in FILMS and 0.<detail_gate<=media_gate<=clock(),"A04_SEED_MEDIA_SCOPE")
    idx=FILMS.index(title)
    last=None
    def sample():
        nonlocal last
        need(clock()+4<deadline and window()==owner,"A04_SEED_MEDIA_OWNER_OR_TIME")
        if not journal.follows(DETAIL[idx],detail_gate) or not journal.full_since(CLIPS[idx],media_gate):
            last=None
            return None
        raw=read()
        need(clock()+4<deadline and window()==owner,"A04_SEED_MEDIA_OWNER_OR_TIME")
        now=clock()
        seen=owned(raw,proof,title,int(owner[0]))
        if seen is None:
            last=None
            return None
        if last is None:
            last=(now,seen)
            return None
        prior,first=last
        need((first.owner,first.record_tag)==(seen.owner,seen.record_tag),"A04_SEED_MEDIA_SESSION_CHANGED")
        return seen if proof["publication_pair"](first,seen,now-prior)=="POSITION_ADVANCED" else None
    return wait(sample,"A04_SEED_MEDIA_NOT_WITNESSED",min(16.,deadline-clock()-4.))
