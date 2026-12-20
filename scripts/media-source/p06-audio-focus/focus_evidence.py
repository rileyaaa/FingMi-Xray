"""Read-only P06 audio focus evidence; no guest, audio capture, logs, or network here."""
from dataclasses import dataclass,field
import math
import re
from pathlib import Path
import runpy

ROOT=Path(__file__).resolve().parent
MEDIA=runpy.run_path(str(ROOT.parent/'tv-ci-media-proof.py'))
PKG='com.fongmi.android.tv'
PULSE='org.fingmi593.audiofocus'
LABEL='Atlas Audio Focus 593'
EPISODE='Atlas Episode One'
# Share the reviewed scoped session parser. The specialization runs in
# its own namespace and never changes the original default labels.
MEDIA['parse'].__globals__['LABELS']=frozenset({LABEL})
HEADER='Audio Focus stack entries (last is top of stack):'
ROW=re.compile(r'  source:(?P<binder>[A-Za-z0-9@.$]{2,120}) -- pack: (?P<pkg>[a-zA-Z0-9_.]{3,80})'
     r' -- client: (?P<client>[A-Za-z0-9@.$:_-]{2,180}) -- gain: (?P<gain>GAIN|GAIN_TRANSIENT)'
     r' -- flags: (?P<flags>[A-Z_|]{0,60}) -- loss: (?P<loss>none|LOSS_TRANSIENT)'
     r' -- notified: (?P<notified>true|false) -- uid: (?P<uid>[1-9][0-9]{0,9})'
     r' -- attr: AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_(?:UNKNOWN|MUSIC)'
     r'(?: [^\r\n]{1,240})? -- sdk:(?:[2-4][0-9])')

@dataclass(frozen=True)
class Focus:
    package:str
    uid:int
    gain:str
    loss:str
    binder:str=field(repr=False)
    client:str=field(repr=False)

    def owner(self):return self.package,self.uid,self.binder,self.client


def current(raw,app_uid,probe_uid):
    """Take only the immediate live API30 stack, never cached event history."""
    if type(raw) is not str or not 0<len(raw)<=1024*1024:return None
    if not (type(app_uid) is int and type(probe_uid) is int and
            min(app_uid,probe_uid)>=10000 and max(app_uid,probe_uid)<=19999 and app_uid!=probe_uid):return None
    lines=raw.splitlines()
    headers=[i for i,l in enumerate(lines) if l==HEADER]
    if len(headers)!=1:return None
    j=headers[0]+1
    entries=[]
    while j<len(lines) and lines[j].strip():
        m=ROW.fullmatch(lines[j]);j+=1
        if m is None or len(entries)==2:return None
        key={PKG:app_uid,PULSE:probe_uid}.get(m['pkg'])
        # Media3 1.11.1's normal EXO USAGE_MEDIA request allows delayed
        # focus (Android 11 dumps DELAY_OK). The ordinary transient tester
        # explicitly disallows it. Neither may claim LOCK, pause-on-duck
        # or any other flags. This is a request bit, not a granted-focus
        # proof: the phase must still observe the correct live stack.
        expected_flags={PKG:'DELAY_OK',PULSE:''}.get(m['pkg'])
        if key!=int(m['uid']) or m['flags']!=expected_flags:return None
        entries.append(Focus(m['pkg'],key,m['gain'],m['loss'],m['binder'],m['client']))
    j2=j
    while j2<len(lines) and not lines[j2].strip() and j2-j<5:j2+=1
    if j2>=len(lines) or lines[j2]!='No external focus policy':return None
    remainder=[line.strip() for line in lines[j2+1:j2+12] if line.strip()]
    if len(remainder)<2 or not remainder[0].startswith('Notify on duck:') or remainder[1]!='In ring or call: false':return None
    if len({e.package for e in entries})!=len(entries):return None
    return tuple(entries)

@dataclass(frozen=True)
class Observed:
    at:float
    window:str=field(repr=False)
    pid:int
    stack:tuple|None=field(repr=False)
    media:object=field(repr=False)


def episode_match(session):
    if type(session) is not str or len(session)>1024*1024:return False
    rows=list(MEDIA['PACKAGE_LINE'].finditer(session))
    own=[i for i,row in enumerate(rows) if row[1].strip()==PKG]
    if len(own)!=1:return False
    i,=own
    section=session[rows[i].end():rows[i+1].start() if i+1<len(rows) else len(session)]
    values=re.findall(r'(?m)^[ \t]*metadata: [^\r\n]*?\bdescription=([^\r\n]*)$',section)
    # A single fixture title does not authorize a different episode.
    if len(values)!=1 or [x.strip() for x in values[0].split(',')][:2]!=[LABEL,EPISODE]:return False
    return True


def read(at,window,pid,audio,session,app_uid,probe_uid):
    if not (type(at) is float and math.isfinite(at) and at>=0 and type(pid) is int and pid>0 and
            type(window) is str and re.fullmatch(r'[a-f0-9]{1,16}',window) and type(session) is str and
            len(session)<=1024*1024):return None
    if not episode_match(session):return None
    media=MEDIA['parse'](session,LABEL)
    if (media.owner!=(pid,app_uid,0) or media.active is not True or not media.record_tag or
            media.title!='TITLE_MATCH' or media.updated is None or media.position is None):return None
    return Observed(at,window,pid,current(audio,app_uid,probe_uid),media)


def before_after(*,arm,rel,attempt_end,app_uid,probe_uid,before,transient,after,finished_audio,proper_exit,helper_ended):
    """Finite lower-bound proof. These MediaSession positions do not measure sound."""
    times=(arm,rel,attempt_end)
    if not all(type(t) is float and math.isfinite(t) for t in times) or not arm<rel<attempt_end or not 7.7<=rel-arm<=16:
        return 'P06_PULSE_TIME_UNPROVEN'
    if any(type(pair) is not tuple or len(pair)!=2 or any(type(s) is not Observed for s in pair)
           for pair in (before,transient,after)):return 'P06_TIMELINE_MISSING'
    sequence=before+transient+after
    if not (before[0].at<before[1].at<arm<transient[0].at<transient[1].at<rel<after[0].at<after[1].at<attempt_end):
        return 'P06_TIMELINE_ORDER_UNPROVEN'
    first=before[0]
    if any(x.window!=first.window or x.pid!=first.pid or x.media.owner!=first.media.owner or
           x.media.record_tag!=first.media.record_tag or x.media.title!='TITLE_MATCH' for x in sequence):
        return 'P06_PLAYER_OWNER_CHANGED'
    if any(x.stack is None for x in sequence):return 'P06_AUDIO_STACK_UNPROVEN'
    if any(len(x.stack)!=1 or x.stack[0].package!=PKG or x.stack[0].uid!=app_uid or
           x.stack[0].gain!='GAIN' or x.stack[0].loss!='none' for x in before+after):
        return 'P06_OWN_STOCK_FOCUS_UNPROVEN'
    if any(len(s.stack)!=2 or s.stack[0].loss!='LOSS_TRANSIENT' or s.stack[1].package!=PULSE or
           s.stack[1].uid!=probe_uid or s.stack[1].gain!='GAIN_TRANSIENT' or s.stack[1].loss!='none'
           for s in transient):return 'P06_TRANSIENT_GRANT_UNPROVEN'
    if any(a.stack[0].owner()!=before[0].stack[0].owner() for a in sequence) or \
       transient[0].stack[1].owner()!=transient[1].stack[1].owner():return 'P06_AUDIO_FOCUS_OWNER_CHANGED'
    for pair in (before,after):
        a,b=pair
        if MEDIA['publication_pair'](a.media,b.media,b.at-a.at)!='POSITION_ADVANCED':
            return 'P06_PLAYBACK_PROGRESS_UNPROVEN'
    a,b=transient
    if not (a.media.status==b.media.status=='PAUSED' and .25<=b.at-a.at<=4 and
            a.media.updated>before[1].media.updated and b.media.updated>=a.media.updated and
            0<=b.media.position-a.media.position<=400):return 'P06_FOCUS_PAUSE_UNPROVEN'
    last,returning=b.media,after[0].media
    if (returning.updated<=last.updated or not -175<=returning.position-last.position<=
          (after[0].at-rel)*1000+1250):return 'P06_REGAIN_POSITION_UNPROVEN'
    if helper_ended is not True or proper_exit is not True or current(finished_audio,app_uid,probe_uid)!=():
        return 'P06_FOCUS_OR_SESSION_RELEASE_UNPROVEN'
    return 'P06_TRANSIENT_PAUSE_SAME_TITLE_RESUME_RELEASE'
