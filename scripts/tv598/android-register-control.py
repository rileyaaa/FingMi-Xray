#!/usr/bin/env python3
"""Observe declared capability versus C-only register access, separate fresh processes."""
from pathlib import Path
import ast,hashlib,json,os,re,runpy,socket,subprocess as sp,sys,time
root,sdk,reference,control=map(Path,sys.argv[1:]);entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')));env=json.loads((root/'environment.json').read_text())
assert os.getuid()!=0 and os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
old=entry['load_reference'](reference);old['sdk_tools'](root,sdk);adb=old['adb'];shell=old['shell'];package='org.fingmi.tv598registercontrol'
crash_formatter=runpy.run_path(str(reference/'scripts/xray-android-repro/native-crash-summary.py'))
crash_formatter['classify'].__globals__['PACKAGE']=package
# Reuse only the existing owned-process redactor, not the old control runner.
mod=ast.parse(Path(__file__).with_name('android-bridge-control.py').read_text())
exec(compile(ast.Module(body=[n for n in mod.body if isinstance(n,ast.FunctionDef) and n.name in ('crash_buffer','crash_details')],type_ignores=[]),'owned-crash-reader','exec'),globals())
out=root/'register-results';out.mkdir();report={'scope':'C/JNI only in fresh permissionless diagnostic processes; no Go or Xray, no product/library/image changes; missing register support is not a TV or Hisense result','results':[]};proc=None
def save():(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
manifest=json.loads((control/'CONTROL.json').read_text());assert manifest['state']=='C_ONLY_CAPABILITY_DIAGNOSTIC_NOT_PRODUCT_OR_GO'
try:
 adb('start-server');assert adb('devices').strip()=='List of devices attached'
 with (out/'emulator.log').open('w') as log:proc=sp.Popen([str(sdk/'emulator/emulator'),'-avd',entry['AVD'],'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
 old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240);report['device']=entry['verify_device'](old,30,reference)
 for item in manifest['apks']:
  assert shell('pm','path',package,check=False).stdout.strip()==''
  apk=control/item['file'];assert hashlib.sha256(apk.read_bytes()).hexdigest()==item['sha256'];row=dict(item,cases=[]);report['results'].append(row);owned=False;save()
  try:
   assert 'Success' in adb('install','-t','--streaming','--no-incremental',apk,timeout=120);owned=True
   path=shell('pm','path',package);assert re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path) and shell('sha256sum',path[8:]).split()[0]==item['sha256']
   assert re.search(r'primaryCpuAbi='+re.escape(item['abi'])+r'\b',shell('dumpsys','package',package))
   for mode in ([0,1,4] if item['abi']=='x86_64' else [0,1,2,3,4,5,6]):
    shell('am','force-stop',package);assert shell('pm','clear',package)=='Success'
    case={'mode':mode,'state':'STARTED'};row['cases'].append(case);save();before=crash_buffer();shell('am','start','-W','-n',package+'/.RegisterControl','--ei','mode',str(mode),timeout=30)
    for _ in range(30):
     raw=shell('run-as',package,'cat','files/phases',check=False).stdout.strip();lines=raw.splitlines()
     if lines and all(re.fullmatch(r'LOAD_ENTER|LOAD_RETURN|HWCAP_[0-9]{1,20}|PROBE_ENTER_[0-6]|PROBE_RETURN_[0-9]{1,20}|NOT_ADVERTISED|PASS|JAVA_FAILURE',x) for x in lines):case['phases']=lines
     if lines and lines[-1] in ['PASS','NOT_ADVERTISED','JAVA_FAILURE']:break
     time.sleep(.3)
    phase=case.get('phases',[]);case['state']='PASS' if phase and phase[-1]=='PASS' else 'SKIPPED_NOT_ADVERTISED' if phase and phase[-1]=='NOT_ADVERTISED' else 'INCOMPLETE_OR_CRASHED'
    case['process_alive']=shell('pidof',package,check=False).returncode==0
    if case['state']=='INCOMPLETE_OR_CRASHED':case['diagnostic']=crash_details(before,crash_buffer())
    print('TV598_C_REGISTER',item['abi'],mode,case,flush=True);save()
  finally:
   if owned:row['cleanup']=adb('uninstall',package,check=False).returncode==0
   save()
 assert len(report['results'])==2
 for r in report['results']:assert r.get('cleanup') and [c['state'] for c in r['cases'][:2]]==['PASS','PASS'],'C_BASELINE_FAILED'
finally:
 if proc is not None:
  adb('emu','kill',check=False)
  try:proc.wait(timeout=20)
  except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
 adb('kill-server',check=False);save()
