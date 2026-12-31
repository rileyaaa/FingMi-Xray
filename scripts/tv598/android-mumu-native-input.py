#!/usr/bin/env python3
"""Exact old/current ARM control and independent original TV offline draft on official MuMu.
No guest system edits, core substitutions, account or private node. Optional
owned loopback proxy acceptance runs only with an independently self-tested fixture.
"""
from pathlib import Path
import ast,contextlib,hashlib,io,json,os,re,runpy,shlex,subprocess as sp,sys,time
control,pair,reference,out=map(Path,sys.argv[1:]);out.mkdir(exist_ok=False)
adb_path=Path(os.environ['TV598_MUMU_ADB']);serial=os.environ['TV598_MUMU_SERIAL']
assert adb_path.is_file() and re.fullmatch(r'emulator-[0-9]+|127[.]0[.]0[.]1:[0-9]+',serial)
entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')));old=entry['load_reference'](reference)
package='org.fingmi.tv598nativeinputcontrol'
adb_failure={}
def adb(*args,timeout=25,check=True):
 try:p=sp.run([str(adb_path),'-s',serial,*map(str,args)],stdout=sp.PIPE,stderr=sp.STDOUT,encoding='utf-8',errors='replace',timeout=timeout)
 except sp.TimeoutExpired:raise entry['Stop']('MUMU_ADB_TIMEOUT') from None
 if check:
  if p.returncode:
   # All inputs belong to this disposable synthetic run. Never inspect another app.
   adb_failure.clear();adb_failure.update(command=list(map(str,args)),exit=p.returncode,output=p.stdout[:2400])
   raise entry['Stop']('MUMU_ADB_COMMAND_FAILED')
  return p.stdout.strip()
 return p
old['adb']=adb;shell=old['shell']
crash_formatter=runpy.run_path(str(reference/'scripts/xray-android-repro/native-crash-summary.py'))
crash_formatter['classify'].__globals__['PACKAGE']=package
mod=ast.parse(Path(__file__).with_name('android-bridge-control.py').read_text())
exec(compile(ast.Module(body=[n for n in mod.body if isinstance(n,ast.FunctionDef) and n.name in ('crash_buffer','crash_details')],type_ignores=[]),'owned-crash-reader','exec'),globals())
manifest=json.loads((control/'CONTROL.json').read_text());assert manifest['state']=='EXACT_DEX_JNI_DIAGNOSTIC_NOT_TV_INSTALLER'
current=json.loads((pair/'APK_MANIFEST.json').read_text());plan=json.loads((Path(__file__).resolve().parents[2]/'.ac/tv598-native-input-control.json').read_text());assert current['source_commit']==plan['source_commit']
report={'state':'OBSERVATION_IN_PROGRESS','scope':'Official installed MuMu. Exact permissionless old/current original DEX/JNI initialization controls first; unchanged exact current TV offline form journey independently for supported ABIs; diagnostic shell results stay separate. Optional original-TV live proxy journey uses only the self-tested owned loopback node and authored media. No Internet-node/latency/physical Hisense claim; no private nodes.','controls':[],'original_tv':[],'product_source':current['source_commit']}
def save():(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
def label(error):return str(error) if re.fullmatch(r'[A-Z0-9_]{1,120}',str(error)) else type(error).__name__
def confirm_installed(pkg,apk,sha,abi):
 path=shell('pm','path',pkg)
 assert re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path),'INSTALLED_APK_PATH'
 assert shell('sha256sum',path[8:]).split()[0]==sha,'INSTALLED_APK_BYTES'
 assert re.search(r'primaryCpuAbi='+re.escape(abi)+r'\b',shell('dumpsys','package',pkg)),'INSTALLED_ABI'
report['device']={name:shell('getprop',name) for name in ['sys.boot_completed','ro.build.version.sdk','ro.build.fingerprint','ro.product.cpu.abi','ro.product.cpu.abilist','ro.dalvik.vm.native.bridge']}
report['device']['machine']=shell('uname','-m');save()
# Hash only official installed translator files for provenance; never copy them.
report['translator_file_digests']=[]
for known in('/system/lib64/libnb.so','/system/lib/libnb.so','/system/lib64/libhoudini.so','/system/lib/libhoudini.so'):
 result=shell('sha256sum',known,check=False);match=re.fullmatch(r'([a-f0-9]{64})\s+'+re.escape(known),result.stdout.strip())
 report['translator_file_digests'].append({'path':known,'sha256':match[1]if result.returncode==0 and match else None,'state':'HASHED_INSTALLED_ONLY'if result.returncode==0 and match else'NOT_READABLE_OR_NOT_PRESENT'})
save()
assert report['device']['sys.boot_completed']=='1','GUEST_NOT_BOOTED'
# Official MuMu reports x86_64 primary ABI but uname aarch64. Preserve both;
# do not mislabel its synthetic uname value as actual ARM hardware evidence.
assert report['device']['ro.product.cpu.abi']=='x86_64','PRIMARY_ABI_CHANGED'
requested=os.environ.get('TV598_MUMU_TARGET_ANDROID','15')
assert report['device']['ro.build.version.sdk'] in (['31','32'] if requested=='12' else ['35']),'REQUESTED_ANDROID_ENGINE_MISMATCH'
assert re.fullmatch(r'lib[A-Za-z0-9_.-]+[.]so',report['device']['ro.dalvik.vm.native.bridge']),'OFFICIAL_MUMU_NATIVE_BRIDGE_MISSING'
report['architecture_note']='Observed primary ABI x86_64 and the recorded official MuMu native bridge; uname may report aarch64. This is not physical ARM evidence.'
abis=report['device']['ro.product.cpu.abilist'].split(',')
for item in manifest['apks']:
 row=dict(item,state='STARTED');report['controls'].append(row);save();owned=False
 try:
  if item['abi'] not in abis:row['state']='UNSUPPORTED_ABI';continue
  apk=control/item['file'];assert hashlib.file_digest(apk.open('rb'),'sha256').hexdigest()==item['sha256']
  assert shell('pm','path',package,check=False).stdout.strip()=='','EXISTING_CONTROL_INSTALL'
  installed=adb('install','-t','--streaming','--no-incremental',apk,check=False,timeout=150)
  row['install_exit']=installed.returncode;row['install_labels']=re.findall(r'INSTALL_[A-Z0-9_]+',installed.stdout);save()
  assert installed.returncode==0 and 'Success' in installed.stdout.splitlines(),'CONTROL_INSTALL_FAILED'
  owned=True;confirm_installed(package,apk,item['sha256'],item['abi']);before=crash_buffer()
  shell('am','start','-W','-n',package+'/.NativeInputControl','--ez','legacy',str(item['legacy']).lower(),timeout=40)
  allowed={'SEQ_ENTER','SEQ_RETURN','BINDING_RETURN','NATIVE_CALL_RETURN','PASS_INIT_ONLY','BINDING_CLASS_MISSING','BINDING_METHOD_MISSING','JAVA_FAILURE'}
  for _ in range(120):
   lines=shell('run-as',package,'cat','files/phases',check=False).stdout.strip().splitlines()
   if lines and set(lines)<=allowed:row['phases']=lines
   if lines and lines[-1] in ['PASS_INIT_ONLY','BINDING_CLASS_MISSING','BINDING_METHOD_MISSING','JAVA_FAILURE']:break
   time.sleep(.5)
  row['state']='PASS_INIT_ONLY' if row.get('phases')==['SEQ_ENTER','SEQ_RETURN','BINDING_RETURN','NATIVE_CALL_RETURN','PASS_INIT_ONLY'] else 'INCOMPLETE_OR_CRASHED'
  if row['state']!='PASS_INIT_ONLY':
   row['diagnostic']=crash_details(before,crash_buffer())
   pid=shell('pidof',package,check=False).stdout.strip();row['process_alive_after_wait']=pid.isdecimal()
   if pid.isdecimal():
    prefix=item['group']+'-'+item['abi']
    # Only this permissionless, synthetic diagnostic process, no other app logs.
    log=shell('logcat','-d','--pid='+pid,'-t','1200',check=False).stdout
    (out/(prefix+'-own-logcat.txt')).write_text(log[:500000])
    status=shell('run-as',package,'cat','/proc/'+pid+'/status',check=False).stdout
    (out/(prefix+'-own-status.txt')).write_text(status[:50000])
    threads=shell('ps','-T','-p',pid,'-o','PID,TID,STAT,NAME',check=False).stdout
    (out/(prefix+'-own-threads.txt')).write_text(threads[:50000])
    main_wait=shell('run-as',package,'cat','/proc/'+pid+'/task/'+pid+'/wchan',check=False).stdout.strip()
    row['diagnostic']['own_main_wait']=main_wait if re.fullmatch('[a-zA-Z0-9_]{1,96}',main_wait) else 'UNAVAILABLE'
    row['diagnostic']['own_logcat_file']=prefix+'-own-logcat.txt'
    row['diagnostic']['observation']='Initialization did not return within60seconds; process still alive. No claim of native crash without tombstone.'
   else:row['diagnostic']['observation']='Initialization did not return and process no longer present; owned crash buffer retained if available.'
 except Exception as error:row.update(state='FAIL',failure=label(error))
 finally:
  row['cleanup']=adb('uninstall',package,check=False).returncode==0 if owned else 'NOT_INSTALLED'
  save();print('MUMU_NATIVE_CONTROL',item['group'],item['abi'],row['state'],row.get('phases',[]),flush=True)
# No arbitrary current TV code or native library is patched for the next stage.
package=entry['PACKAGE'];crash_formatter['classify'].__globals__['PACKAGE']=package
proxy_only=os.environ.get('TV598_MUMU_PROXY_ONLY')=='true'
prior=None
if proxy_only:
 prior_path=Path(__file__).resolve().parents[2]/'tv/history/mumu-android12-native-eighth.json'
 prior=json.loads(prior_path.read_text(encoding='utf-8'));assert prior['apk_manifest']==current and prior['receipt']['product_source']==current['source_commit'],'PRIOR_OFFLINE_EXACT_PAIR_IDENTITY'
 for previous in prior['receipt']['original_tv']:
  assert previous['offline_draft']=='PASS_B02_TO_B08'and previous['client_share_formats']['state']=='PASS'and previous['cleanup'],'PRIOR_OFFLINE_NOT_PASS'
 report['prior_offline_and_client_formats']={'evidence':'tv/history/mumu-android12-native-eighth.json','run':prior['run'],'state':'VERIFIED_SAME_PAIR_NOT_REPEATED_THIS_RUN'};save()
ui_root=Path(os.environ['TV598_MUMU_UI_DRIVER']);ui_meta=json.loads((ui_root/'INPUT.json').read_text(encoding='utf-8'))
assert ui_meta['package']=='org.fingmi.tv598mumulivecontrols'and hashlib.file_digest((ui_root/'automation.apk').open('rb'),'sha256').hexdigest()==ui_meta['sha256'],'UI_DRIVER_IDENTITY'
assert not shell('pm','path',ui_meta['package'],check=False).stdout.strip(),'UI_DRIVER_ALREADY_PRESENT'
installed=adb('install','-t','--streaming','--no-incremental',ui_root/'automation.apk',check=False,timeout=120)
assert installed.returncode==0 and 'Success'in installed.stdout.splitlines(),'UI_DRIVER_INSTALL'
report['ui_driver']=ui_meta;report['ui_driver_cleanup']=False;save()
for item in current['apks']:
 row=dict(item,state='NOT_RUN');report['original_tv'].append(row);save();owned=False;output=io.StringIO();original_crash_before=None
 try:
  matching=[r for r in report['controls'] if r['group']=='current-'+current['source_commit'][:7] and r['abi']==item['abi']]
  assert len(matching)==1,'MISSING_SAME_ABI_CONTROL'
  row['diagnostic_control_state']=matching[0]['state']
  if item['abi'] not in abis:row['state']='UNSUPPORTED_ABI';continue
  # A permissionless shell can behave differently from the full manifest. Keep
  # its failure, but independently exercise the original user's offline entry.
  # Proxy still requires the original offline draft suite to actually pass.
  apk=pair/item['file'];assert hashlib.file_digest(apk.open('rb'),'sha256').hexdigest()==item['sha256']
  assert shell('pm','path',package,check=False).stdout.strip()=='','EXISTING_TV_INSTALL'
  installed=adb('install','-g','--streaming','--no-incremental',apk,check=False,timeout=180)
  row['install_exit']=installed.returncode;row['install_labels']=re.findall(r'INSTALL_[A-Z0-9_]+',installed.stdout);save()
  assert installed.returncode==0 and 'Success' in installed.stdout.splitlines(),'ORIGINAL_TV_INSTALL_FAILED'
  owned=True;row['stage']='VERIFY_INSTALLED_IDENTITY';save();confirm_installed(package,apk,item['sha256'],item['abi'])
  row['stage']='DISPLAY_AND_TEST_INPUT_SETUP';save()
  shell('wm','size','1280x720');shell('wm','density','213');shell('settings','put','secure','show_ime_with_hard_keyboard','0')
  for name in ('window_animation_scale','transition_animation_scale','animator_duration_scale'):shell('settings','put','global',name,'0')
  row['stage']='TEST_STORAGE_PERMISSION';save()
  shell('cmd','appops','set',package,'MANAGE_EXTERNAL_STORAGE','allow')
  permission=shell('cmd','appops','get',package,'MANAGE_EXTERNAL_STORAGE')
  assert re.search(r'MANAGE_EXTERNAL_STORAGE: allow\b',permission),'ORIGINAL_STORAGE_PERMISSION_NOT_CONFIRMED'
  original_crash_before=crash_buffer()
  row['stage']='ORIGINAL_HOME_START';save()
  pid=old['start']();time.sleep(8);old['require'](shell('pidof',package)==pid and old['focus']('HomeActivity'),'ORIGINAL_COLD_HOME_STABLE');old['services']()
  row['stage']='ORIGINAL_SETTINGS';save()
  old['settings']();old['require'](old['ident']('versionText',3).get('text')=='5.9.8-tv-test','ORIGINAL_SETTINGS_VERSION');old['key']('BACK')
  old['wait'](lambda:old['focus']('HomeActivity'),'ORIGINAL_SETTINGS_BACK');row['entry']='PASS_NORMAL_HOME_SETTINGS';save()
  if not proxy_only:
   row['stage']='ORIGINAL_OFFLINE_DRAFT';save()
   with contextlib.redirect_stdout(output):old['draft_suite'](item['abi'])
   row['offline_draft']='PASS_B02_TO_B08';row['state']='PASS_ORIGINAL_OFFLINE_DRAFT_ONLY';save()
   row['stage']='ORIGINAL_CLIENT_SHARE_FORMATS';save()
   formats=runpy.run_path(str(Path(__file__).with_name('mumu-client-share-journey.py')))
   formats['run'](old,package,row,save)
  else:
   row['offline_draft']='NOT_REPEATED_VERIFIED_EXACT_PRIOR_RECEIPT'
   row['client_share_formats']={'state':'NOT_REPEATED_VERIFIED_EXACT_PRIOR_RECEIPT'};save()
  if os.environ.get('TV598_MUMU_PROXY_JOURNEY')=='true':
   row['stage']='ORIGINAL_OWNED_PROXY';save()
   fixture=Path(os.environ['TV598_MUMU_FIXTURE']);selftest=json.loads(fixture.with_name('SELFTEST.json').read_text())
   assert selftest['state']=='PASS_FIXTURE_ONLY_NOT_ANDROID' and selftest['owned_processes_stopped'],'OWNED_FIXTURE_NOT_SELFTESTED'
   journey=runpy.run_path(str(Path(__file__).with_name('mumu-proxy-journey.py')))
   journey['run'](old,reference,out/('proxy-'+item['abi']),item['abi'],row,save)
   # Independently compare fresh direct-only playback, without any saved Xray
   # node/rules. Generic system-key failure is not automatically blamed on Xray.
   journey['run'](old,reference,out/('direct-control-'+item['abi']),item['abi'],row,save,direct_control=True)
   assert row['live_proxy']['state']=='PASS','ORIGINAL_LIVE_PROXY_INCOMPLETE'
   assert row['direct_key_control']['state']=='PASS','ORIGINAL_DIRECT_CONTROL_INCOMPLETE'
   assert proxy_only or row['client_share_formats']['state']=='PASS','ORIGINAL_CLIENT_FORMATS_INCOMPLETE'
   row['state']='PASS_ORIGINAL_OWNED_PROXY_ONLY'if proxy_only else'PASS_ORIGINAL_OFFLINE_CLIENT_FORMATS_AND_OWNED_PROXY_ONLY'
 except Exception as error:
  row.update(state='FAIL_ORIGINAL_TV_JOURNEY',failure=label(error))
  if str(error)=='MUMU_ADB_COMMAND_FAILED':row['adb_failure']=dict(adb_failure)
  if owned:
   if original_crash_before is not None:row['owned_crash']=crash_details(original_crash_before,crash_buffer())
   pid=shell('pidof',package,check=False).stdout.strip()
   if pid.isdecimal():
    log=shell('logcat','-d','--pid='+pid,'-t','1600',check=False).stdout
    (out/('original-'+item['abi']+'-own-logcat.txt')).write_text(log[:750000])
 finally:
  row['passed_cases']=re.findall(r'\b(B0[2-8]) PASS\b',output.getvalue())
  row['cleanup']=adb('uninstall',package,check=False).returncode==0 if owned else 'NOT_INSTALLED'
  save();print('MUMU_ORIGINAL_TV',item['abi'],row['state'],row.get('failure',''),row['passed_cases'],flush=True)
report['ui_driver_cleanup']=adb('uninstall',ui_meta['package'],check=False).returncode==0
report['state']='OBSERVATION_COMPLETE_NOT_FULL_FEATURE_OR_HISENSE_ACCEPTANCE';save()
assert len(report['controls'])==4 and len(report['original_tv'])==2,'OBSERVATION_INCOMPLETE'
