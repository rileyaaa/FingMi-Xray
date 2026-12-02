#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact ordinary MPV log listener provider; no native command/ABI changes."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

DIR = 'migration/mpv-log-provider/'
MPV = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
FILES = {
    'MpvLogDelivery.java': 'c37e6690c8b40f8f0c561eade87e882920973c28',
    'MpvLogDeliveryContract.java': '176a5d658e9c52ccec2036f23b50bbdb8d343c73',
    'rows.json': '41381f41b56e0a6fb10370591e6a1fc1091cb8d9',
}
ADDED = {P + 'nativebridge/MpvLogDelivery' + suffix + '.class'
         for suffix in ('', '$Listener', '$Registration', '$State')}


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV native log listener: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'identity ' + str(path))
    return raw


def preflight(src):
    data = {name: fixed(src / (DIR + name), oid) for name, oid in FILES.items()}
    host = fixed(src / 'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java',
                 '99046f37515aa5d159ed93f59f40497fad2d7491')
    require(b'player.setLogListener(LOG_LEVEL_ERROR, this::onLogMessage)' in host
            and b'player.setLogListener(LOG_LEVEL_ERROR, null)' in host,
            'fixed TV listener registration/release')
    return data


def specs(src, root, prior, project):
    data = preflight(src)
    extra = json.loads(data['rows.json'])
    require({r['path'] for r in extra} == {
        'MpvPlayer.java', 'nativebridge/MpvClient.java',
        'nativebridge/MpvCommandDispatcher.java'} and len(extra) == 3, 'row inventory')
    out = []
    matched = False
    for name, prefix, rows, additions, added in prior:
        if name == 'lib-mpvplayer':
            require(prefix == MPV and not matched, 'module identity')
            matched = True
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'prior row inventory')
            for row in extra:
                path = MPV + P + row['path']
                require(path in merged, 'missing prior projection ' + path)
                old = merged[path]
                require(old['result'] == row['base'], 'prior projection identity ' + path)
                # Independently reconstruct the prior source, including all earlier
                # byte checkpoints, without writing it to the source tree.
                raw = project(root, [old], {})[root / path]
                require(blob(raw) == row['base'], 'prior projected bytes')
                for a, b in row['edits']:
                    a, b = a.encode(), b.encode()
                    require(a and raw.count(a) == 1, 'anchor ' + path)
                    raw = raw.replace(a, b, 1)
                old['checkpoints'] = list(old.get('checkpoints', [])) + [
                    [len(old['edits']), old['result']]]
                old['edits'] = old['edits'] + row['edits']
                old['result'] = blob(raw)
                print('MPV_LOG_PROVIDER_SOURCE', path, row['base'], old['result'], flush=True)
            rows = list(merged.values())
            additions = dict(additions)
            target = MPV + P + 'nativebridge/MpvLogDelivery.java'
            require(target not in additions and ADDED.isdisjoint(added), 'class collision')
            additions[target] = data['MpvLogDelivery.java']
            added = added | ADDED
        out.append((name, prefix, rows, additions, added))
    require(matched, 'MPV module missing')
    return out


def contract(src, env):
    data = preflight(src)
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    java = Path(env['JAVA_HOME']) / 'bin'
    cases = (
        ('baseline', '', '', ''),
        ('level', 'level > registration.maxLevel', 'level < registration.maxLevel',
         'threshold and empty text'),
        ('registration', 'if (state == observed) {', 'if (true) {', 'replaced registration'),
        ('session', 'observed.session != session || !observed.registration.isPresent()',
         '!observed.registration.isPresent()', 'restart stale guard'),
    )
    with tempfile.TemporaryDirectory(prefix='mpv-log-provider-') as tmp:
        p = Path(tmp)
        test = p / 'MpvLogDeliveryContract.java'
        test.write_bytes(data[test.name])
        for name, a, b, label in cases:
            raw = data['MpvLogDelivery.java'].decode()
            if a:
                require(raw.count(a) == 1, 'mutant anchor ' + name)
                raw = raw.replace(a, b, 1)
            source = p / 'MpvLogDelivery.java'
            source.write_text(raw, encoding='utf-8')
            classes = p / name
            classes.mkdir()
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options',
                            '-Werror', '-d', classes, source, test],
                           env=clean, check=True, timeout=45)
            result = subprocess.run([java / 'java', '-cp', classes,
                'androidx.media3.mpvplayer.nativebridge.MpvLogDeliveryContract'],
                env=clean, capture_output=True, text=True, timeout=20)
            if a:
                require(result.returncode == 1 and 'AssertionError: ' + label in result.stderr,
                        'mutant not rejected ' + name)
                print('PASS_MPV_LOG_DELIVERY_MUTANT', name, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() ==
                        'PASS_MPV_LOG_DELIVERY 12 LOCAL_JVM_NOT_ANDROID_NATIVE', 'delivery contract')
                print(result.stdout.strip(), flush=True)
