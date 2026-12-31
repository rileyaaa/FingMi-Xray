#!/usr/bin/env python3
"""Ordinary Settings wallpaper A/B/C and actual authored Home pixels.
No private image, product hook, instrumented APK, Core or personal device.
"""
from pathlib import Path
import hashlib,os,runpy,tempfile,time,shlex,types,re
PINS={'tv-ci-live-import.py': 'fe409637f50aa5102fd0365490d6844e42bda805a4223f0e9ae0bcb1f937fa44', 'tv-ci-background.py': '159b4ffee7ee853e626328b81dd9b34d5ca4add5ea32b9f7d3ca83acadf95340', 'a06-wallpaper/wall-hosted.py': '5fa2c7b813cbe5f8e98eb9142ca844e42707969f01aa4b326a4b918b2ac26aa3', 'a06-wallpaper/wall-stock-settings.py': 'd9a9de3b09a9960a0902a3c66a8c64038baba32f585ade11212f9b0620e180c8', 'a06-wallpaper/wall-journey.py': '4f88df879610c8697ad45111d7c29619e626dafb2ac8ea5b178dd306b900beaf', 'a06-wallpaper/wall-visible.py': '3319987f8553f69010b224f774fac076a69e041170d59ddb05e36c93ca53a7aa', 'a06-wallpaper/fixtures/a-animated.gif': '3f7fc7bb5ca0b18e072f4a0ffa0906b5e06332150e82a4cdefeb11b51268ad86', 'a06-wallpaper/fixtures/b-invalid.bin': '0474323c14f82aa3b0bb7ab4d2d8ed82e1329d2d7993042f4d8e74884304d2db', 'a06-wallpaper/fixtures/c-static.png': '29aed6278504270afe90a6543365268a9f884d042709cb4b9383a7ce5449664b'}

def current_pixels(pixel):
 # Actual 598 Home captures show the toolbar tiles covering the legacy
 # top-left 16/22/28% x 22/28/34% probes. Probe the four authored quadrants
 # below those tiles, without changing palette/tolerance/6-of-9 or timing.
 # This is a test-layout adaptation, not a product or screenshot mutation.
 classify=pixel['classify'];ordered=pixel['ordered']
 assert classify.__globals__['COLUMNS']==((16,22,28),(72,78,84))
 assert classify.__globals__['ROWS']==((22,28,34),(67,73,79))
 adapted=types.FunctionType(classify.__code__,dict(classify.__globals__,COLUMNS=((34,39,44),(72,78,84)),ROWS=((39,42,45),(67,73,79))))
 judge=types.FunctionType(ordered.__code__,dict(ordered.__globals__,classify=adapted))
 return adapted,judge

def current_notice(raw,pid,package,failures):
 # API30's real TextToastRecord contains a multiline Glide error. Preserve
 # the exact active queue, PID/package, localized first line, duration and
 # bounded payload. This is a queued normal notice, not a visible-text claim.
 if type(raw) is not str or not 0<len(raw)<=512000 or type(pid) is not str or not re.fullmatch(r"[1-9][0-9]{0,9}",pid):return False
 lines=raw.splitlines();hits=[i for i,x in enumerate(lines) if x=="  Toast Queue:"]
 if len(hits)!=1 or hits[0]==0 or lines[hits[0]-1]!="Current Notification Manager state:":return False
 start=end=hits[0]+1
 while end<len(lines) and lines[end].strip():end+=1
 if end==len(lines):return False
 payload="\n".join(lines[start:end]);possible="|".join(map(re.escape,failures))
 pattern=(r"(?m)^ {4}TextToastRecord\{[a-f0-9]+ "+pid+":"+re.escape(package)+
          r"/u0a[0-9]+ token=[^\r\n]{1,160}? text=(?:"+possible+
          r")(?:(?:\\n|\n)[^{}\r\n]{1,250}){0,8} duration=1\}[ \t]*$")
 return len(re.findall(pattern,payload))==1

def toast_queue_absent(raw):
 return (type(raw) is str and 0<len(raw)<=512000 and
         raw.splitlines().count('Current Notification Manager state:')==1 and
         not any(line.strip()=='Toast Queue:' for line in raw.splitlines()))

def stage(reference,folder,package):
 runpy.run_path(str(Path(__file__).with_name('android-storage-ui.py')))['stage'](reference,folder,package)
 for name,pin in PINS.items():
  raw=(reference/'scripts/media-source'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin,'WALL_HELPER_IDENTITY'
  target=folder/name;target.parent.mkdir(parents=True,exist_ok=True)
  if not name.endswith('.py'):target.write_bytes(raw);continue
  text=raw.decode()
  if name in ('tv-ci-live-import.py','a06-wallpaper/wall-hosted.py','a06-wallpaper/wall-stock-settings.py'):
   before='PKG="com.fongmi.android.tv"';assert text.count(before)==1;text=text.replace(before,'PKG="'+package+'"')
  if name in ('tv-ci-background.py','a06-wallpaper/wall-hosted.py'):
   # Test application id differs; actual activity/service namespace does not.
   text=text.replace('PKG+"/.','PKG+"/com.fongmi.android.tv.')
  if name=='tv-ci-live-import.py':
   assert text.count('PKG+short')==2;text=text.replace('PKG+short','"com.fongmi.android.tv"+short')
  target.write_text(text)

def run(old,reference,package,result,save,output):
 assert result['abi']=='arm64-v8a'
 row=result['wallpaper_ui_case']={'state':'STARTED','phases':[],'scope':'ordinary Settings URL confirmation, actual complete synthetic HTTP bodies, visible GIF motion retained after invalid replacement then static image accepted; no video wallpaper or physical TV claim'};save()
 assert old['shell']('pm','clear',package)=='Success','WALL_RESET';old['start']()
 with tempfile.TemporaryDirectory(prefix='tv598-wall-ui-')as folder:
  folder=Path(folder);stage(reference,folder,package)
  live=runpy.run_path(str(folder/'tv-ci-live-import.py'));storage=runpy.run_path(str(folder/'tv-ci-source-storage.py'))
  hosted=runpy.run_path(str(folder/'a06-wallpaper/wall-hosted.py'));bg=runpy.run_path(str(folder/'tv-ci-background.py'))
  journey=hosted['J'];adapter=hosted['A'];deadline=time.monotonic()+760
  original_notified=adapter['notified']
  notice=lambda raw,pid:current_notice(raw,pid,package,adapter['FAILS'])
  # Both pre-confirm absence and post-body presence use the same parser.
  adapter['Ordinary'].normal_settings_save.__globals__['notified']=notice
  adapter['Ordinary'].normal_error_notification.__globals__['notified']=notice
  # Preserve the original causal/palette/timing assertions; adapt only probe
  # coordinates to the observed current Home layout. Record only bounded
  # synthetic classifications and time deltas so a failed pair is diagnosable.
  pixel=journey['P'];classifier,original_ordered=current_pixels(pixel)
  def observed_ordered(samples,**kwargs):
   assert kwargs['geometry']==(1280,720),'WALL_CURRENT_LAYOUT_GEOMETRY'
   observation={'kind':kwargs['kind'],'geometry':kwargs['geometry'],'gate':kwargs['gate'],'samples':[]}
   for index,(at,who,png) in enumerate(samples):
    # Only known synthetic Home content after the normal owner witnesses.
    # Save after timed sampling so artifact I/O cannot alter the verdict.
    name='wall-'+str(len(row.get('pixel_observations',[])))+'-'+str(index)+'.png'
    (output/name).write_bytes(png)
    observation['samples'].append({'at':at,'capture_file':name,'owner_matches':who==kwargs['owner'],'png_sha256':hashlib.sha256(png).hexdigest(),'class':classifier(png,kwargs['geometry'])})
   verdict=original_ordered(samples,**kwargs);observation['accepted']=verdict
   row.setdefault('pixel_observations',[]).append(observation);save()
   print('TV598_WALL_PIXEL_RECEIPT',observation,flush=True)
   return verdict
  pixel['ordered']=observed_ordered
  active=live['Bound'](old,deadline-42,time.monotonic,time.sleep);clean=live['Bound'](old,deadline-15,time.monotonic,time.sleep)
  pid=old['shell']('pidof',package);assert pid.isdecimal(),'WALL_PID'
  def owner():
   # The same seven ordered current-window/PID/activity/geometry witnesses,
   # delivered in one ADB shell instead of seven transport round trips.
   commands=[('dumpsys','window','displays'),('pidof',package),('dumpsys','activity','activities'),('dumpsys','window','displays'),('pidof',package),('wm','size'),('dumpsys','window','displays')]
   marker=lambda i:'__TV598_WALL_OWNER_'+str(i)+'__'
   script='; '.join("printf '\\n"+marker(i)+"\\n'; "+shlex.join(c) for i,c in enumerate(commands))+"; printf '\\n"+marker(len(commands))+"\\n'"
   raw=clean.sh('sh','-c',script,timeout=7)
   parts=[]
   for i in range(len(commands)):
    assert raw.count(marker(i))==1,'WALL_OWNER_PACKET'
    parts.append(raw.split(marker(i),1)[1].split(marker(i+1),1)[0].strip())
   assert raw.count(marker(len(commands)))==1,'WALL_OWNER_PACKET'
   next_call=0
   def replay(*args,**kwargs):
    nonlocal next_call
    assert tuple(args)==commands[next_call],'WALL_OWNER_QUERY_ORDER'
    answer=parts[next_call];next_call+=1;return answer
   observed=hosted['home_owner'](replay,bg,pid)
   assert observed is None or next_call==len(commands),'WALL_OWNER_QUERY_INCOMPLETE'
   return observed
  assert owner() is not None,'WALL_HOME_OWNER'
  # Only source-picker methods are used; the old media-proof facade is absent
  # so an accidental media-test call fails rather than manufacturing a receipt.
  d=live['driver'](storage,{},active,clean,'0000000000000000');d.pid=pid
  original_shell=d.sh
  def observed_shell(*args,**kwargs):
   value=original_shell(*args,**kwargs)
   if args==('dumpsys','notification') and isinstance(value,str):
    lines=value.splitlines();start=next((i for i,line in enumerate(lines) if line.strip()=='Toast Queue:'),None)
    section=[]
    if start is not None:
     for line in lines[start:start+10]:
      if section and not line.strip():break
      section.append(line[:400])
    note={'at':int(time.monotonic()*1000),'queue_found':start is not None,'toast_queue':section,'matches_original_parser':original_notified(value,pid),'matches_current_parser':notice(value,pid)}
    row.setdefault('notification_observations',[]).append(note)
    row['notification_observations']=row['notification_observations'][-30:]
    save();print('TV598_WALL_TOAST_OBSERVATION',note,flush=True)
   return value
  d.sh=observed_shell
  def settings():
   assert owner() is not None,'WALL_SETTINGS_HOME_OWNER'
   old['settings']();d.screen('SettingActivity')
  d.home_settings=settings
  def now():return int(time.monotonic()*1000)
  def quiet(expected,cut):
   cur=owner()
   if cur is None or cur[0]!=expected:return False
   raw=clean.sh('dumpsys','media_session',timeout=4)
   service=clean.sh('dumpsys','activity','services',package+'/com.fongmi.android.tv.service.PlaybackService',timeout=4)
   return ('MEDIA SESSION SERVICE' in raw and ('package='+package) not in raw and bg['service_state'](service)==bg['ABSENT'] and owner()==cur and now()<cut)
  sdk=Path(os.environ['ANDROID_HOME'])/'platform-tools/adb'
  def photo(cut):
   started=now()
   note={'started':started,'cut':cut}
   try:
    raw=hosted['camera'](sdk,min(cut/1000.,time.monotonic()+1.999),clock=time.monotonic)
    note.update(ended=now(),bytes=len(raw));return raw
   except ValueError as failure:
    note.update(ended=now(),failure=str(failure));raise
   finally:
    row.setdefault('capture_transport',[]).append(note);save()
  class SettledOrdinary(adapter['Ordinary']):
   def normal_error_notification(self,ack,complete,cut):
    witnessed=super().normal_error_notification(ack,complete,cut)
    if witnessed is None:return None
    # Actual seventh-run PNGs show the long normal Toast covering two lower
    # probes. Wait for its ordinary disappearance before returning Home;
    # keep the original observed-error causal gate and all pixel thresholds.
    absent=0
    def settled():
     nonlocal absent
     if self.d.sh('pidof',package,timeout=3)!=pid:return False
     raw=self.d.sh('dumpsys','notification',timeout=4)
     absent=absent+1 if toast_queue_absent(raw) else 0
     return absent>=2 and self.d.sh('pidof',package,timeout=3)==pid
    if not self.wait(settled,cut):return None
    row['notification_settled']={'error_witnessed':witnessed,'queue_absent_at':now(),'consecutive_absent_samples':absent};save()
    return witnessed
  io=SettledOrdinary(d,pid=pid,home_token=owner,photo=photo,clean=quiet,route_clear=lambda:old['adb']('reverse','--list',timeout=4)=='',ms=now,contract=journey)
  def phase(value):
   assert value==journey['STEPS'][len(row['phases'])],'WALL_PHASE_ORDER'
   row['phases'].append(value);save();print('TV598_WALL_PHASE',value,flush=True)
  assert journey['run'](io,phase,ms=now,deadline=int((deadline-20)*1000),reverse=lambda port:hosted['owned_route'](active,clean,port)) is True
  assert tuple(row['phases'])==journey['STEPS'] and old['shell']('pidof',package)==pid,'WALL_ACCEPTANCE_INCOMPLETE'
  row['state']='PASS';save()
