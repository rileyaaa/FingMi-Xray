#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline real Linux JNI plus bounded API fixtures; no network or GitHub actions."""
import hashlib
import json
import os
import re
import runpy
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
            # Real Media3 source wrapper requires Android/AGP; never replace it with API stubs.
            sources = [p for p in (ROOT/'java').glob('*.java') if p.name != 'HdmvPeriodMediaSource.java'] + list((ROOT/'tests/api-fixtures').rglob('*.java'))
            sources += [ROOT/'tests/SessionContract.java', ROOT/'tests/DataSourceContract.java',
                        ROOT/'tests/TransportCancellationContract.java', ROOT/'tests/MenuFrameContract.java', ROOT/'tests/MenuCanvasContract.java', ROOT/'tests/PeriodOwnershipContract.java', ROOT/'tests/SourceClockContract.java']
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
        # Compile the Android conditional branch as a HOST object only. This
        # verifies the production checked-seek reference is strong, not an
        # Android ABI/link result. The actual target uses the patched SDK.
        target_shape=work/'target-conditional.o'
        run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-D__ANDROID__', '-c',
             '-I'+str(java/'include'), '-I'+str(java/'include/linux'),
             '-I'+str(ROOT/'tests/include'), '-I'+str(ROOT/'native'),
             ROOT/'native/disc_jni.cpp','-o',target_shape])
        assert any(line.strip()=='U bd_seek_time_checked' for line in run(['nm','-u',target_shape]).splitlines())
        print('PASS_CHECKED_SEEK_STRONG_TARGET_REFERENCE HOST_OBJECT_NOT_ANDROID_LINK')
        helper=runpy.run_path(str(ROOT.parent/'build-android-disc.py'))
        for name, expected in helper['SOURCES'].items():
            data=(ROOT/name).read_bytes()
            assert hashlib.sha1(b'blob %d\0'%len(data)+data).hexdigest()==expected, name
        package=helper['CLASS_PATH']
        expected_local=helper['CLASSES']-{package+'HdmvPeriodMediaSource.class',package+'HdmvPeriodMediaSource$NoReplayPolicy.class'}
        actual={p.relative_to(baseline/'classes').as_posix() for p in (baseline/'classes'/package).glob('*.class')
                if not p.stem.split('$')[0].endswith('Contract')}
        assert actual==expected_local, (actual-expected_local,expected_local-actual)
        javap=run([java/'bin/javap','-p','-s','-classpath',baseline/'classes',helper['PACKAGE']+'HdmvNavigationSession'])
        methods=dict(re.findall(r'\bnative\s+[^\n;]+?\s+(\w+)\([^\n]*\)[^\n;]*;\s+descriptor:\s*(\S+)',javap))
        assert methods==helper['METHODS'],methods
        exports={line.split()[-1] for line in run(['nm','-D','--defined-only',baseline/'libfingmi_disc.so']).splitlines()
                 if line.split()[-1].startswith('Java_')}
        assert exports==helper['EXPORTS'],exports
        print('PASS_LOCAL_PERIOD_INVENTORY',len(actual),len(methods),len(exports),len(helper['SOURCES']),
              'WRAPPER_2_CLASSES_NOT_COMPILED_ANDROID')
        helper['selftest']()
        run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-O2', '-I'+str(ROOT/'tests/include'),
             '-I'+str(ROOT/'native'),ROOT/'tests/IgPlaneContract.cpp','-o',work/'ig-contract'])
        print(run([work/'ig-contract']).strip())
        for name in ('SessionContract','DataSourceContract','TransportCancellationContract','MenuFrameContract','MenuCanvasContract','PeriodOwnershipContract','SourceClockContract'):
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
             'return false;', 'DataSourceContract', 'discontinuity barrier'),
            ('loader-close-only','HdmvNavigationOwner.java',
             'if (!loaderClosed || !periodReleased) return;', 'if (!loaderClosed) return;',
             'PeriodOwnershipContract','loader end alone insufficient'),
            ('deliver-stale-event','HdmvNavigationOwner.java',
             'if (isCurrentTransport(source)) listener.onEvent(source, event);', 'listener.onEvent(source,event);',
             'PeriodOwnershipContract','late actual old generation events dropped'),
            ('close-retained-vm','HdmvNavigationDataSource.java',
             'if (owner == null && old != null) old.close();', 'if (old != null) old.close();',
             'PeriodOwnershipContract','DISC_OWNER_CLOSED'),
            ('remove-title-handoff','HdmvNavigationOwner.java',
             'if (titleChange || (dataDelivered && (playlistChange || reset)))',
             'if (dataDelivered && (playlistChange || reset))',
             'PeriodOwnershipContract','DISC_NAVIGATION_READ_FAILED'),
            ('ack-failed-transfer-end','HdmvNavigationDataSource.java',
             'try { owner.failed(this, failure); }', 'try { owner.loaderClosed(this); }',
             'PeriodOwnershipContract','failed transfer-end cannot authorize rebuild'),
            ('ignore-initializing-failure','HdmvNavigationDataSource.java',
             'try { transferInitializing(spec); }\n    catch (RuntimeException | Error failure) {\n      failTransferCallback(failure);\n      throw failure;\n    }',
             'transferInitializing(spec);','PeriodOwnershipContract','failed initialization cannot authorize rebuild')]
        for name,file,before,after,main_class,expected in java_mutations:
            folder=work/name;classes(folder,(file,before,after))
            result=execute(baseline,folder,main_class)
            assert result.returncode != 0 and expected in result.stderr, result.stdout+result.stderr
            records.append({'case':name,'status':'EXPECTED_REJECTION','diagnostic':expected})
            print('PASS_MUTATION_REJECTED',name)
        report = {
            'schema':1,'base':'04ab136c68de6fed1ab92a3666d5af381644cb5c',
            'status':'LOCAL_COMPONENT_ONLY_NOT_ADOPTED', 'records':records,
            'toolchain':{'java':run([java/'bin/javac','-version']).strip(),
                         'cxx':run(['c++','--version']).splitlines()[0]},
            'boundaries':['Actual installed Linux libbluray 1.3.4; not the pinned Android 1.4.1 build.',
                          'Local compilation uses a documented public ABI header excerpt, not the complete pinned SDK header.',
                          'Fixed upstream BaseDataSource compiled; Android/Media3 dependencies are explicitly test-only API fixtures.',
                          'Authored HDMV folder has a legal NOP object and no media playlist. Real title events and the genuine read failure are tested.',
                          'IG callback primitives and converted pixels are synthetic; NOP JNI has no rendered menu. No UDF ISO, AV, APK, ARM ABI or device playback tested.',
                          'HdmvPeriodMediaSource actual Media3 wrapper not compiled locally; requires target Android/AGP. No stand-in wrapper.',
                          'No repository write or Actions trigger.']}
        print('LOCAL_COMPONENT_EVIDENCE '+json.dumps(report,sort_keys=True), flush=True)
        print('PASS_OFFLINE_COMPONENT previous_checks=138 PERIOD_AND_CLOCK_SEPARATE mutation_rejections=10 NOT_ANDROID_NOT_HOST_INTEGRATION')

if __name__=='__main__': main()
