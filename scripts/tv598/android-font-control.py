#!/usr/bin/env python3
"""One disposable native font control, exact owned result, synthetic screenshot."""
import hashlib,json,os,re,runpy,socket,subprocess as sp,sys,time
from pathlib import Path
root,sdk,reference,control=map(Path,sys.argv[1:]);entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')))
env=json.loads((root/'environment.json').read_text());assert os.getuid()!=0 and os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
old=entry['load_reference'](reference);old['sdk_tools'](root,sdk);adb=old['adb'];shell=old['shell'];pkg='org.fingmi.tv598fontcontrol'
manifest=json.loads((control/'CONTROL.json').read_text());assert manifest['state']=='DIAGNOSTIC_NOT_TV_APK'
apk=control/'control.apk';assert hashlib.sha256(apk.read_bytes()).hexdigest()==manifest['control_sha256']
out=root/'font-control-results';out.mkdir();report={'scope':'separate no-network font diagnostic, not ordinary TV app acceptance','input':manifest,'state':'STARTED'}
def save():(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
proc=None;installed=False;save()
try:
 adb('start-server');assert adb('devices').strip()=='List of devices attached'
 with (out/'emulator.log').open('w') as log:proc=sp.Popen([str(sdk/'emulator/emulator'),'-avd',entry['AVD'],'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
 old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240);assert shell('getprop','ro.build.version.sdk')=='30'
 assert 'package:'+pkg not in shell('pm','list','packages',pkg).splitlines()
 result=adb('install','-t','--streaming','--no-incremental',apk,check=False,timeout=180);assert result.returncode==0 and 'Success' in result.stdout;installed=True
 path=shell('pm','path',pkg);assert re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path);assert shell('sha256sum',path[8:]).split()[0]==manifest['control_sha256']
 shell('input','keyevent','WAKEUP');shell('wm','dismiss-keyguard',check=False);shell('am','start','-W','-n',pkg+'/.MpvFontControl',timeout=30)
 fields=set('FINAL_CUE_AUTHORED FINAL_TIME_MS FINAL_SUB_START_MS FINAL_SUB_END_MS FINAL_VISIBLE_READ FINAL_PRIMARY_VISIBLE FINAL_SID_READ FINAL_SID OWNED_CALLBACK_REGISTERED OWNED_READ_CALLS OWNED_SEEK_CALLS STYLE_UNCHANGED_SKIPS SWITCH_PAUSE_SET SECOND_SID_SET FIRST_SID_RESTORED CUE_TEXT_AFTER_PAUSED_SWITCH STYLE_DELAY_SECONDS CUE_TEXT_AFTER_STYLE SYSTEM_FONT_PRESENT SYSTEM_FONT_READABLE INIT_OPTION_FAILURES INITIALIZED LOAD_SUBMITTED SID_SET FILE_LOADED STYLE_ATTEMPTED MISSING_OPTION_MASK SET_FAILURE_MASK READBACK_MISMATCH_MASK CUE_TEXT_SEEN FONT_FILE_LOGS FONT_SELECT_LOGS MISSING_GLYPH_LOGS NONE_PROVIDER_LOGS PAUSE_SET'.split())
 raw=''
 for _ in range(80):
  raw=shell('run-as',pkg,'cat','files/receipt',check=False).stdout.strip()
  if raw.endswith('PROBE_DONE') or raw.startswith('JAVA_FAILURE='):break
  time.sleep(1)
 if not raw.endswith('PROBE_DONE'):
  phase=shell('run-as',pkg,'cat','files/phase',check=False).stdout.strip()
  if phase in {'THREAD','CPP','FFMPEG','ASS','PLACEBO','MPV','JNI','MEDIA','FONT_OPTIONS'}:report['last_phase']=phase
  if re.fullmatch(r'JAVA_FAILURE=[A-Za-z0-9_.]{1,150}',raw):report['java_failure_type']=raw.split('=',1)[1]
  report['state']='INCOMPLETE_DIAGNOSTIC';save();print('TV598_FONT_CONTROL_INCOMPLETE',report.get('last_phase'),report.get('java_failure_type'),flush=True)
 assert raw.endswith('PROBE_DONE'),'FONT_CONTROL_INCOMPLETE'
 values={}
 for line in raw.splitlines()[:-1]:
  k,v=line.split('=');assert k in fields and k not in values and re.fullmatch(r'[0-9]{1,8}',v);values[k]=int(v)
 assert set(values)==fields or set(values)==fields-{'SYSTEM_FONT_READABLE'}
 report['observed']=values;save()
 pid=shell('pidof',pkg);assert pid.isdecimal();assert re.search(r'mCurrentFocus=Window\{[^\n]+ '+re.escape(pkg)+r'/',shell('dumpsys','window'))
 png=sp.run([str(sdk/'platform-tools/adb'),'-s','emulator-5554','exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=12).stdout
 assert png.startswith(b'\x89PNG\r\n\x1a\n') and 24<len(png)<8000000;(out/'synthetic-control.png').write_bytes(png);report['png_sha256']=hashlib.sha256(png).hexdigest();report['state']='OBSERVED_NOT_PRODUCT_ACCEPTANCE';print('TV598_FONT_CONTROL',json.dumps(values,sort_keys=True),flush=True)
finally:
 if installed:report['cleanup']=adb('uninstall',pkg,check=False).returncode==0
 if proc is not None:
  adb('emu','kill',check=False)
  try:proc.wait(timeout=20)
  except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
 adb('kill-server',check=False);save()
