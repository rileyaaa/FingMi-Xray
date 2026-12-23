"""Stock ADB boundary for V09 tail; never installs the app or starts Android itself."""
import hashlib,re,runpy,socket,time
from pathlib import Path
D=Path(__file__).resolve().parent
BASE=D.parent
PIN="bac2559a56c85efbfbacd5aa7d5987b41bef1c28501198a1166ce80ad9f5c025"
CLIP=BASE/"p07-focused/timebar-stock.mp4"
M=runpy.run_path(str(D/"detail-tail.py"))
UI=runpy.run_path(str(D/"owned-snapshot.py"))
PKG=M["N"]["PKG"]; ABI="arm64-v8a"
TITLE=M["F"]["DETAILS"]["south"][0]
EPISODES=M["F"]["DETAILS"]["south"][2]
need=M["F"]["need"]
SHA=re.compile(r"[0-9a-f]{64}")
P=runpy.run_path(str(BASE/"tv-ci-media-proof.py"))
P["parse"].__globals__["LABELS"]=frozenset({TITLE})
R=runpy.run_path(str(BASE/"v06-profile/session-release.py"))
S=runpy.run_path(str(BASE/"l05-channel/release.py"))

def clock(sh):
 raw=sh("cat","/proc/uptime",timeout=2)
 m=re.fullmatch(r"([0-9]{1,9}\.[0-9]{2}) [0-9]{1,10}\.[0-9]{2}",raw)
 return round(float(m[1])*1000) if m else None

def read_session(raw,expected,ep,pid):
 if type(raw) is not str or not 0<len(raw)<=700000 or "\0" in raw or (expected,ep)!=(TITLE,EPISODES[0]):return None
 hits=list(re.finditer(r"(?m)^ *package=(\S+) *\r?$",raw))
 own=[i for i,h in enumerate(hits) if h[1]==PKG]
 if len(own)!=1:return None
 i,=own;sub=raw[hits[i].end():hits[i+1].start() if i+1<len(hits) else len(raw)]
 ms=re.findall(r"(?m)^ *metadata: [^\n]*?\bdescription=([^\r\n]*)\r?$",sub)
 if len(ms)!=1:return None
 labels=tuple(x.strip() for x in ms[0].split(","))
 if len(labels)!=3 or labels[0]!=expected or labels[1:].count(ep) not in (1,2) or set(labels[1:])-{"null","",ep}:return None
 val=P["parse"](raw,expected)
 if (not P["same_control_target"](val) or val.position is None or val.updated is None or
      val.record_tag is None or not val.owner or val.owner[0]!=pid or val.owner[2]!=0 or val.active is not True):
  return None
 return val

def witness(d,video,title,ep,*,now=time.monotonic):
 anchor=None; wanted=("VideoActivity",video)
 sh=d.tv["shell"]
 def tick():
  nonlocal anchor
  if d.token()!=wanted:raise ValueError("V09_TAIL_PLAYBACK_WINDOW_CHANGED")
  before=clock(sh);raw=sh("dumpsys","media_session",timeout=4);after=clock(sh);at=now()
  need(d.token()==wanted,"V09_TAIL_PLAYBACK_WINDOW_CHANGED")
  if before is None or after is None or not 0<=after-before<=2200:
   anchor=None;return False
  r=read_session(raw,title,ep,d.pid)
  if r is None or not before-4600<=r.updated<=after+30:
   anchor=None;return False
  if anchor is None:
   anchor=(r,at,after);return False
  a,t,guest=anchor
  need((r.owner,r.record_tag)==(a.owner,a.record_tag),"V09_TAIL_PLAYBACK_RECORD_CHANGED")
  if r.updated==a.updated and (r.position,r.speed)==(a.position,a.speed):return False
  if not 200<=after-guest<=9500:return False
  status=P["publication_pair"](a,r,at-t,anchored=True)
  if status=="POSITION_ADVANCED":return True
  if status in ("POSITION_MOVED_BACK","POSITION_JUMP_IMPLAUSIBLE","POSITION_RATE_CHANGED"):
   raise ValueError("V09_TAIL_POSITION_NOT_CONTINUOUS")
  return False
 return d.until(tick,"V09_TAIL_PLAYBACK_NOT_ADVANCING",18) is True

def release(d,home,j,*,now=time.monotonic):
 expected=("HomeActivity",home);sh=d.tv["shell"]
 first=None
 def tick():
  nonlocal first
  begin=now()
  if d.token()!=expected:raise ValueError("V09_TAIL_RELEASE_HOME_WRONG")
  raw=sh("dumpsys","media_session",timeout=4)
  act=sh("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=4)
  if d.token()!=expected:raise ValueError("V09_TAIL_RELEASE_HOME_WRONG")
  if not R["complete_stack_absent"](raw,0) or S["service_status"](act)!="RELEASED":
   first=None;return False
  with j.lock:
   if j.fault:raise ValueError(j.fault)
   if any(x>=(begin if first is None else first[0]) for x in j.media_attempts):
    raise ValueError("V09_TAIL_MEDIA_AFTER_HOME")
  end=now()
  if first is None:first=(begin,end);return False
  return .3<=end-first[1]<=9
 return d.until(tick,"V09_TAIL_SESSION_AND_SERVICE_RELEASE",16) is True

def checked_clip():
 need(CLIP.is_file() and not CLIP.is_symlink() and not CLIP.parent.is_symlink()
      and CLIP.stat().st_size==24246,"V09_TAIL_CLIP_SCOPE")
 raw=CLIP.read_bytes()
 need(hashlib.sha256(raw).hexdigest()==PIN and raw[4:8]==b"ftyp","V09_TAIL_CLIP_PIN")
 return raw

def run(tv,vod,provision,report,abi,apk_hash,deadline,*,same_install,reverse,playback_only=False,finite_detail=False,metadata_only=False):
 # Caller must use installed same-job stock, isolated emulator and the owned
 # installation/cleanup executor. No extra APK, test rights or injected source state.
 need(all(type(v) is bool for v in (playback_only,finite_detail,metadata_only)) and sum((playback_only,finite_detail,metadata_only))<=1 and abi==ABI and type(apk_hash) is str and SHA.fullmatch(apk_hash) and type(deadline) is float
      and 390<=deadline-time.monotonic()<=1120 and {n for _,n in socket.if_nameindex()}=={"lo"},
      "V09_TAIL_STOCK_SCOPE")
 sh=tv["shell"];adb=tv["adb"]
 need(tuple(sh("getprop",n,timeout=3) for n in ("ro.build.version.sdk","ro.kernel.qemu",
      "ro.dalvik.vm.native.bridge","sys.boot_completed"))==("30","1","libndk_translation.so","1")
      and same_install(sh,apk_hash) and adb("reverse","--list",timeout=4)=="","V09_TAIL_STOCK_SCOPE")
 pid=sh("pidof",PKG,timeout=3)
 need(type(pid) is str and re.fullmatch(r"[1-9][0-9]{0,7}",pid),"V09_TAIL_STOCK_PID")
 driver=UI["reader"](M["N"])(tv,vod,int(pid),deadline)
 raw=None if finite_detail or metadata_only else checked_clip()
 meta=(runpy.run_path(str(D/("metadata-only-catalogue.py" if metadata_only else "finite-metadata.py")))
       if finite_detail or metadata_only else None)
 def observed(value):print("V09_STAGE_OBSERVATION",value,flush=True)
 poster=vod["synthetic_poster"]()
 fixture=meta["fixture"](poster) if meta is not None else M["fixture"](poster,raw,hold_detail=not playback_only,observe=observed)
 with fixture as (origin,j):
  with reverse(tv,int(origin.rsplit(":",1)[1])):
   provision(tv,origin,j) # standard Settings UI synthetic config; existing start_config in v84
   verify=lambda w,t,e:witness(driver,w,t,e)
   stopped=lambda home:release(driver,home,j)
   if meta is not None:
    home,terminal=meta["trial"](driver,j,stopped,report)
    need(driver.token()==("HomeActivity",home) and terminal==meta["STEPS"][-1] and not j.media,
         "V09_METADATA_ONLY_RETURN" if metadata_only else "V09_FINITE_DETAIL_RETURN")
    if metadata_only:need(j.no_play(),"V09_METADATA_ONLY_REQUEST_AFTER_BACK")
   elif playback_only:
    M["playback_only"](driver,j,len(raw),verify,stopped,report)
   else:
    M["trial"](driver,j,len(raw),verify,stopped,report,observe=observed)
 need(adb("reverse","--list",timeout=4)=="" and same_install(sh,apk_hash),
      "V09_TAIL_STOCK_TRACE_CLEANUP")
 # Only an outer executor after verified own uninstall can issue final receipt fact.
 return True
