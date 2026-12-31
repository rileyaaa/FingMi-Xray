#!/usr/bin/env python3
"""Native x86 versus translated ARM same-source control in a private CI unit."""
import argparse,hashlib,json,os,re,runpy,socket,subprocess as sp,time
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('sdk',type=Path);p.add_argument('reference',type=Path);p.add_argument('control',type=Path);a=p.parse_args()
entry=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')))
env=json.loads((a.root/'environment.json').read_text())
assert os.getuid()!=0 and os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
old=entry['load_reference'](a.reference);old['sdk_tools'](a.root,a.sdk)
adb=old['adb'];shell=old['shell'];package='org.fingmi.tv598bridgecontrol'
crash_formatter=runpy.run_path(str(a.reference/'scripts/xray-android-repro/native-crash-summary.py'))
crash_formatter['classify'].__globals__['PACKAGE']=package
def crash_buffer():
    value=adb('logcat','-d','-b','crash','-v','threadtime','-t','220',check=False,timeout=8)
    return value.stdout if value.returncode==0 and len(value.stdout)<256*1024 else None

def crash_details(before,after):
    if not isinstance(before,str) or not isinstance(after,str) or not after.startswith(before):return {'scope':'NO_UNAMBIGUOUS_NEW_RECORD'}
    raw=after[len(before):]
    summary=crash_formatter['classify'](raw,None,fresh_private_probe=True)
    if not summary:return {'scope':'NO_OWNED_TOMBSTONE'}
    chunks=[]
    for line in raw.splitlines():
        match=crash_formatter['LOG_LINE'].fullmatch(line)
        if match is None:continue
        value=match[1].strip()
        if value==crash_formatter['BEGIN']:chunks.append([])
        elif chunks:chunks[-1].append(value)
    owned=[g for g in chunks if any((m:=crash_formatter['PID'].fullmatch(v)) and m[2]==package for v in g)]
    out={'scope':'exact no-network disposable synthetic control process only','native':list(summary)}
    if len(owned)==1:
        # Only the abort reason, never raw log/registers/memory from other apps.
        reasons=[v[len("Abort message: \'"):-1] for v in owned[0] if v.startswith("Abort message: '") and v.endswith("'")]
        if len(reasons)==1 and re.fullmatch(r'[A-Za-z0-9 _.:,;()\[\]/=+*?!<>-]{1,600}',reasons[0]):
            out['abort_reason']=reasons[0]
    return out

manifest=json.loads((a.control/'CONTROL.json').read_text());assert manifest['state']=='DIAGNOSTIC_NOT_TV_APK'
out=a.root/'control-results';out.mkdir();report={'scope':'same-source native x86_64 versus translated ARM control; not TV UI acceptance or Hisense proof','results':[]}
def save():(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
proc=None;save()
try:
    adb('start-server');assert adb('devices').strip()=='List of devices attached'
    with (out/'emulator.log').open('w') as log:
        proc=sp.Popen([str(a.sdk/'emulator/emulator'),'-avd',entry['AVD'],'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
    old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240)
    assert shell('getprop','ro.build.version.sdk')=='30'
    assert shell('getprop','ro.dalvik.vm.native.bridge')=='libndk_translation.so'
    for record in manifest['apks']:
        apk=a.control/record['file'];assert hashlib.sha256(apk.read_bytes()).hexdigest()==record['sha256']
        assert 'package:'+package not in shell('pm','list','packages',package).splitlines()
        row=dict(record,state='NOT_RUN');report['results'].append(row);save();installed=False
        try:
            result=adb('install','-t','--streaming','--no-incremental',apk,check=False,timeout=240)
            assert result.returncode==0 and 'Success' in result.stdout;installed=True
            path=shell('pm','path',package);assert re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path)
            assert shell('sha256sum',path[8:]).split()[0]==record['sha256']
            info=shell('dumpsys','package',package)
            assert re.search(r'primaryCpuAbi='+re.escape(record['abi'])+r'\b',info)
            before=crash_buffer()
            shell('am','start','-W','-n',package+'/.BridgeControl',timeout=30)
            for _ in range(40):
                raw=shell('run-as',package,'cat','files/phases',check=False).stdout.strip()
                lines=raw.splitlines();allowed={'SEQ_ENTER','SEQ_RETURN','VERSION_RETURN','OFFLINE_CHECK_RETURN','TRUST_NOT_REQUIRED','PASS','JAVA_FAILURE'}
                if lines and set(lines)<=allowed:row['phases']=lines
                if lines and lines[-1] in {'PASS','JAVA_FAILURE'}:break
                time.sleep(.5)
            row['state']='PASS' if row.get('phases')==['SEQ_ENTER','SEQ_RETURN','VERSION_RETURN','OFFLINE_CHECK_RETURN','TRUST_NOT_REQUIRED','PASS'] else 'INCOMPLETE_OR_CRASHED'
            if row['state']!='PASS':
                row['diagnostic']=crash_details(before,crash_buffer())
                print('TV598_BRIDGE_DIAGNOSTIC',record['abi'],json.dumps(row['diagnostic'],sort_keys=True),flush=True)
        finally:
            if installed:row['cleanup']=adb('uninstall',package,check=False).returncode==0
            save();print('TV598_BRIDGE_CONTROL',record['abi'],row['state'],row.get('phases',[]),flush=True)
    assert len(report['results'])==3 and report['results'][0]['abi']=='x86_64'
    assert report['results'][0]['state']=='PASS','NATIVE_X86_CONTROL_FAILED'
finally:
    if proc is not None:
        adb('emu','kill',check=False)
        try:proc.wait(timeout=20)
        except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
    adb('kill-server',check=False);save()
