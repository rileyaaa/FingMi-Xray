#!/usr/bin/env python3
"""Linux/JDK synthetic JNI contract; not libmpv, Android or device execution."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from project import apply, blob, require

HERE = Path(__file__).resolve().parent
JAVA_PATH = 'libraries/mpvplayer/src/main/java/is/xyz/mpv/MPVLib.java'
STUBS = {
    'android/content/Context.java': 'package android.content; public class Context {}\n',
    'android/view/Surface.java': 'package android.view; public class Surface {}\n',
    'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}\n',
    'androidx/annotation/RestrictTo.java': ('package androidx.annotation; public @interface RestrictTo { '
                                           'Scope[] value(); enum Scope { LIBRARY_GROUP } }\n'),
}


def replace_once(text, old, new):
    require(text.count(old) == 1, 'negative control anchor drift')
    return text.replace(old, new, 1)


def run(cmd, cwd, expected_failure=False):
    result = subprocess.run([str(x) for x in cmd], cwd=cwd, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=60, check=False)
    if expected_failure:
        require(result.returncode == 1 and 'java.lang.AssertionError:' in result.stdout,
                'negative control did not fail by assertion: ' + result.stdout)
    else:
        require(result.returncode == 0, 'command failed: ' + result.stdout)
    return result.stdout


def main(base):
    javac = Path(shutil.which('javac')).resolve()
    java_home = javac.parent.parent
    cxx = shutil.which('c++')
    require(cxx is not None, 'c++ required')
    require(blob(base.read_bytes()) == '56c62dffb0a3c0e5c7ecd0d0a138df14f87e7693',
            'provide exact MPVLib.java after existing port_mpv_java, not raw upstream')
    with tempfile.TemporaryDirectory(prefix='mpv-file-identity-') as directory:
        work = Path(directory)
        target = work / 'media' / JAVA_PATH
        target.parent.mkdir(parents=True)
        shutil.copyfile(base, target)
        apply(work / 'media', 'media')
        sources = {
            'MPVLib.java': target.read_text(),
            'MpvFileEventOwner.java': (HERE / 'MpvFileEventOwner.java').read_text(),
            'mpv_file_event.h': (HERE / 'mpv_file_event.h').read_text(),
        }
        print(run([javac, '-version'], work).strip())
        print(run([cxx, '--version'], work).splitlines()[0])
        controls = [
            ('id32', 'mpv_file_event.h', 'static_cast<jlong>(entry)',
             'static_cast<jlong>(static_cast<int32_t>(entry))'),
            ('loaded_no_identity', 'mpv_file_event.h', 'loaded_ = true;\n        return active_;',
             'loaded_ = true;\n        return 0;'),
            ('end_from_active', 'mpv_file_event.h', 'clear();\n        // END',
             'entry = active_;\n        clear();\n        // END'),
            ('lost_queue_not_cleared', 'mpv_file_event.h', '        active_ = 0;\n        loaded_ = false;',
             '        loaded_ = false;'),
            ('ignore_entry', 'MpvFileEventOwner.java', 'if (event.entryId != entryId || ended)',
             'if (ended)'),
            ('ignore_request', 'MpvFileEventOwner.java', 'if (!awaitingReply || id != requestId)',
             'if (!awaitingReply)'),
            ('duplicate_legacy', 'MPVLib.java', 'observer.eventFileLifecycle(eventId, entryId, reason, error, errorString);',
             'observer.eventFileLifecycle(eventId, entryId, reason, error, errorString);\n'
             '      observer.event(eventId);'),
        ]
        for control in [None, *controls]:
            label = control[0] if control else 'baseline'
            trial = work / label
            trial.mkdir()
            values = dict(sources)
            if control:
                _, file, old, new = control
                values[file] = replace_once(values[file], old, new)
            for name, text in {**STUBS, **values}.items():
                path = trial / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            shutil.copyfile(HERE / 'driver.cpp', trial / 'driver.cpp')
            shutil.copyfile(HERE / 'IdentityContract.java', trial / 'IdentityContract.java')
            classes = trial / 'classes'
            classes.mkdir()
            run([javac, '--release', '8', '-encoding', 'UTF-8', '-Xlint:all,-options', '-Werror',
                 '-d', classes, *sorted(trial.rglob('*.java'))], trial)
            lib = trial / 'libidentity_contract.so'
            run([cxx, '-std=c++11', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared',
                 '-I', java_home / 'include', '-I', java_home / 'include/linux',
                 'driver.cpp', '-o', lib], trial)
            output = run([java_home / 'bin/java', '-Xcheck:jni', '-cp', classes,
                          'IdentityContract', lib], trial, bool(control))
            if control:
                print('PASS_NEGATIVE_CONTROL', label, next(l for l in output.splitlines()
                    if 'java.lang.AssertionError:' in l))
            else:
                print(output.strip())


if __name__ == '__main__':
    require(len(sys.argv) == 2, 'usage: local-contract.py <prior-projected-MPVLib.java>')
    main(Path(sys.argv[1]).resolve(strict=True))
