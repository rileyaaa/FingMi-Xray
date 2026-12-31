#!/usr/bin/env python3
"""Compare exact historical/current DEX and native initialization in separate fresh processes."""
from pathlib import Path
import ast,hashlib,json,os,re,runpy,socket,subprocess as sp,sys,time
root,sdk,reference,control=map(Path,sys.argv[1:]);entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')));env=json.loads((root/'environment.json').read_text())
assert os.getuid()!=0 and os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
old=entry['load_reference'](reference);old['sdk_tools'](root,sdk);adb=old['adb'];shell=old['shell'];package='org.fingmi.tv598nativeinputcontrol'
crash_formatter=runpy.run_path(str(reference/'scripts/xray-android-repro/native-crash-summary.py'))
crash_formatter['classify'].__globals__['PACKAGE']=package
# Reuse only the existing owned-process redactor, not the old control runner.
mod=ast.parse(Path(__file__).with_name('android-bridge-control.py').read_text())
exec(compile(ast.Module(body=[n for n in mod.body if isinstance(n,ast.FunctionDef) and n.name in ('crash_buffer','crash_details')],type_ignores=[]),'owned-crash-reader','exec'),globals())
out=root/'native-input-results';out.mkdir();report={'scope':'Exact historical563-pinned versus exact pinned current-candidate DEX/JNI, same permissionless launcher/recorded official image translator; initialization only, not old full app/MuMu or physical acceptance','results':[]};proc=None
def save():(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
manifest=json.loads((control/'CONTROL.json').read_text());assert manifest['state']=='EXACT_DEX_JNI_DIAGNOSTIC_NOT_TV_INSTALLER'
try:
 adb('start-server');assert adb('devices').strip()=='List of devices attached'
 with (out/'emulator.log').open('w') as log:proc=sp.Popen([str(sdk/'emulator/emulator'),'-avd',entry['AVD'],'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
 old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240)
 api=env.get('api',30)
 if api==30:report['device']=entry['verify_device'](old,30,reference)
 else:
  assert api in (31,32,35,36) and env['image']==f'system-images;android-{api};google_apis;x86_64'
  props={key:shell('getprop',name) for key,name in {'sdk':'ro.build.version.sdk','boot':'sys.boot_completed','abi':'ro.product.cpu.abi','abis':'ro.product.cpu.abilist','bridge':'ro.dalvik.vm.native.bridge'}.items()}
  props['machine']=shell('uname','-m');assert props['sdk']==str(api) and props['abi']==props['machine']=='x86_64' and props['boot']=='1'
  assert re.fullmatch(r'lib[a-z0-9_]+[.]so',props['bridge']),'OFFICIAL_IMAGE_MISSING_NATIVE_BRIDGE'
  report['device']=props
 report['image']=env;save()
 for item in manifest['apks']:
  assert shell('pm','path',package,check=False).stdout.strip()==''
  apk=control/item['file'];assert hashlib.sha256(apk.read_bytes()).hexdigest()==item['sha256'];row=dict(item,cases=[]);report['results'].append(row);owned=False;save()
  if item['abi'] not in report['device']['abis'].split(','):
   row.update(state='UNSUPPORTED_ABI_BY_THIS_OFFICIAL_IMAGE',cleanup=True);save();continue
  try:
   assert 'Success' in adb('install','-t','--streaming','--no-incremental',apk,timeout=120);owned=True
   path=shell('pm','path',package);assert re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path) and shell('sha256sum',path[8:]).split()[0]==item['sha256']
   assert re.search(r'primaryCpuAbi='+re.escape(item['abi'])+r'\b',shell('dumpsys','package',package))
   case={'state':'STARTED'};row['cases'].append(case);save();before=crash_buffer()
   shell('am','start','-W','-n',package+'/.NativeInputControl','--ez','legacy',str(item['legacy']).lower(),timeout=30)
   allowed={'SEQ_ENTER','SEQ_RETURN','BINDING_RETURN','NATIVE_CALL_RETURN','PASS_INIT_ONLY','BINDING_CLASS_MISSING','BINDING_METHOD_MISSING','JAVA_FAILURE'}
   for _ in range(40):
    raw=shell('run-as',package,'cat','files/phases',check=False).stdout.strip();lines=raw.splitlines()
    if lines and set(lines)<=allowed:case['phases']=lines
    if lines and lines[-1] in ['PASS_INIT_ONLY','BINDING_CLASS_MISSING','BINDING_METHOD_MISSING','JAVA_FAILURE']:break
    time.sleep(.5)
   case['state']='PASS_INIT_ONLY' if case.get('phases')==['SEQ_ENTER','SEQ_RETURN','BINDING_RETURN','NATIVE_CALL_RETURN','PASS_INIT_ONLY'] else 'INCOMPLETE_OR_CRASHED'
   case['process_alive']=shell('pidof',package,check=False).returncode==0
   if case['state']!='PASS_INIT_ONLY':case['diagnostic']=crash_details(before,crash_buffer())
   print('TV598_EXACT_NATIVE_INPUT',item['group'],item['abi'],case,flush=True);save()
  finally:
   if owned:row['cleanup']=adb('uninstall',package,check=False).returncode==0
   save()
 assert len(report['results'])==4 and all(r.get('cleanup') and (len(r['cases'])==1 or r.get('state')=='UNSUPPORTED_ABI_BY_THIS_OFFICIAL_IMAGE') for r in report['results']),'INPUT_COMPARISON_INCOMPLETE'
finally:
 if proc is not None:
  adb('emu','kill',check=False)
  try:proc.wait(timeout=20)
  except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
 adb('kill-server',check=False);save()
