"""Independent evidence for real media session snapshots; contains no device calls or credentials."""
from dataclasses import dataclass
import re
PKG='com.fongmi.android.tv'
LABELS={'AtlasMKVProof','AtlasAdaptiveH','AtlasAdaptiveD','AtlasStandby','AtlasNetwork','Atlas593'}
STATES={0:'NONE',1:'STOPPED',2:'PAUSED',3:'PLAYING',4:'FORWARDING',5:'REWINDING',6:'BUFFERING',7:'ERROR',8:'CONNECTING',9:'NEXT',10:'PREV',11:'QUEUE'}
@dataclass(frozen=True)
class Read:
 title:str;status:str;position:int|None
def parse(raw,expected):
    if expected not in LABELS:return Read('UNSCOPED_TITLE','UNKNOWN',None)
    blocks=[x for x in re.split(r'(?m)^[ \t]*package=',raw)[1:] if x.splitlines() and x.splitlines()[0].strip()==PKG]
    if len(blocks)!=1:return Read('TITLE_UNVERIFIED','SESSION_MISSING' if not blocks else 'SESSION_AMBIGUOUS',None)
    block=blocks[0]
    lines=re.findall(r'(?m)^[ \t]*metadata: [^\n]*?\bdescription=([^\n]*)$',block)
    if not lines or lines==['null']:title='TITLE_MISSING'
    elif len(lines)!=1:title='TITLE_AMBIGUOUS'
    else:title='TITLE_MATCH' if lines[0].split(',',1)[0].strip()==expected else 'TITLE_OTHER'
    found=re.findall(r'(?m)^\s*state=PlaybackState \{state=(?:[A-Z_]+\()?(\d+)\)?,[ \t]*position=(-?\d+)',block)
    if len(found)!=1:return Read(title,'STATE_MISSING' if not found else 'STATE_AMBIGUOUS',None)
    state,pos=map(int,found[0])
    return Read(title,STATES.get(state,'STATE_UNKNOWN'),pos if 0<=pos<(12*60*60*1000) else None)
def progress_pair(a,b,elapsed):
    if not (0.2<=elapsed<=15):return 'SAMPLE_TIME_INVALID'
    if a.status!='PLAYING' or b.status!='PLAYING':return 'PLAYING_PAIR_ABSENT'
    if a.title!='TITLE_MATCH' or b.title!='TITLE_MATCH':return 'TITLE_PAIR_UNCONFIRMED'
    if a.position is None or b.position is None:return 'POSITION_UNAVAILABLE'
    if b.position<a.position:return 'POSITION_MOVED_BACK'
    if b.position-a.position>=250:return 'POSITION_ADVANCED'
    return 'POSITION_NOT_CONFIRMED'
def same_control_target(proof):
    return proof.title=='TITLE_MATCH' and proof.status=='PLAYING'
