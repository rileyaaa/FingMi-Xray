#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Production Java owner/parser and C publication guard; no native runtime claims."""
import hashlib
from pathlib import Path
import os
import resource
import shutil
import subprocess
import sys
import tempfile

FILES = {
    'MpvMotionControl.java': 'b42f9b2db3509ce51ea65be0f11a60143d98ca8e',
    'MotionControlContract.java': '49025351d4d5fd50573b845864cad272aa88f292',
    'motion-control.h': '2f063f073cf953a92c53ba5a86bc1816b2726758',
    'MotionNativeContract.c': '2e78f95811e124177a7d2d25859392bd6b68a12f',
    'MpvFileEventOwner.java': 'ca148ee3456ae13fe6ce3a3369b5446d70f65582',
    'MPVLib.java': 'c8be6fc9e71dc8d961b06a12f87525fb3f337bd9',
}
JAVA = (
    ('no-command-reply', '&& ticket.accepted && state != null', '&& state != null', 'publication before reply'),
    ('wrong-receipt', 'state.receipt == ticket.token &&', '', 'wrong renderer receipt'),
    ('wrong-load', 'owner.isCurrentRequest(ticket.load) && owner.isLoadedEntry(ticket.entry)', 'true', 'old file receipt rejected'),
    ('wrong-surface', 'surface == ticket.surface', 'true', 'surface rebuild invalidates receipt'),
    ('unhealthy-renderer', '&& state.configured()', '', 'wrong renderer receipt'),
    ('reentrant-read', '&& attachment == surface.getAsLong()', '', 'surface changed during read'),
)
C = (
    ('wrong-entry', 'entry > 0 && entry == playing', 'entry > 0 && playing >= -1'),
    ('wrong-wid', 'wid == current_wid', 'current_wid >= -1'),
    ('old-epoch', 'old_epoch == epoch', 'old_epoch >= 0 && epoch >= 0'),
    ('unhealthy', 'motion_config_healthy(fps, supported, state) ? token : 0', '(supported || !supported) && (state || !state) ? token : 0'),
)


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def run(base, owner, fixture, java_home=None):
    paths = {n: base / n for n in FILES}
    paths['MpvFileEventOwner.java'], paths['MPVLib.java'] = owner, fixture
    data = {}
    for name, path in paths.items():
        raw = path.read_bytes()
        require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == FILES[name], 'identity ' + name)
        data[name] = raw.decode('utf-8')
    java = Path(java_home or Path(shutil.which('javac')).resolve().parent.parent) / 'bin'
    env = dict(os.environ, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        env.pop(key, None)
    with tempfile.TemporaryDirectory(prefix='motion-owner-') as tmp:
        p = Path(tmp)
        for name, raw in data.items():
            (p / name).write_text(raw, encoding='utf-8')
        original = data['MpvMotionControl.java']
        for case in (None, *JAVA):
            raw = original
            if case:
                name, old, new, failure = case
                require(raw.count(old) == 1, 'Java mutant anchor ' + name)
                raw = raw.replace(old, new, 1)
            (p / 'MpvMotionControl.java').write_text(raw, encoding='utf-8')
            classes = p / (case[0] if case else 'baseline')
            classes.mkdir()
            subprocess.run([java / 'javac', '--release', '8', '-encoding', 'UTF-8', '-Xlint:all,-options', '-Werror', '-d', classes, *sorted(p.glob('*.java'))], env=env, check=True, timeout=45)
            result = subprocess.run([java / 'java', '-cp', classes, 'androidx.media3.mpvplayer.nativebridge.MotionControlContract'], env=env, text=True, capture_output=True, timeout=20)
            if case:
                require(result.returncode == 1 and 'java.lang.AssertionError: ' + failure in result.stderr, 'Java mutant survived or wrong failure ' + name + ': ' + result.stderr)
                print('PASS_MOTION_JAVA_MUTANT', name, failure, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() == 'PASS_MOTION_CONTROL_OWNER 42 NOT_ANDROID_OR_GPU_RUNTIME', 'Java baseline')
                print(result.stdout.strip(), flush=True)
        original = data['motion-control.h']
        for case in (None, *C):
            raw = original
            if case:
                name, old, new = case
                require(raw.count(old) == 1, 'C mutant anchor ' + name)
                raw = raw.replace(old, new, 1)
            (p / 'motion-control.h').write_text(raw, encoding='utf-8')
            exe = p / 'native-test'
            subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', p / 'MotionNativeContract.c', '-o', exe], env=env, check=True, timeout=30)
            result = subprocess.run([exe], cwd=p, env=env, text=True, capture_output=True, timeout=15, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
            if case:
                require(result.returncode < 0 and 'Assertion' in result.stderr, 'C mutant survived ' + name)
                print('PASS_MOTION_C_MUTANT', name, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() == 'PASS_MOTION_NATIVE_RECEIPT 1025 NOT_LIBMPV_OR_GPU_RUNTIME', 'C baseline')
                print(result.stdout.strip(), flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 4, 'usage: verify-local.py <helper dir> <owner source> <MPVLib fixture>')
    run(*(Path(p).resolve() for p in sys.argv[1:]))
