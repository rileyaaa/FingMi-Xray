#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact command-side extension of the reviewed read-only disc menu state."""
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile

DIR = 'migration/mpv-disc-menu-command/'
FILES = {
    'native-rows.json': '00bed26190ddceed33a5997aaf305f822bf1aad1',
    'client-row.json': '387bb19859f758c32a5db0531d4f2a815ef3bcd2',
    'player-rows.json': '005b8430783c1f06d8f2a73450d0b1229597ee59',
    'ui-row.json': '6a26b4b9f2dbbb905e0af8804d53dbbc7fc39f74',
    'DiscMenuController.java': '6f1b8ad71835d613272f19b3c019e60e86d6d928',
    'MpvDiscMenuCommands.java': 'cbe810112b76b3fd885c7ce638fc0ae07ebefe52',
    'MpvDiscMenuState.java': 'e3ca4ab7a0fc4fedb7b457c8a11f68ad34938365',
    'DiscMenuCommandsContract.java': 'bf073ddcc99aa45ce0387707d42e30a3ea472e33',
    'disc-menu-command.h': '9e56a30bc0de0594c30611730519c1e21bb7df17',
    'DiscMenuCommandNativeContract.c': 'f943db4a4d3faa61c2bc5c0cf70b32e699ad7241',
}
COMMON = 'libraries/common/src/main/java/'
MPV = 'libraries/mpvplayer/src/main/java/'
UI = 'libraries/ui/src/main/java/'
P = 'androidx/media3/mpvplayer/'
C_ADDED = {'androidx/media3/common/DiscMenuController' + s + '.class'
           for s in ('', '$OpenCallback', '$OpenResult')}
M_ADDED = {P + 'nativebridge/MpvDiscMenuCommands' + s + '.class'
           for s in ('', '$Open', '$Queue', '$Timer', '$TimerAdapter')}
ADDED = C_ADDED | M_ADDED


def require(ok, why):
    if not ok:
        raise RuntimeError('disc menu command: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path, 'path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'identity ' + str(path))
    return raw


def preflight(src):
    data = {n: fixed(src / (DIR + n), oid) for n, oid in FILES.items()}
    native = json.loads(data['native-rows.json'])
    require({r['path'] for r in native} == {'player/command.c', 'player/discnav.c',
             'player/core.h', 'video/out/vo.h', 'video/out/vo.c'} and len(native) == 5,
            'native projection inventory')
    return data


def combine(rows, extra):
    # Check the prior projected state byte-for-byte, not merely the final output.
    result = {r['path']: dict(r) for r in rows}
    require(len(result) == len(rows), 'duplicate state row')
    for r in extra:
        p = r['path']
        require(p in result and result[p]['result'] == r['base'], 'state/command identity ' + p)
        old = result[p]
        require('checkpoints' not in old and 'checkpoints' not in r, 'nested composition')
        result[p] = dict(old, edits=old['edits'] + r['edits'], result=r['result'],
                         checkpoints=[[len(old['edits']), old['result']]])
    return list(result.values())


def specs(src, state):
    data = preflight(src)
    common_rows = json.loads(state['common-rows.json'])
    mpv_rows = json.loads(state['bridge-rows.json']) + [
        json.loads(state['player-row.json']), json.loads(state['dispatcher-row.json'])]
    mpv_rows = combine(mpv_rows, [json.loads(data['client-row.json'])] + json.loads(data['player-rows.json']))
    return (
        ('lib-common', COMMON, common_rows,
         {COMMON + 'androidx/media3/common/DiscMenuState.java': state['DiscMenuState.java'],
          COMMON + 'androidx/media3/common/DiscMenuController.java': data['DiscMenuController.java']},
         C_ADDED | {'androidx/media3/common/DiscMenuState.class'}),
        ('lib-mpvplayer', MPV, mpv_rows,
         {MPV + P + 'nativebridge/MpvDiscMenuState.java': data['MpvDiscMenuState.java'],
          MPV + P + 'nativebridge/MpvDiscMenuCommands.java': data['MpvDiscMenuCommands.java']},
         M_ADDED | {P + 'nativebridge/MpvDiscMenuState.class'}),
        ('lib-ui', UI, [json.loads(data['ui-row.json'])], {}, set()),
    )


def native_changes(src, root, project):
    data = preflight(src)
    return project(root, json.loads(data['native-rows.json']),
                   {'player/disc-menu-command.h': data['disc-menu-command.h']})


def no_core():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def contract(src, root, env):
    data = preflight(src)
    state_dir = src / 'migration/mpv-disc-menu-state'
    inputs = {
        'DiscMenuState.java': fixed(state_dir / 'DiscMenuState.java', '64693c93c048983b9c7fde2b5936756286a49bba'),
        'DiscMenuStateContract.java': fixed(state_dir / 'DiscMenuStateContract.java', 'dc076fe2801e6d417f681d6eab4a662363ce8bef'),
        'MPVLib.java': fixed(state_dir / 'MPVLib.java', 'c8be6fc9e71dc8d961b06a12f87525fb3f337bd9'),
        'MpvFileEventOwner.java': fixed(root / (MPV + P + 'nativebridge/MpvFileEventOwner.java'),
                                      'ca148ee3456ae13fe6ce3a3369b5446d70f65582'),
    }
    inputs.update({n: data[n] for n in ('DiscMenuController.java', 'MpvDiscMenuCommands.java',
        'MpvDiscMenuState.java', 'DiscMenuCommandsContract.java', 'disc-menu-command.h',
        'DiscMenuCommandNativeContract.c')})
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    java = Path(env['JAVA_HOME']) / 'bin'
    with tempfile.TemporaryDirectory(prefix='disc-menu-command-') as tmp:
        p = Path(tmp)
        for n, raw in inputs.items():
            (p / n).write_bytes(raw)
        cases = [
            (None, None, None, None),
            ('queue-is-open', '    return true;\n  }\n\n  boolean sendAction',
             '    finish(request, DiscMenuController.OpenResult.OPENED);\n    return true;\n  }\n\n  boolean sendAction',
             'queue is not opened'),
            ('ack-is-open', '    nativeState.refresh(read);\n    if (owns(request)) onStateChanged();',
             '    nativeState.refresh(read);\n    if (owns(request)) finish(request, DiscMenuController.OpenResult.OPENED);',
             'ack without active is not opened'),
            ('early-active', 'request != null && request.accepted && nativeState.get().phase',
             'request != null && nativeState.get().phase', 'active before ack is not opened'),
            ('late-ticket', '    if (!owns(request)) return;\n    if (!accepted) {',
             '    if (request == null) return;\n    if (!accepted) {',
             'old entry reply and timeout no read or delivery'),
            ('reentrant-receipt', '    if (epoch == completed && owner.isCurrentRequest(request.load)\n'
             '        && owner.isLoadedEntry(request.entry)) request.callback.onResult(result);',
             '    request.callback.onResult(result);', 'publication changed owner suppresses receipt'),
        ]
        original = inputs['MpvDiscMenuCommands.java'].decode('utf-8')
        for name, old, new, failure in cases:
            folder = p / (name or 'baseline')
            folder.mkdir()
            raw = original
            if name:
                require(raw.count(old) == 1, 'Java mutant anchor ' + name)
                raw = raw.replace(old, new, 1)
            (p / 'MpvDiscMenuCommands.java').write_text(raw, encoding='utf-8')
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options', '-Werror',
                            '-d', folder, *sorted(p.glob('*.java'))],
                           env=clean, check=True, timeout=45)
            if not name:
                out = subprocess.check_output([java / 'java', '-cp', folder,
                    P.replace('/', '.') + 'nativebridge.DiscMenuStateContract'],
                    env=clean, text=True, timeout=20)
                require(out.strip() == 'PASS_DISC_MENU_OWNER_STATE 113 NOT_ANDROID_OR_NATIVE_RUNTIME',
                        'preserved state contract')
                print(out.strip(), flush=True)
            result = subprocess.run([java / 'java', '-cp', folder,
                P.replace('/', '.') + 'nativebridge.DiscMenuCommandsContract'], env=clean,
                capture_output=True, text=True, timeout=20)
            if name:
                require(result.returncode == 1 and 'java.lang.AssertionError: ' + failure in result.stderr,
                        'Java mutant not rejected ' + name)
                print('PASS_DISC_MENU_COMMAND_MUTANT', name, failure, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() ==
                        'PASS_DISC_MENU_COMMAND_OWNER 63 NOT_ANDROID_OR_NATIVE_RUNTIME', 'command contract')
                print(result.stdout.strip(), flush=True)
        header = inputs['disc-menu-command.h'].decode('utf-8')
        native_cases = [
            (None, None, None),
            ('entry', 'return expected > 0 && playing == expected;', 'return expected > 0 && playing >= -1;'),
            ('active', '(opening ? supported : active)', '(opening ? supported : (active || supported))'),
            ('bounds', 'if (!(fx >= 0 && fx <= 1 && fy >= 0 && fy <= 1))', 'if (false)'),
        ]
        for name, old, new in native_cases:
            raw = header
            if name:
                require(raw.count(old) == 1, 'C mutant anchor ' + name)
                raw = raw.replace(old, new, 1)
            (p / 'disc-menu-command.h').write_text(raw, encoding='utf-8')
            out = p / 'native-test'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            p / 'DiscMenuCommandNativeContract.c', '-o', out],
                           env=clean, check=True, timeout=30)
            result = subprocess.run([out], cwd=p, env=clean, preexec_fn=no_core,
                                    capture_output=True, text=True, timeout=15)
            if name:
                require(result.returncode < 0 and 'Assertion' in result.stderr, 'C mutant not rejected ' + name)
                print('PASS_DISC_MENU_NATIVE_MUTANT', name, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() ==
                        'PASS_DISC_MENU_COMMAND_NATIVE 79 NOT_LIBMPV_RUNTIME', 'native command contract')
                print(result.stdout.strip(), flush=True)
