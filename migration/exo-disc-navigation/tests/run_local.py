#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline real Linux JNI plus bounded API fixtures; no network or GitHub actions."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from author_disc import author_disc

ROOT = Path(__file__).resolve().parents[1]

def run(args, *, expect=0):
    result = subprocess.run([str(x) for x in args], capture_output=True, text=True, timeout=40)
    if result.returncode != expect:
        raise RuntimeError('local command failed:\n' + result.stdout + result.stderr)
    return result.stdout + result.stderr

def main():
    java = Path(shutil.which('javac')).resolve().parents[1]
    fixed = ROOT / 'tests/api-fixtures/androidx/media3/datasource/BaseDataSource.java'
    raw = fixed.read_bytes()
    oid = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    assert oid == 'e5d7fd4e779e1f6729012ef8b1ffd56ac41f9224'
    records = []
    with tempfile.TemporaryDirectory(prefix='fingmi-disc-offline-') as temporary:
        work = Path(temporary)
        # Local UTF-8 source path also exercises JNI path bytes rather than modified UTF-8.
        disc = work / 'owned disc \u4e2d\u6587 \U0001f9ea'
        author_disc(disc)
        def native(folder, text=None):
            folder.mkdir(parents=True, exist_ok=True)
            source = ROOT / 'native/disc_jni.cpp'
            if text is not None:
                source = folder / 'disc_jni.cpp'; source.write_text(text)
            run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                 '-pthread', '-Wl,-z,max-page-size=16384', '-Wl,--no-undefined',
                 '-I'+str(java/'include'), '-I'+str(java/'include/linux'),
                 '-I'+str(ROOT/'tests/include'), '-I'+str(ROOT/'native'), source, '-Wl,-l:libbluray.so.2',
                 '-o', folder/'libfingmi_disc.so'])
        def classes(folder, change=None):
            sources = list((ROOT/'java').glob('*.java')) + list((ROOT/'tests/api-fixtures').rglob('*.java'))
            sources += [ROOT/'tests/SessionContract.java', ROOT/'tests/DataSourceContract.java',
                        ROOT/'tests/TransportCancellationContract.java', ROOT/'tests/MenuFrameContract.java', ROOT/'tests/MenuCanvasContract.java']
            if change:
                name, before, after = change
                base = ROOT/'java'/name
                content = base.read_text()
                assert content.count(before) == 1
                target = folder/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text(content.replace(before,after))
                sources = [target if s == base else s for s in sources]
            run([java/'bin/javac', '--release', '11', '-Xlint:all', '-Werror', '-d', folder/'classes', *sources])
        def execute(native_folder, class_folder, name):
            return subprocess.run([str(java/'bin/java'), '-Xcheck:jni',
                '-Djava.library.path='+str(native_folder), '-cp', str(class_folder/'classes'),
                'androidx.media3.exoplayer.source.iso.'+name, str(disc)],
                capture_output=True, text=True, timeout=30)
        baseline = work/'baseline'; native(baseline); classes(baseline)
        run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-O2', '-I'+str(ROOT/'tests/include'),
             '-I'+str(ROOT/'native'),ROOT/'tests/IgPlaneContract.cpp','-o',work/'ig-contract'])
        print(run([work/'ig-contract']).strip())
        for name in ('SessionContract','DataSourceContract','TransportCancellationContract','MenuFrameContract','MenuCanvasContract'):
            result = execute(baseline, baseline, name)
            assert result.returncode == 0, result.stdout+result.stderr
            records.append({'case':name,'status':'PASS','stdout':result.stdout.strip(),
                            'stderr_boundary':'Native NOP fixture has no playlist; real read error is expected and tested.'})
            print(result.stdout.strip())
        cpp = (ROOT/'native/disc_jni.cpp').read_text()
        mutations = [
            ('drop-native-title-event',
             'const jint values[2] = {static_cast<jint>(actual.event), static_cast<jint>(actual.param)};',
             'const jint values[2] = {0, static_cast<jint>(actual.param)};',
             'real HDMV title event'),
            ('retain-retired-native-handle', 'sessions.erase(it);',
             '/* mutation: leaked retired session retained in registry */', 'DISC_SESSION_CAPACITY'),
        ]
        for name, before, after, expected in mutations:
            assert cpp.count(before) == 1
            folder=work/name; native(folder, cpp.replace(before,after))
            result=execute(folder,baseline,'SessionContract')
            assert result.returncode != 0 and expected in result.stderr, result.stdout+result.stderr
            records.append({'case':name,'status':'EXPECTED_REJECTION','diagnostic':expected})
            print('PASS_MUTATION_REJECTED',name)
        java_mutations = [
            ('accept-corrupt-packet','M2tsPacketReader.java',
             'if ((packet[4] & 255) != 0x47)', 'if (false)', 'SessionContract',
             'accepted: DISC_M2TS_SYNC_LOST'),
            ('erase-demux-reset-barrier','HdmvNavigationSession.java',
             'return event == EVENT_PLAYLIST_STOP || event == EVENT_DISCONTINUITY || event == EVENT_SEEK;',
             'return false;', 'DataSourceContract', 'discontinuity barrier')]
        for name,file,before,after,main_class,expected in java_mutations:
            folder=work/name;classes(folder,(file,before,after))
            result=execute(baseline,folder,main_class)
            assert result.returncode != 0 and expected in result.stderr, result.stdout+result.stderr
            records.append({'case':name,'status':'EXPECTED_REJECTION','diagnostic':expected})
            print('PASS_MUTATION_REJECTED',name)
        report = {
            'schema':1,'base':'3bcf09e96ed20db997a3dfded226e3464b6ab82d',
            'status':'LOCAL_COMPONENT_ONLY_NOT_ADOPTED', 'records':records,
            'toolchain':{'java':run([java/'bin/javac','-version']).strip(),
                         'cxx':run(['c++','--version']).splitlines()[0]},
            'boundaries':['Actual installed Linux libbluray 1.3.4; not the pinned Android 1.4.1 build.',
                          'Local compilation uses a documented public ABI header excerpt, not the complete pinned SDK header.',
                          'Fixed upstream BaseDataSource compiled; Android/Media3 dependencies are explicitly test-only API fixtures.',
                          'Authored HDMV folder has a legal NOP object and no media playlist. Real title events and the genuine read failure are tested.',
                          'IG callback primitives and converted pixels are synthetic; NOP JNI has no rendered menu. No UDF ISO, AV, APK, ARM ABI or device playback tested.',
                          'No repository write or Actions trigger.']}
        print('LOCAL_COMPONENT_EVIDENCE '+json.dumps(report,sort_keys=True), flush=True)
        print('PASS_OFFLINE_COMPONENT previous_checks=96 IG_AND_MENU_SEPARATE mutation_rejections=4 NOT_ANDROID_NOT_HOST_INTEGRATION')

if __name__=='__main__': main()
