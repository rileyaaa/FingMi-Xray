#!/usr/bin/env python3
"""Same TV draft UI with native x86 JNI: separate diagnostic, never ARM evidence."""
from pathlib import Path
import hashlib,json,os,re,runpy,socket,subprocess as sp,sys
root,sdk,reference,control=map(Path,sys.argv[1:]);entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')));env=json.loads((root/'environment.json').read_text())
assert os.getuid()!=0 and os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
old=entry['load_reference'](reference);old['sdk_tools'](root,sdk);adb=old['adb'];shell=old['shell'];package=entry['PACKAGE'];record=json.loads((control/'CONTROL.json').read_text());assert record['state']=='NATIVE_X86_DIAGNOSTIC_NOT_ARM_OR_DELIVERY_APK' and record['abi']=='x86_64'
out=root/'x86-draft-results';out.mkdir();report={'scope':'Original 14215 TV DEX/resources with matching same-source native x86 JNI only; not original split APK, playback, ARM translated or physical acceptance','input':record,'results':[]};proc=None;owned=False
row={'abi':'x86_64','state':'STARTED'};report['results'].append(row)
def save():(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
try:
 adb('start-server');assert adb('devices').strip()=='List of devices attached'
 with (out/'emulator.log').open('w') as log:proc=sp.Popen([str(sdk/'emulator/emulator'),'-avd',entry['AVD'],'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
 old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240);report['device']=entry['verify_device'](old,30,reference);save()
 shell('settings','put','secure','show_ime_with_hard_keyboard','0')
 for name in ('window_animation_scale','transition_animation_scale','animator_duration_scale'):shell('settings','put','global',name,'0')
 # Preserve the exact owned install result; never log arbitrary app/node data.
 assert shell('pm','path',package,check=False).stdout.strip()==''
 apk=control/record['file'];assert hashlib.sha256(apk.read_bytes()).hexdigest()==record['sha256']
 install=adb('install','-g','--streaming','--no-incremental',apk,timeout=240,check=False)
 row['install_code']=install.returncode;row['install_error_labels']=re.findall(r'INSTALL_[A-Z0-9_]+',install.stdout);save()
 assert install.returncode==0 and 'Success' in install.stdout.splitlines(),'DIAGNOSTIC_APK_INSTALL'
 owned=True;path=shell('pm','path',package);assert re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path) and shell('sha256sum',path[8:]).split()[0]==record['sha256']
 assert re.search(r'primaryCpuAbi=x86_64\b',shell('dumpsys','package',package))
 shell('appops','set',package,'MANAGE_EXTERNAL_STORAGE','allow');row['installation']='PASS';save()
 entry['baseline'](old,'x86_64-diagnostic');row['entry']='PASS';save()
 old['draft_suite']('x86_64-diagnostic');row['offline_draft_journey']='PASS';row['state']='PASS_DIAGNOSTIC_ONLY';save()
except Exception as error:
 import re
 row.update(state='FAIL_DIAGNOSTIC',failure=str(error) if re.fullmatch(r'[A-Z0-9_]{1,100}',str(error)) else type(error).__name__);save();raise
finally:
 if not owned:
  try:
   installed=shell('pm','path',package,check=False).stdout.strip()
   if re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',installed):owned=shell('sha256sum',installed[8:]).split()[0]==record['sha256']
  except Exception:pass
 if owned:row['cleanup']=adb('uninstall',package,check=False).returncode==0
 if proc is not None:
  adb('emu','kill',check=False)
  try:proc.wait(timeout=20)
  except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
 adb('kill-server',check=False);save()
