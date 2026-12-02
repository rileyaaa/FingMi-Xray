#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Script load/unload ownership using the existing native long-result queue."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

DIR = 'migration/mpv-script-owner/'
MPV = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
FILES = {
    'MpvScriptRequests.java': '8228d130af3ebed7574983e0aa14b581b4f28bd1',
    'MpvScriptRequestsContract.java': 'bdf68378fc6c8ba4eeb31c822fda5c1bf760e248',
    'client-row.json': 'b6fd3edd3b9676664b48765c60c24316477eae30',
    'dispatcher-row.json': 'fc74a5c56302670c5ba454f8c390d950234572c0',
    'player-row.json': '81368ba678ded18acc28b394ebe4f8b06a9be99e',
    'host-row.json': '849f1ca3b74773a2e3cf3da34fdf78d0bb93fcbd',
}
ADDED = {P + 'nativebridge/MpvScriptRequests' + suffix + '.class'
         for suffix in ('', '$LoadCallback', '$LoadQueue', '$CommandQueue')}


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV script ownership: ' + why)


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
    row = json.loads(data['host-row.json'])
    require(row['path'] == 'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java'
            and row['base'] == '99046f37515aa5d159ed93f59f40497fad2d7491'
            and row['result'] == '643ba60c2091c7c4a7b9bb7020fe89d64b8ae4ed', 'host scope')
    fixed(src / row['path'], row['base'])
    return data


def specs(src, root, prior, project):
    data = preflight(src)
    extra = [json.loads(data[n]) for n in ('client-row.json', 'dispatcher-row.json', 'player-row.json')]
    require({r['path'] for r in extra} == {MPV + P + n for n in (
        'nativebridge/MpvClient.java', 'nativebridge/MpvCommandDispatcher.java', 'MpvPlayer.java')},
        'source scope')
    out = []
    matched = False
    for name, prefix, rows, additions, added in prior:
        if name == 'lib-mpvplayer':
            require(prefix == MPV and not matched, 'module identity')
            matched = True
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'prior row inventory')
            for row in extra:
                path = row['path']
                require(path in merged, 'missing prior projection ' + path)
                old = merged[path]
                require(old['result'] == row['base'], 'fixed predecessor ' + path)
                old['checkpoints'] = list(old.get('checkpoints', [])) + [
                    [len(old['edits']), old['result']]]
                old['edits'] = old['edits'] + row['edits']
                old['result'] = row['result']
                # Exercise the complete pinned chain and each anchor before adoption.
                result = project(root, [old], {})[root / path]
                require(blob(result) == row['result'], 'fixed result ' + path)
            rows = list(merged.values())
            target = MPV + P + 'nativebridge/MpvScriptRequests.java'
            additions = dict(additions)
            require(target not in additions and ADDED.isdisjoint(added), 'addition collision')
            additions[target] = data['MpvScriptRequests.java']
            added = added | ADDED
        out.append((name, prefix, rows, additions, added))
    require(matched, 'MPV module missing')
    return out


def apply_host(src, root, project):
    data = preflight(src)
    changes = project(root, [json.loads(data['host-row.json'])], {})
    for path, raw in changes.items():
        path.write_bytes(raw)
    print('PASS_MPV_SCRIPT_OWNER_HOST_SOURCE_PROJECTED_NOT_JAVAC', flush=True)


def contract(src, env):
    data = preflight(src)
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    java = Path(env['JAVA_HOME']) / 'bin'
    cases = (
        ('baseline', '', '', ''),
        ('wrong-key', '"client_id", new String[]', '"playlist_entry_id", new String[]',
         'real client_id key'),
        ('narrow-client', 'success ? result : 0', 'success ? (int) result : 0', '64 bit load ID'),
        ('missing-result', 'error >= 0 && result > 0 && owned.add(result)',
         'error >= 0 && owned.add(result)', 'error or missing client ID'),
        ('token', 'owner == null || owner != session || !canSubmit(requestId)',
         '!canSubmit(requestId)', 'old token cannot unload reused numeric ID'),
        ('lost-pending', '    loads.clear();', '    // stale loads retained',
         'old reply cannot claim new session'),
        ('unload-error', 'if (success) owned.remove(clientId);', 'owned.remove(clientId);',
         'failed unload can retry'),
        ('queue-rejection', 'if (!accepted) loads.remove(requestId);',
         '// rejected request retained', 'rejected load ignored'),
    )
    with tempfile.TemporaryDirectory(prefix='mpv-script-owner-') as tmp:
        p = Path(tmp)
        test = p / 'MpvScriptRequestsContract.java'
        test.write_bytes(data[test.name])
        for name, a, b, label in cases:
            raw = data['MpvScriptRequests.java'].decode()
            if a:
                require(raw.count(a) == 1, 'mutation anchor ' + name)
                raw = raw.replace(a, b, 1)
            source = p / 'MpvScriptRequests.java'
            source.write_text(raw, encoding='utf-8')
            classes = p / name
            classes.mkdir()
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options',
                            '-Werror', '-d', classes, source, test],
                           env=clean, check=True, timeout=45)
            result = subprocess.run([java / 'java', '-cp', classes,
                'androidx.media3.mpvplayer.nativebridge.MpvScriptRequestsContract'],
                env=clean, capture_output=True, text=True, timeout=20)
            if a:
                require(result.returncode == 1 and 'AssertionError: ' + label in result.stderr,
                        'mutant not rejected ' + name)
                print('PASS_MPV_SCRIPT_REQUESTS_MUTANT', name, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() ==
                        'PASS_MPV_SCRIPT_REQUESTS 69 LOCAL_JVM_QUEUE_NOT_NATIVE', 'owner contract')
                print(result.stdout.strip(), flush=True)
