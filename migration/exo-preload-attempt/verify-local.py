#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile the exact production attempt owner with real JDK, no Android SDK."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

FILES = {
    'PreloadAttempt.java': '321ecf5a597bdecdc04f8450681197c85ebc2e52',
    'PreloadAttemptContract.java': 'f87a5f5c25a19e6fd3bffefd4927d72e50e66c3c',
}
CASES = (
    ('equal-source', 'current && this.source == source', 'current && this.source.equals(source)', 'identity not equals'),
    ('duplicate-pressure', 'if (!canWork(source) || pause != null) return null;', 'if (!canWork(source)) return null;', 'retry not duplicate pause'),
    ('duplicate-delivery', 'event != pause || pauseDelivered', 'event != pause', 'duplicate pause delivery'),
    ('ignore-resume-owner', 'if (canWork(source)) pause = null;', 'pause = null;', 'foreign resume ignored'),
    ('stale-pause', 'if (canWork(source)) pause = null;', '// old pause retained', 'resumed stale pause', 'resume'),
    ('same-source-retired-pause', '    current = false;\n    stopWork();', '    // old attempt not retired', 'retired attempt late pause rejected', 'attempt'),
    ('same-source-late-pause', 'event != pause || pauseDelivered', 'pauseDelivered', 'same source old attempt event rejected', 'attempt'),
    ('stale-epoch', 'event != pause || pauseDelivered', 'pauseDelivered', 'old epoch rejected', 'epoch'),
    ('stopped-work', 'return working && isCurrent(source);', 'return isCurrent(source);', 'stopped no work'),
    ('duplicate-terminal', 'if (!isCurrent(source) || terminalDelivered) return false;', 'if (!isCurrent(source)) return false;', 'duplicate terminal'),
    ('retire-missing', '    current = false;\n    stopWork();', '    stopWork();', 'retired owner'),
)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def verify(folder, java_home, env):
    folder = Path(folder).resolve(strict=True)
    data = {}
    for name, expected in FILES.items():
        path = folder / name
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise RuntimeError('fixed source missing: ' + name)
        raw = path.read_bytes()
        if blob(raw) != expected:
            raise RuntimeError('fixed source drift: ' + name)
        data[name] = raw.decode('utf-8')
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    java = Path(java_home) / 'bin'
    with tempfile.TemporaryDirectory(prefix='exo-preload-attempt-') as tmp:
        root = Path(tmp)
        for name, old, new, label, *trace in [('baseline', '', '', ''), *CASES]:
            raw = data['PreloadAttempt.java']
            if old:
                if raw.count(old) != 1:
                    raise RuntimeError('mutation anchor: ' + name)
                raw = raw.replace(old, new, 1)
            (root / 'PreloadAttempt.java').write_text(raw, encoding='utf-8')
            (root / 'PreloadAttemptContract.java').write_text(data['PreloadAttemptContract.java'], encoding='utf-8')
            classes = root / name
            classes.mkdir()
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options', '-Werror',
                            '-d', classes, root / 'PreloadAttempt.java'],
                           env=clean, check=True, timeout=45)
            actual = {p.relative_to(classes).as_posix() for p in classes.rglob('*.class')}
            expected = {'androidx/media3/exoplayer/source/preload/PreloadAttempt.class'}
            if actual != expected:
                raise RuntimeError('production class inventory ' + repr(actual))
            for path in actual:
                if (classes / path).read_bytes()[:8] != bytes.fromhex('cafebabe00000034'):
                    raise RuntimeError('not Java 8 bytecode: ' + path)
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options', '-Werror',
                            '-cp', classes, '-d', classes, root / 'PreloadAttemptContract.java'],
                           env=clean, check=True, timeout=45)
            result = subprocess.run([java / 'java', '-cp', classes,
                'androidx.media3.exoplayer.source.preload.PreloadAttemptContract', *trace],
                env=clean, capture_output=True, text=True, timeout=20)
            if old:
                if result.returncode != 1 or result.stderr.splitlines()[0:1] != [
                        'Exception in thread "main" java.lang.AssertionError: ' + label]:
                    raise RuntimeError('mutant not rejected: ' + name + '\n' + result.stdout + result.stderr)
                print('PASS_EXO_PRELOAD_MUTANT', name, 'ASSERT=' + label, flush=True)
            else:
                if result.returncode != 0 or result.stdout.strip() != 'PASS_EXO_PRELOAD_ATTEMPT 52 LOCAL_JVM_NOT_ANDROID_LOADING':
                    raise RuntimeError('baseline: ' + result.stdout + result.stderr)
                print(result.stdout.strip(), flush=True)
                print('PASS_EXO_PRELOAD_JAVA8_CLASS_INVENTORY 1', flush=True)
                for case, count in (('resume', 4), ('attempt', 6), ('epoch', 5)):
                    isolated = subprocess.run([java / 'java', '-cp', classes,
                        'androidx.media3.exoplayer.source.preload.PreloadAttemptContract', case],
                        env=clean, capture_output=True, text=True, timeout=20)
                    expected = 'PASS_EXO_PRELOAD_TRACE %s %d' % (case, count)
                    if isolated.returncode != 0 or isolated.stdout.strip() != expected:
                        raise RuntimeError('isolated trace: ' + isolated.stdout + isolated.stderr)
                    print(expected, flush=True)


if __name__ == '__main__':
    verify(Path(__file__).parent, Path(shutil.which('javac')).resolve().parent.parent, os.environ)
