#!/usr/bin/env python3
"""Isolated API30 translated TV entry/JNI checks, reusing pinned 593 UI journeys."""
import argparse,ast,hashlib,json,os,re,runpy,shlex,shutil,socket,subprocess as sp,time,unicodedata,urllib.request
from pathlib import Path
import xml.etree.ElementTree as ET

PRODUCTION_SMOKE=os.environ.get('TV598_RELEASE_SMOKE')=='1'
PACKAGE="com.fongmi.android.tv" if PRODUCTION_SMOKE else "com.fongmi.android.tv.tv598test"
VERSION_NAME="v5.9.8-xray.1" if PRODUCTION_SMOKE else "5.9.8-tv-test"
VERSION_CODE=598001 if PRODUCTION_SMOKE else 598
REFERENCE="8d50133253ad856672bff0b656a3a4b7ffdea421"
DRIVER_SHA="1fe214993350eb34200d70ab5f85f9e9fc91f4055f248b62840a1accd98e2214"
IMAGE="system-images;android-30;google_apis;x86_64"
AVD="tv598"
HELPERS=set('require call sdk_tools adb shell wait booted key focus start bounds ui locate panel find tap text ident field playlist_entry home_item open_option settings editor fill_draft saved_fields verify_same_process draft_crash_buffer draft_result review_synthetic_pin draft_suite owned_workers core_state core_stopped services'.split())

class Stop(Exception):pass

def load_reference(reference):
    runpy.run_path(str(Path(__file__).with_name('verify-reference.py')))['verify'](reference)
    p=reference/'scripts/media-source/tv-emulator-test.py';raw=p.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==DRIVER_SHA
    module=ast.parse(raw);selected=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in HELPERS]
    assert {n.name for n in selected}==HELPERS
    # Only the inspected helper definitions execute. Historical CI launch/build actions do not.
    scope=dict(globals(),PKG=PACKAGE,HOME=PACKAGE+'/com.fongmi.android.tv.ui.activity.HomeActivity',SERIAL='emulator-5554',XRAY_TEST=reference/'scripts/xray-android-repro',OPTIONS=(("BUILTIN","使用內建清單"),("UDP","支援 UDP"),("FRAGMENT","TLS 分段")))
    exec(compile(ast.Module(body=selected,type_ignores=[]),str(p),'exec'),scope)
    # The old crash formatter scoped records to the original package. Adapt
    # only its package identity to this independently installed test product.
    scope['draft_result']=lambda *args:draft_result(scope,*args)
    return scope

def draft_result(old,before,stage,action,label,expected_status,scroll):
    prior=old['draft_crash_buffer']();old['tap'](action);time.sleep(3)
    try:
        old['verify_same_process'](before,stage)
        def expected(node):
            value=node.get('text','')
            if value=='原生驗證服務未回應或已中斷；未儲存，請保留草稿。':
                raise Stop(stage+'_VERIFIER_UNAVAILABLE')
            return value==expected_status
        old['find'](label,expected,scroll)
        old['verify_same_process'](before,stage)
    except Stop:
        formatter=runpy.run_path(str(old['XRAY_TEST']/'native-crash-summary.py'))
        formatter['classify'].__globals__['PACKAGE']=PACKAGE
        labels=formatter['new_draft_crash'](prior,old['draft_crash_buffer']())
        for line in labels or ('NO_MATCHING_NEW_DRAFT_TOMBSTONE',):print(stage,'DRAFT_WORKER',line,flush=True)
        raise

def prepare_android9(a):
    # New project-specific authorization, not the reference's old one-off marker.
    plan=json.loads((Path(__file__).resolve().parents[2]/'.ac/tv598-android9.json').read_text())
    assert plan.get('accept_new_terms') is True and plan.get('authorization_scope')=='THIS_PROJECT_GITHUB_ACTIONS_TEMPORARY_ANDROID9_COMPARISON_ONLY'
    assert plan.get('redistribute_image') is False
    assert os.environ.get('GITHUB_REPOSITORY')=='rileyaaa/FingMi-Xray' and os.environ.get('GITHUB_REF') in ('refs/heads/tv-598-clean','refs/heads/release')
    script=a.reference/'scripts/media-source/android9-env/a9_environment.py'
    assert hashlib.sha256(script.read_bytes()).hexdigest()=='998a3ced4b3825be5224f1f70d49c02b865aec6724c156ad67078ed2456b5088'
    old=runpy.run_path(str(script));before=old['license_state'](a.sdk)
    # The reference's intentionally minimal environment omitted a locale.
    # SDK Java then printed curly quotes as '?' on the hosted runner, losing
    # agreement text. Preserve UTF-8 at the source; never accept lossy text.
    make_env=old['make_env']
    old['prepare'].__globals__['make_env']=lambda root,sdk:sdk_utf8_env(make_env(root,sdk))
    # sdkmanager may rewrap the printed agreement. Verify the full published
    # byte digest first; a fallback permits whitespace formatting ONLY, with
    # every word, punctuation and clause unchanged. New terms still fail.
    with urllib.request.urlopen(old['SDK_XML'],timeout=30) as response:metadata=response.read(4*1024*1024+1)
    old['remote_metadata_gate'](metadata)
    published=next(n.text for n in ET.fromstring(metadata).iter() if n.tag.rsplit('}',1)[-1]=='license' and n.attrib.get('id')==old['DBT_ID'])
    assert hashlib.sha256(published.encode()).hexdigest()==old['DBT_PIN']
    # SDK JAXB may store the same agreement with different whitespace. Derive
    # its receipt only from the installed, structurally checked package XML,
    # after comparing every non-whitespace character to the pinned agreement.
    # We never write a license file or synthesize an acceptance receipt.
    def installed_terms(path):
        assert path.is_file() and not path.is_symlink() and path.stat().st_size<=65536
        return installed_dbt_hash(path.read_bytes(),published,old['IMAGE'],old['DBT_ID'])
    delta=old['license_delta']
    def checked_delta(*args):
        token=installed_terms(a.sdk/'system-images/android-28/google_apis/x86/package.xml')
        delta.__globals__['DBT_HASHES']=frozenset((*old['DBT_HASHES'],token))
        return delta(*args)
    old['prepare'].__globals__['license_delta']=checked_delta
    old['prepare'].__globals__['package_xml_gate']=installed_terms
    original=old['verified_dbt_prompt']
    def verify(text):
        try:return original(text)
        except old['Refused'] as error:
            if str(error)!='DBT_TERMS_CHANGED':raise
            if not formatted_dbt_prompt(text,published):
                clean=text.replace('\r\n','\n').replace('\r','\n')
                separators=list(re.finditer(r'(?m)^-{10,}[ \t]*$',clean))
                actual=clean[separators[-2].end():separators[-1].start()].strip() if len(separators)>=2 else ''
                canonical=lambda value:re.sub(r'[ \t\r\n\f\v]+',' ',value).strip(' ')
                left,right=canonical(actual),canonical(published)
                first=next((i for i,(x,y) in enumerate(zip(left,right)) if x!=y),min(len(left),len(right)))
                evidence={'state':'DBT_PROMPT_DIFFERENCE_NOT_ACCEPTED','terms_accepted':False,
                    'actual_length':len(left),'published_length':len(right),
                    'actual_sha256':hashlib.sha256(left.encode()).hexdigest(),
                    'published_sha256':hashlib.sha256(right.encode()).hexdigest(),'first_difference':first,
                    'actual_codepoints':list(map(ord,left[first:first+12])),
                    'published_codepoints':list(map(ord,right[first:first+12]))}
                (a.root/'environment.json').write_text(json.dumps(evidence,indent=2)+'\n')
                print('DBT_MISMATCH_DIAGNOSTIC',json.dumps(evidence,sort_keys=True),flush=True)
                raise
            print('DBT_FORMAT_ONLY_EXACT_PUBLISHED_WORDS_MATCH',flush=True)
            return True
    old['install_dbt_image'].__globals__['verified_dbt_prompt']=verify
    old['prepare'](a.root,a.sdk,approved_dbt=True)
    installed_terms(a.sdk/'system-images/android-28/google_apis/x86/package.xml')
    name=old['AVD'];config=a.root/'avd'/(name+'.avd')/'config.ini';body=config.read_text()
    for key,value in {'hw.keyboard':'yes','hw.lcd.width':'1280','hw.lcd.height':'720','hw.lcd.density':'213','showDeviceFrame':'no'}.items():
        body=re.sub(r'(?m)^'+re.escape(key)+r'\s*=.*\n?','',body);body+=f'\n{key}={value}\n'
    config.write_text(body)
    (a.root/'environment.json').write_text(json.dumps({'api':28,'image':old['IMAGE'],'revision':12,'avd':name,
        'reference':REFERENCE,'host_netns':os.readlink('/proc/self/ns/net'),
        'sdk_license':'User authorized this project temporary CI use only; exact 2019-01-16 terms verified; image not redistributed',
        'terms_accepted_this_run':old['license_state'](a.sdk)!=before,'arm64':'NOT_SUPPORTED_BY_THIS_IMAGE'},indent=2)+'\n')
    print('TV598_API28_PREPARED_OFFICIAL_ARMV7_ONLY',flush=True)

def sdk_utf8_env(env):
    return dict(env,LANG='C.UTF-8',LC_ALL='C.UTF-8')

def installed_dbt_hash(raw,published,image,license_id):
    doc=ET.fromstring(raw)
    nodes=lambda tag:[n for n in doc.iter() if n.tag.rsplit('}',1)[-1]==tag]
    packages=nodes('localPackage');licenses=nodes('license');uses=nodes('uses-license')
    assert len(packages)==len(licenses)==len(uses)==1
    assert packages[0].get('path')==image and licenses[0].get('id')==uses[0].get('ref')==license_id
    assert uses[0] in list(packages[0].iter())
    actual=licenses[0].text or ''
    canonical=lambda value:re.sub(r'[ \t\r\n\f\v]+',' ',value).strip(' ')
    assert canonical(actual)==canonical(published),'INSTALLED_DBT_TERMS_CHANGED'
    # Android SDK License.getLicenseHash: SHA-1 of UTF-8 getValue().
    return hashlib.sha1(actual.encode('utf-8')).hexdigest()

def formatted_dbt_prompt(text,published):
    clean=text.replace('\r\n','\n').replace('\r','\n')
    heads=list(re.finditer(r'(?m)^License ([a-zA-Z0-9_.-]+):[ \t]*$',clean))
    prompts=list(re.finditer(r'(?m)^Accept\? \(y/N\):[ \t]*$',clean))
    if len(heads)!=1 or len(prompts)!=1 or heads[0][1]!='android-sdk-arm-dbt-license':return False
    if heads[0].end()>=prompts[0].start() or clean[prompts[0].end():].strip():return False
    if re.search(r'(?im)Accept\?|\[y/N\]|Review licenses that have not been accepted|\(y/N\):',clean[:heads[0].start()]):return False
    body=clean[heads[0].end():prompts[0].start()].strip('\n')
    sep=list(re.finditer(r'(?m)^-{10,}[ \t]*$',body))
    if len(sep)!=2 or body[:sep[0].start()].strip() or body[sep[-1].end():].strip():return False
    actual=body[sep[0].end():sep[1].start()].strip()
    # ASCII whitespace only. Do not normalize Unicode, case, punctuation or numbers.
    canonical=lambda value:re.sub(r'[ \t\r\n\f\v]+',' ',value).strip(' ')
    return canonical(actual)==canonical(published)

def prepare(a):
    assert not a.root.exists();a.root.mkdir(mode=0o700)
    if a.api==28:
        prepare_android9(a);return
    old=load_reference(a.reference);old['sdk_tools'](a.root,a.sdk)
    sdkman=a.sdk/'cmdline-tools/latest/bin/sdkmanager'
    licenses=a.sdk/'licenses/android-sdk-license'
    assert licenses.is_file() and licenses.stat().st_size>0,'SDK license unavailable'
    original=licenses.read_bytes()
    for name,path in [('emulator',a.sdk/'emulator/emulator'),(IMAGE,a.sdk/'system-images/android-30/google_apis/x86_64/system.img')]:
        if not path.is_file():
            result=sp.run([str(sdkman),'--sdk_root='+str(a.sdk),'--install',name],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=600)
            assert licenses.read_bytes()==original,'SDK license unexpectedly changed'
            assert result.returncode==0 and not re.search(r'accept\?|\[y/N\]|license.*not accepted',result.stdout,re.I),'SDK installation needs attention'
    props=(a.sdk/'system-images/android-30/google_apis/x86_64/source.properties').read_text()
    revision=re.search(r'(?m)^Pkg\.Revision\s*=\s*(\d+)',props)
    assert revision and int(revision[1])>=16
    sp.run([str(a.sdk/'cmdline-tools/latest/bin/avdmanager'),'create','avd','--name',AVD,'--package',IMAGE,'--path',str(a.root/'avd'/f'{AVD}.avd')],input='no\n',text=True,check=True,timeout=90)
    config=a.root/'avd'/f'{AVD}.avd'/'config.ini'
    body=config.read_text()
    keys={'hw.keyboard':'yes','hw.lcd.width':'1280','hw.lcd.height':'720','hw.lcd.density':'213','showDeviceFrame':'no'}
    for key,value in keys.items():
        body=re.sub(r'(?m)^'+re.escape(key)+r'\s*=.*\n?','',body);body+=f'\n{key}={value}\n'
    config.write_text(body)
    (a.root/'environment.json').write_text(json.dumps({'image':IMAGE,'revision':int(revision[1]),'reference':REFERENCE,'driver_sha256':DRIVER_SHA,'host_netns':os.readlink('/proc/self/ns/net'),'sdk_license':'preexisting, not accepted or changed by this task'},indent=2)+'\n')
    print('TV598_API30_PREPARED',revision[1],flush=True)

def installed(old,apk,record,grant_storage=True):
    assert type(grant_storage) is bool
    shell,adb,require=old['shell'],old['adb'],old['require']
    require('package:'+PACKAGE not in shell('pm','list','packages',PACKAGE).splitlines(),'TEST_APP_ALREADY_INSTALLED')
    require(hashlib.file_digest(apk.open('rb'),'sha256').hexdigest()==record['sha256'],'APK_DIGEST')
    result=adb('install','-g','--streaming','--no-incremental',apk,timeout=240,check=False)
    require(result.returncode==0 and 'Success' in result.stdout.splitlines(),'TEST_APK_INSTALL')
    path=shell('pm','path',PACKAGE)
    require(re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path) is not None,'INSTALLED_BASE_PATH')
    require(shell('sha256sum',path[8:]).split()[0]==record['sha256'],'INSTALLED_DIGEST')
    info=shell('dumpsys','package',PACKAGE)
    require(re.search(r'\bprimaryCpuAbi='+re.escape(record['abi'])+r'\b',info) is not None,'INSTALLED_ABI')
    require('versionName='+VERSION_NAME in info and re.search(r'\bversionCode='+str(VERSION_CODE)+r'\b',info) is not None,'INSTALLED_VERSION')
    require('android.permission.RECEIVE_BOOT_COMPLETED' not in info,'UNEXPECTED_BOOT_PERMISSION')
    # Explicit test setup only. First-install permission UX is not claimed by this baseline suite.
    if grant_storage and int(shell('getprop','ro.build.version.sdk'))>=30:
        shell('appops','set',PACKAGE,'MANAGE_EXTERNAL_STORAGE','allow')

def baseline(old,abi):
    start,key,focus,wait=map(old.get,['start','key','focus','wait'])
    shell,require=old['shell'],old['require']
    pid=start();time.sleep(8)
    require(shell('pidof',PACKAGE)==pid and focus('HomeActivity'),'COLD_HOME_STABLE')
    old['services']()
    key('DPAD_RIGHT','DPAD_LEFT')
    for _ in range(2):
        key('BACK')
        if focus('HomeActivity'):key('BACK')
        wait(lambda:not focus('HomeActivity'),'BACK_EXIT',8)
        require(start()==pid,'RETURN_PROCESS')
    key('HOME');require(not focus('HomeActivity'),'BACKGROUND_OBSERVED');time.sleep(5)
    require(start()==pid,'BACKGROUND_RETURN_PROCESS')
    key('SLEEP')
    try:
        wait(lambda:re.search(r'mWakefulness=(Asleep|Dozing)',shell('dumpsys','power')),'SCREEN_SLEEP',8);time.sleep(2)
    finally:
        key('WAKEUP');shell('wm','dismiss-keyguard')
    wait(lambda:focus('HomeActivity'),'SCREEN_WAKE_HOME',15)
    require(shell('pidof',PACKAGE)==pid,'SCREEN_WAKE_PROCESS')
    old['settings']();version=old['ident']('versionText',3).get('text','')
    require(version==VERSION_NAME,'SETTINGS_VERSION')
    old['ident']('fingmiXray',4)
    key('BACK');wait(lambda:focus('HomeActivity'),'SETTINGS_BACK')
    print('TV598_TRANSLATED_ENTRY_PASS',abi,'launcher focus, return, background, wake, settings',flush=True)

def verify_device(old,api,reference):
    shell=old['shell'];require=old['require']
    props={key:shell('getprop',name) for key,name in {
        'sdk':'ro.build.version.sdk','boot':'sys.boot_completed','abi':'ro.product.cpu.abi',
        'abis':'ro.product.cpu.abilist','bridge':'ro.dalvik.vm.native.bridge'}.items()}
    props['machine']=shell('uname','-m')
    require(props['sdk']==str(api),'ANDROID_VERSION')
    if api==28:
        # The exact official r12 package is already pinned. Do not guess
        # Intel's bridge name for Google's image; use the reference's
        # actual SDK/primary-ABI/ARM-advertisement and bridge-name gate.
        script=reference/'scripts/media-source/android9-env/a9_environment.py'
        assert hashlib.sha256(script.read_bytes()).hexdigest()=='998a3ced4b3825be5224f1f70d49c02b865aec6724c156ad67078ed2456b5088'
        runpy.run_path(str(script))['device_gate'](props)
    else:
        require(props['bridge']=='libndk_translation.so','OFFICIAL_TRANSLATOR')
        require('x86_64' in props['abis'].split(',') and 'armeabi-v7a' in props['abis'].split(','),'HOST_ABI')
    return props

def isolated(a):
    assert os.getuid()!=0 and Path('/dev/kvm').is_char_device()
    # Capture the ordinary job namespace before launching the private unit.
    # Reading PID1's namespace is correctly forbidden to this unprivileged user.
    prepared=json.loads((a.root/'environment.json').read_text())
    assert re.fullmatch(r'net:\[\d+\]',prepared['host_netns'])
    assert os.readlink('/proc/self/ns/net')!=prepared['host_netns'],'Private network namespace required'
    assert {name for _,name in socket.if_nameindex()}=={'lo'},'Only isolated loopback is permitted'
    old=load_reference(a.reference);old['sdk_tools'](a.root,a.sdk)
    receipt=json.loads((a.pair/'APK_MANIFEST.json').read_text())
    assert receipt['package']==PACKAGE and receipt['source_commit']==a.source
    assert {r['abi'] for r in receipt['apks']}=={'arm64-v8a','armeabi-v7a'}
    journey_key={'draft':'offline_draft_journey','settings-ui':'settings_ui','catalog':'catalog_ui','storage':'storage_ui','search-retry':'search_retry_ui','home-recovery':'home_recovery_ui','wallpaper':'wallpaper_ui','keyboard':'keyboard_ui','folder':'folder_ui'}[a.journey]
    assert a.journey not in ('catalog','storage','search-retry','home-recovery','wallpaper') or a.api==30,'ORDINARY_UI_API_SCOPE'
    output=a.root/'results';output.mkdir(exist_ok=False)
    environment='API30 x86_64 official libndk_translation' if a.api==30 else 'API28 x86 official ARMv7 translation only'
    report={'source_commit':a.source,'package':PACKAGE,'environment':environment+', not physical TV','journey':a.journey,'permissions':('runtime permissions pregranted; manage-files permission is granted and revoked by ordinary system UI' if a.journey=='storage' else 'runtime/storage pregranted by ADB; first-install permission UX not covered'),'reference_helpers':{'commit':REFERENCE,'sha256':DRIVER_SHA},'results':[]}
    def save(): (output/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    save();proc=None
    try:
        adb=old['adb'];shell=old['shell'];require=old['require']
        adb('start-server')
        require(adb('devices').strip()=='List of devices attached','ADB_NAMESPACE_NOT_EMPTY')
        log=(output/'emulator.log').open('w')
        proc=sp.Popen([str(a.sdk/'emulator/emulator'),'-avd',prepared.get('avd',AVD),'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
        old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240)
        report['observed_device']=verify_device(old,a.api,a.reference);save()
        shell('settings','put','secure','show_ime_with_hard_keyboard','0')
        require(shell('settings','get','secure','show_ime_with_hard_keyboard')=='0','HARDWARE_KEYBOARD_SETUP')
        shell('settings','put','global','window_animation_scale','0')
        shell('settings','put','global','transition_animation_scale','0')
        shell('settings','put','global','animator_duration_scale','0')
        for record in receipt['apks']:
            if a.api==28 and record['abi']!='armeabi-v7a':continue
            if a.journey in ('catalog','storage','search-retry','home-recovery','wallpaper') and record['abi']!='arm64-v8a':continue
            result={'abi':record['abi'],'sha256':record['sha256'],'installation':'NOT_RUN','entry':'NOT_RUN',journey_key:'NOT_RUN'}
            report['results'].append(result);save();owned=False
            try:
                installed(old,a.pair/record['file'],record,grant_storage=a.journey!='storage');owned=True;result['installation']='PASS';save()
                baseline(old,record['abi']);result['entry']='PASS';save()
                if a.journey=='draft':
                    # Exact existing synthetic settings/JNI journey. Never presses network-test.
                    old['draft_suite'](record['abi']);result['offline_draft_journey']='PASS'
                elif a.journey=='storage':
                    runpy.run_path(str(Path(__file__).with_name('android-storage-ui.py')))['run'](old,a.reference,PACKAGE,result,save)
                    result['storage_ui']='PASS'
                elif a.journey=='wallpaper':
                    runpy.run_path(str(Path(__file__).with_name('android-wallpaper-ui.py')))['run'](old,a.reference,PACKAGE,result,save,output)
                    result['wallpaper_ui']='PASS'
                elif a.journey=='home-recovery':
                    runpy.run_path(str(Path(__file__).with_name('android-home-recovery.py')))['run'](old,a.reference,PACKAGE,result,save)
                    result['home_recovery_ui']='PASS'
                elif a.journey=='folder':
                    runpy.run_path(str(Path(__file__).with_name('android-folder-ui.py')))['run'](old,a.reference,PACKAGE,result,save)
                    result['folder_ui']='PASS'
                elif a.journey=='search-retry':
                    runpy.run_path(str(Path(__file__).with_name('android-search-retry.py')))['run'](old,a.reference,PACKAGE,result,save)
                    result['search_retry_ui']='PASS'
                elif a.journey=='keyboard':
                    runpy.run_path(str(Path(__file__).with_name('android-keyboard-ui.py')))['run'](old,PACKAGE,result,save)
                    result['keyboard_ui']='PASS'
                elif a.journey=='catalog':
                    runpy.run_path(str(Path(__file__).with_name('android-catalog-ui.py')))['run'](old,a.reference,PACKAGE,result,save)
                    result['catalog_ui']='PASS'
                else:
                    runpy.run_path(str(Path(__file__).with_name('android-settings-ui.py')))['run'](old,PACKAGE,result,save)
                    result['settings_ui']='PASS'
                save()
            except Exception as error:
                result['failure']=str(error) if re.fullmatch(r'[A-Z0-9_]{1,100}',str(error)) else type(error).__name__
                print('TV598_ANDROID_FAILURE',record['abi'],result['failure'],flush=True);save()
            finally:
                if not owned:
                    # An install can succeed before its later metadata check fails.
                    # Cleanup is still limited to the exact artifact bytes we installed.
                    try:
                        path=shell('pm','path',PACKAGE,check=False).stdout.strip()
                        if re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path):
                            owned=shell('sha256sum',path[8:]).split()[0]==record['sha256']
                    except Exception:pass
                if owned:
                    shell('am','force-stop',PACKAGE,check=False)
                    deleted=adb('uninstall',PACKAGE,check=False)
                    result['test_app_cleanup']=deleted.returncode==0 and 'Success' in deleted.stdout
                save()
        assert len(report['results'])==(2 if a.api==30 and a.journey not in ('catalog','storage','search-retry','home-recovery','wallpaper') else 1) and all(r.get('entry')=='PASS' and r.get(journey_key)=='PASS' and r.get('test_app_cleanup') for r in report['results']),'ANDROID_ACCEPTANCE_INCOMPLETE'
    finally:
        if proc is not None:
            old['adb']('emu','kill',check=False)
            try:proc.wait(timeout=20)
            except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
        old['adb']('kill-server',check=False);save()

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','isolated']);p.add_argument('root',type=Path);p.add_argument('sdk',type=Path);p.add_argument('reference',type=Path);p.add_argument('--pair',type=Path);p.add_argument('--source');p.add_argument('--api',type=int,choices=[28,30],default=30);p.add_argument('--journey',choices=['draft','settings-ui','catalog','storage','search-retry','home-recovery','wallpaper','keyboard','folder'],default='draft');a=p.parse_args()
    for key in ['root','sdk','reference']:
        setattr(a,key,getattr(a,key).absolute())
    if a.action=='prepare':prepare(a)
    else:
        assert a.pair is not None and re.fullmatch(r'[a-f0-9]{40}',a.source or '')
        a.pair=a.pair.absolute();isolated(a)
if __name__=='__main__':main()
