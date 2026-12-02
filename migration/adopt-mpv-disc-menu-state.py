#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Project and verify the actual native-entry disc menu state path."""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
from zipfile import ZipFile

DIR = 'migration/mpv-disc-menu-state/'
FILES = {
    'module-source-inventory.json': '2d0b15da225ed6fc829f5a1b781102bde043bebc',
    'ordinary-api-rows.json': '20b03f6b9de980de7b2dddf0c33d0bdd39531a02',
    'dovi-java-rows.json': '56de1127c8e985d3a900d4225bf12f2756332c27',
    'dovi-native-row.json': '7ba7aded421ca3ed08d8d0cf813be0ccf6047aaa',
    'annotations.py': 'f53ad2e11ef7966bca72208c089660ce1fa30db3',
    'host-binding.py': 'd2bad9149d44c5497b0b77d26c05cb292e5d9e46',
    'native-rows.json': '424730f41c7ded5b8036b007268cd93438f69359',
    'common-rows.json': '3c3e1f83763771731f21b189511855431dfeaf40',
    'bridge-rows.json': '8bf9acc21056ab06acefaeef3780099a5f5f88ea',
    'player-row.json': 'b89831f852103ab97fa8f62eb2d55a4a77eb14ad',
    'dispatcher-row.json': '759a0fff71c0e044edcb7584ca7639a185ff8b38',
    'host-row.json': 'df60a1fcfc6e54f4ead900473f7301377cb01a9a',
    'disc-menu-owner.h': 'b6cc8ab3fc14dde3440d58666e043171dcde78ea',
    'DiscMenuState.java': '64693c93c048983b9c7fde2b5936756286a49bba',
    'MpvDiscMenuState.java': '6cd698aa365d722865755cd2c865374141462fe5',
    'DiscMenuNativeContract.c': '8d7c53a8b8a63df8333fce881d0b334838d7ad5f',
    'MPVLib.java': 'c8be6fc9e71dc8d961b06a12f87525fb3f337bd9',
    'DiscMenuStateContract.java': 'dc076fe2801e6d417f681d6eab4a662363ce8bef',
}
COMMON = 'libraries/common/src/main/java/'
MPV = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
OWNER = MPV + P + 'nativebridge/MpvFileEventOwner.java'
PROOF = '88d9a7378ef3b3e5a5f068fa94132267c60d5e58'
ADDED = {'androidx/media3/common/DiscMenuState.class', P + 'nativebridge/MpvDiscMenuState.class'}
ADDED |= {'androidx/media3/common/DiscMenuController' + suffix + '.class'
          for suffix in ('', '$OpenCallback', '$OpenResult')}
ADDED |= {P + 'nativebridge/MpvDiscMenuCommands' + suffix + '.class'
          for suffix in ('', '$Open', '$Queue', '$Timer', '$TimerAdapter')}
COMMAND_PROJECT = 'a5d1bde884b7e76fb5bc8caf852b9cc1e8a2a5ec'
MOTION_PROJECT = '9dd306354a936b19c723df62c10a1f5276798f0a'
ADDED |= {P + 'nativebridge/MpvMotionControl' + suffix + '.class'
          for suffix in ('', '$Settings', '$State', '$Ticket')}
ADDED.add(P + 'nativebridge/MpvClient$MotionChange.class')
LOG_PROVIDER_PROJECT = '912c3c29e705ba616c0fb2351cc4f4f109da78c0'
ADDED |= {P + 'nativebridge/MpvLogDelivery' + suffix + '.class'
          for suffix in ('', '$Listener', '$Registration', '$State')}
ADDED.add(P + 'nativebridge/MpvScriptBinding.class')
SCRIPT_OWNER_PROJECT = 'c135a5768aee19b9c6511ad624fc5f9f8bf71076'
ADDED |= {P + 'nativebridge/MpvScriptRequests' + suffix + '.class'
          for suffix in ('', '$LoadCallback', '$LoadQueue', '$CommandQueue')}
AUDIO_COMPLETION_PROJECT = '0e2eff2a38efb40dcbc3a3ea0cc14fc2687736f3'
ADDED |= {P + 'nativebridge/MpvAudioFilterCompletion' + suffix + '.class'
          for suffix in ('', '$Owner', '$Graph', '$Queue', '$Listener', '$Transaction')}
FONT_SCRIPT_DATA_PROJECT = '5591b368772e65b292b4255dd93672a262041d36'
ADDED |= {P + 'options/MpvFontPreferences.class', P + 'nativebridge/MpvScriptData.class'}
DOVI_ADDED = {P + 'nativebridge/MpvClient$DolbyVisionChange.class'}
ADDED |= DOVI_ADDED
STARTUP_IO_PROJECT = '591e98c49adc31df74980271947198764c12e2a6'
STARTUP_IO_ADDED = {P + 'media/MpvStreamRegistration.class',
                    P + 'media/MpvProgressiveStream.class',
                    P + 'media/MpvProgressiveStream$Cursor.class',
                    P + 'media/MpvStreamRegistration$CancellableSource.class'}
ADDED |= STARTUP_IO_ADDED


def require(ok, why):
    if not ok:
        raise RuntimeError('disc menu state: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path, 'path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'identity ' + str(path))
    return raw


def command_project(src):
    path = src / 'migration/mpv-disc-menu-command/project.py'
    fixed(path, COMMAND_PROJECT)
    return runpy.run_path(str(path))


def motion_project(src):
    path = src / 'migration/mpv-motion-control/project.py'
    fixed(path, MOTION_PROJECT)
    return runpy.run_path(str(path))


def log_provider_project(src):
    path = src / 'migration/mpv-log-provider/project.py'
    fixed(path, LOG_PROVIDER_PROJECT)
    return runpy.run_path(str(path))


def script_owner_project(src):
    path = src / 'migration/mpv-script-owner/project.py'
    fixed(path, SCRIPT_OWNER_PROJECT)
    return runpy.run_path(str(path))


def audio_completion_project(src):
    path = src / 'migration/mpv-audio-completion/project.py'
    fixed(path, AUDIO_COMPLETION_PROJECT)
    return runpy.run_path(str(path))


def font_script_data_project(src):
    path = src / 'migration/mpv-font-script-data/project.py'
    fixed(path, FONT_SCRIPT_DATA_PROJECT)
    return runpy.run_path(str(path))


def startup_io_project(src):
    path = src / 'migration/mpv-startup-io/project.py'
    fixed(path, STARTUP_IO_PROJECT)
    return runpy.run_path(str(path))


def preflight(src):
    startup_io_project(src)['preflight'](src)
    font_script_data_project(src)['preflight'](src)
    audio_completion_project(src)['preflight'](src)
    script_owner_project(src)['preflight'](src)
    log_provider_project(src)['preflight'](src)
    command_project(src)['preflight'](src)
    motion_project(src)['preflight'](src)
    data = {name: fixed(src / (DIR + name), oid) for name, oid in FILES.items()}
    host = src / 'app/src/main/java/com/fongmi/android/tv'
    manager = fixed(host / 'player/PlayerManager.java', '6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa')
    activity = fixed(host / 'ui/activity/PlaybackActivity.java', 'c7a3a03290da7f28bf65cdb6ef7aae9bcbabe850')
    require(b'player.getDiscMenuState().navigationPlaybackOngoing' in manager
            and b'onDiscMenuStateChanged' in manager
            and b'current.getDiscMenuState().navigationPlaybackOngoing' in activity
            and b'mController.addListener(this)' in activity, 'fixed TV menu consumers')
    return data


def project(root, rows, additions):
    root = root.resolve(strict=True)
    changes = {}
    for row in rows:
        target = root / row['path']
        require(target.is_relative_to(root) and target not in changes, 'projection scope')
        raw = fixed(target, row['base'])
        checkpoints = dict(row.get('checkpoints', []))
        require(all(0 < i < len(row['edits']) for i in checkpoints), 'projection checkpoint scope')
        for index, (a, b) in enumerate(row['edits'], 1):
            a, b = a.encode(), b.encode()
            require(a and raw.count(a) == 1, 'anchor ' + row['path'])
            raw = raw.replace(a, b, 1)
            if index in checkpoints:
                require(blob(raw) == checkpoints[index], 'prior state checkpoint ' + row['path'])
        require(blob(raw) == row['result'], 'projected identity ' + row['path'])
        changes[target] = raw
    for path, raw in additions.items():
        target = root / path
        require(target.is_relative_to(root) and target not in changes and not target.exists()
                and not target.is_symlink() and target.parent.resolve() == target.parent
                and target.parent.is_dir(), 'addition collision ' + path)
        changes[target] = raw
    return changes


def apply_native(src, root):
    data = preflight(src)
    changes = project(root, json.loads(data['native-rows.json']),
                      {'player/disc-menu-owner.h': data['disc-menu-owner.h']})
    for p, raw in changes.items():
        p.write_bytes(raw)
    print('DISC_MENU_NATIVE_SOURCE_PROJECTED', len(changes), flush=True)
    commands = command_project(src)['native_changes'](src, root, project)
    for p, raw in commands.items():
        p.write_bytes(raw)
    changes.update(commands)
    print('DISC_MENU_COMMAND_NATIVE_SOURCE_PROJECTED', len(commands), flush=True)
    motion = motion_project(src)['native_changes'](src, root, project)
    for p, raw in motion.items():
        p.write_bytes(raw)
    changes.update(motion)
    print('MOTION_NATIVE_SOURCE_PROJECTED', len(motion), flush=True)
    row = json.loads(data['dovi-native-row.json'])
    require((row['path'], row['base'], row['result'], len(row['edits'])) ==
            ('player/command.c', '1a4ffab0f1112a86aca2e7dfceb8e2dcb6af9518',
             'bbe324ad634312498f99dddc02434b0ef1b3a9cf', 4), 'DV native inventory')
    dovi = project(root, [row], {})
    for p, raw in dovi.items():
        p.write_bytes(raw)
    changes.update(dovi)
    print('DOVI_NATIVE_SOURCE_PROJECTED', len(dovi), flush=True)
    startup = startup_io_project(src)['project_native'](src, root, 'native')
    changes.update(startup)
    print('MPV_STARTUP_IO_NATIVE_SOURCE_PROJECTED', len(startup), flush=True)
    return changes


def apply_host(src, root):
    data = preflight(src)
    changes = project(root, [json.loads(data['host-row.json'])], {})
    for p, raw in changes.items():
        p.write_bytes(raw)
    print('DISC_MENU_DIRECT_HOST_LISTENER_PROJECTED', flush=True)
    runpy.run_path(str(src / (DIR + 'host-binding.py')))['apply'](root)
    motion_project(src)['apply_host'](src, root, project)


def apply_script_owner_host(src, root):
    script_owner_project(src)['apply_host'](src, root, project)


def contract(src, root, env):
    data = preflight(src)
    owner = fixed(root / OWNER, 'ca148ee3456ae13fe6ce3a3369b5446d70f65582')
    actual = fixed(root / (MPV + 'is/xyz/mpv/MPVLib.java'), 'ebddacdc2b2c26dd7b5ff49f66b28c87786d4e1f')
    for n, value in (('MPV_EVENT_START_FILE', 6), ('MPV_EVENT_END_FILE', 7),
                     ('MPV_EVENT_FILE_LOADED', 8), ('MPV_EVENT_SEEK', 20),
                     ('MPV_EVENT_PLAYBACK_RESTART', 21), ('MPV_END_FILE_REASON_REDIRECT', 5)):
        require(('int %s = %d;' % (n, value)).encode() in actual, 'native event constant ' + n)
    clean = dict(env, LC_ALL='C.UTF-8')
    for k in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(k, None)
    java = Path(env['JAVA_HOME']) / 'bin'
    with tempfile.TemporaryDirectory(prefix='disc-menu-state-') as tmp:
        p = Path(tmp)
        for n in ('disc-menu-owner.h', 'DiscMenuNativeContract.c', 'DiscMenuState.java',
                  'MpvDiscMenuState.java', 'DiscMenuStateContract.java', 'MPVLib.java'):
            (p / n).write_bytes(data[n])
        (p / 'MpvFileEventOwner.java').write_bytes(owner)
        subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                        str(p / 'DiscMenuNativeContract.c'), '-o', str(p / 'native')],
                       env=clean, check=True, timeout=30)
        out = subprocess.check_output([p / 'native'], env=clean, text=True, timeout=15)
        require(out.strip() == 'PASS_DISC_MENU_NATIVE_FLAGS 256 NOT_LIBMPV_RUNTIME', 'native flag contract')
        print(out.strip(), flush=True)
        cases = [(None, None, None, None),
                 ('late-owner', 'if (!owner.isLoadedEntry(entryOf(payload))) return false;', '// missing owner guard', 'stale owner caused read'),
                 ('stale-value', 'return refresh(readCurrent);', 'return refresh(() -> payload);', 'check 7'),
                 ('reentrant-owner', 'if (!owner.isCurrentRequest(currentRequest) || !owner.isLoadedEntry(currentEntry)) return false;',
                  '// missing reentrant owner guard', 'check 101')]
        for name, old, new, failure in cases:
            classes = p / (name or 'baseline')
            classes.mkdir()
            raw = data['MpvDiscMenuState.java'].decode()
            if name:
                require(raw.count(old) == 1, 'mutant anchor')
                raw = raw.replace(old, new, 1)
            (p / 'MpvDiscMenuState.java').write_text(raw, encoding='utf-8')
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options', '-Werror',
                            '-d', classes, *sorted(p.glob('*.java'))], env=clean, check=True, timeout=45)
            result = subprocess.run([java / 'java', '-cp', classes,
                'androidx.media3.mpvplayer.nativebridge.DiscMenuStateContract'], env=clean,
                capture_output=True, text=True, timeout=20)
            if name:
                require(result.returncode == 1 and 'java.lang.AssertionError: ' + failure in result.stderr,
                        'mutant not rejected ' + name)
                print('PASS_DISC_MENU_OWNER_MUTANT', name, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() ==
                        'PASS_DISC_MENU_OWNER_STATE 113 NOT_ANDROID_OR_NATIVE_RUNTIME', 'owner contract')
                print(result.stdout.strip(), flush=True)


def module_source_inventory(specs):
    result = {}
    for name, prefix, rows, additions, added in specs:
        paths = [r['path'] for r in rows]
        require(name not in result and len(paths) == len(set(paths))
                and set(paths).isdisjoint(additions)
                and all(p.startswith(prefix) and p.endswith('.java')
                        for p in [*paths, *additions]), 'duplicate or foreign module source')
        result[name] = {
            'prefix': prefix,
            'rows': {r['path'][len(prefix):]: [r['base'], r['result']] for r in rows},
            'additions': {p[len(prefix):]: blob(raw) for p, raw in additions.items()},
        }
    return result


def check_source_inventory(actual, expected):
    require(actual == expected, 'module source inventory')


def source_inventory_regressions(actual, expected):
    check_source_inventory(actual, expected)
    lifecycle = P + 'nativebridge/MpvNativeLifecycle.java'
    registration = P + 'media/MpvStreamRegistration.java'
    for group, key, mutation in (
            ('rows', lifecycle, None),
            ('rows', lifecycle, ['0' * 40, actual['lib-mpvplayer']['rows'][lifecycle][1]]),
            ('rows', lifecycle, [actual['lib-mpvplayer']['rows'][lifecycle][0], '0' * 40]),
            ('additions', registration, None),
            ('additions', registration, '0' * 40),
            ('rows', P + 'Unexpected.java', ['0' * 40, '1' * 40])):
        changed = json.loads(json.dumps(actual))
        target = changed['lib-mpvplayer'][group]
        if mutation is None:
            del target[key]
        else:
            target[key] = mutation
        try:
            check_source_inventory(changed, expected)
        except RuntimeError as exc:
            require(str(exc) == 'disc menu state: module source inventory', 'inventory negative reason')
        else:
            raise AssertionError('module source inventory accepted drift ' + key)
    print('PASS_MPV_MODULE_SOURCE_INVENTORY_CONTROLS', 6,
          'NEGATIVES_NOT_ANDROID_COMPILE', flush=True)


def require_startup_members(names):
    require(all(names.count(n) == 1 for n in STARTUP_IO_ADDED),
            'startup API exact class members')


def startup_aar_inventory(aar):
    with ZipFile(aar) as archive:
        require(archive.namelist().count('classes.jar') == 1, 'startup API classes.jar identity')
        jar = archive.read('classes.jar')
    with ZipFile(BytesIO(jar)) as archive:
        require_startup_members(archive.namelist())
        return {n: hashlib.sha256(archive.read(n)).hexdigest()
                for n in sorted(STARTUP_IO_ADDED)}


def startup_member_regressions(names):
    require_startup_members(names)
    for name in sorted(STARTUP_IO_ADDED):
        for changed in ([n for n in names if n != name], [*names, name]):
            try:
                require_startup_members(changed)
            except RuntimeError as exc:
                require(str(exc) == 'disc menu state: startup API exact class members',
                        'startup member negative reason')
            else:
                raise AssertionError('missing or duplicate startup member accepted ' + name)
    print('PASS_MPV_STARTUP_API_MEMBER_CONTROLS', 2 * len(STARTUP_IO_ADDED),
          'NEGATIVES_NO_AAR_MODIFICATION', flush=True)


def class_proof(src, folder):
    raw = fixed(src / 'migration/libass-state/verify-class-delta.py', PROOF)
    edits = (
        (b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',))",
         b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-common',), ('lib-mpvplayer',))"),
        (b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui')",
         b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui', 'lib-common', 'lib-mpvplayer')"),
    )
    for old, new in edits:
        require(raw.count(old) == 1, 'class proof enumeration')
        raw = raw.replace(old, new, 1)
    p = folder / 'class-proof.py'
    with p.open('xb') as stream:
        stream.write(raw)
    return runpy.run_path(str(p))


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    data = preflight(src)
    root = root.resolve(strict=True)
    sha = position['sha']
    reviewed = dict(prior['shas'])
    require(reviewed == {n: sha(p) for n, p in aars.items()}, 'prior AAR drift')
    fixed(root / 'LICENSE', 'd645695673349e3947e8e5ae42332d0ac3164cd7')
    fixed(root / 'LICENSE-TV-GPL-3.0.md', 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7')
    contract(src, root, env)
    menu_commands = command_project(src)
    menu_commands['contract'](src, root, env)
    motion = motion_project(src)
    motion['contract'](src, root, env)
    log_provider = log_provider_project(src)
    log_provider['contract'](src, env)
    script_owner = script_owner_project(src)
    script_owner['contract'](src, env)
    audio_completion = audio_completion_project(src)
    audio_completion['contract'](src, env)
    font_script_data = font_script_data_project(src)
    font_script_data['contract'](src, env)
    scratch = work / 'mpv-disc-menu-state-evidence'
    scratch.mkdir()
    proof = class_proof(src, scratch)
    annotations = runpy.run_path(str(src / (DIR + 'annotations.py')))
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step = producer['run_step']
    specs = motion['specs'](src, menu_commands['specs'](src, data))
    specs = log_provider['specs'](src, root, specs, project)
    specs = script_owner['specs'](src, root, specs, project)
    specs = audio_completion['specs'](src, root, specs, project)
    specs = font_script_data['specs'](src, root, specs, project)
    # Extend only four previously owned MPV classes; preserve every prior source
    # checkpoint and the independently replayed AAR family inventory.
    dovi_rows = json.loads(data['dovi-java-rows.json'])
    require({(r['path'], r['base'], r['result'], len(r['edits'])) for r in dovi_rows} == {
        (MPV + P + 'options/MpvOptions.java', '0d37e0adbb98582d994339dcb38a8a072182c061',
         'f46351c4aac6fe2e150eabee89f1185907943ede', 5),
        (MPV + P + 'nativebridge/MpvClient.java', 'ac2bc660966ef1d6d0ff9dc010c62c015b5f290c',
         'c170587e7ad48d9e08edc2e0904db7088e8bde21', 12),
        (MPV + P + 'nativebridge/MpvCommandDispatcher.java', '712936b2745035363ece080241daf4339d58a680',
         '73c2ccabef3334ebaa10f5e621cdd15c90d0d97f', 1),
        (MPV + P + 'MpvPlayer.java', '1448d36721042a480740b5ccd2533e3cc4d09078',
         '5804ee3aaceeda4b89b93cadea4ac585d9315f89', 4),
    } and len(dovi_rows) == 4, 'DV source inventory')
    updated = []
    for name, prefix, rows, additions, added in specs:
        if name == 'lib-mpvplayer':
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'DV predecessor inventory')
            for row in dovi_rows:
                require(row['path'] in merged, 'DV predecessor absent')
                old = merged[row['path']]
                require(old['result'] == row['base'], 'DV predecessor identity')
                old['checkpoints'] = list(old.get('checkpoints', [])) + [
                    [len(old['edits']), old['result']]]
                old['edits'] = old['edits'] + row['edits']
                old['result'] = row['result']
                require(blob(project(root, [old], {})[root / row['path']]) ==
                        row['result'], 'DV complete source replay')
            rows = list(merged.values())
            require(DOVI_ADDED.isdisjoint(added), 'DV class collision')
            added = added | DOVI_ADDED
        updated.append((name, prefix, rows, additions, added))
    specs = updated
    require({name for name, _, _, _, _ in specs} == {'lib-common', 'lib-mpvplayer', 'lib-ui'}
            and set().union(*(added for _, _, _, _, added in specs)) == ADDED - STARTUP_IO_ADDED,
            'menu state and command module inventory')
    # Exact public ordinary interfaces, compiled/replayed by the same existing
    # real AAR proof. No new classes or unrelated payload changes permitted.
    ordinary = json.loads(data['ordinary-api-rows.json'])
    require({r['path'] for r in ordinary} == {
        MPV + P + 'MpvLibrary.java',
        'libraries/ui/src/main/java/androidx/media3/ui/PlayerSeekView.java'},
        'ordinary API source inventory')
    specs = [(name, prefix, rows + [r for r in ordinary if r['path'].startswith(prefix)],
              additions, added) for name, prefix, rows, additions, added in specs]
    specs = startup_io_project(src)['extend_specs'](src, root, specs, project)
    require(set().union(*(added for _, _, _, _, added in specs)) == ADDED,
            'startup and ordinary stream exact class inventory')
    # Bind every row and addition to the reviewed source manifest before any
    # module is changed or compiled. The new lifecycle owner is exact, not a
    # broader row-count allowance. Complete replay still checks all checkpoints.
    inventory = module_source_inventory(specs)
    expected_inventory = json.loads(data['module-source-inventory.json'])
    print('MPV_DISC_MENU_STATE_SOURCE_INVENTORY', json.dumps(inventory, sort_keys=True), flush=True)
    source_inventory_regressions(inventory, expected_inventory)
    prepared = {name: project(root, rows, additions)
                for name, prefix, rows, additions, added in specs}
    all_changes = {}
    startup_api = None
    for name, prefix, rows, additions, added in specs:
        changes = prepared[name]
        folder = scratch / name
        folder.mkdir()
        old_sources = []
        for row in rows:
            p = root / row['path']
            saved = folder / 'original' / row['path']
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(fixed(p, row['base']))
            old_sources.append(saved)
        owners = {p.relative_to(root / prefix).as_posix().removesuffix('.java') for p in changes}
        oldowners = {row['path'][len(prefix):-5] for row in rows}
        require({p[len(prefix):-5] + '.class' for p in additions} <= added
                and added <= ADDED and len(owners) == len(rows) + len(additions), 'class scope')
        aar = aars[name]
        before = ops['archive'](aar)
        before_aar_sha = sha(aar)
        old_annotations = annotations['read_member'](aar) if name == 'lib-common' else None
        require({o + '.class' for o in oldowners} <= set(before[1][0])
                and added.isdisjoint(before[1][0]), 'class baseline')
        proof['intermediate_family'](root, aar, before[1][0], oldowners, name + '-menu-before')
        for p, raw in changes.items():
            p.write_bytes(raw)
        script, captures = proof['capture_script'](root, folder, modules=(name,))
        step('disc-menu-real-' + name, command + ['--no-build-cache', '--init-script', script,
             ':' + name + ':assembleRelease'], root, env, work / 'logs', deadline, 600)
        after = ops['archive'](aar)
        after_aar_sha = sha(aar)
        config = proof['load_capture'](captures, name, root, Path(env['ANDROID_HOME']))
        require(all(str(p) in config['sources'] for p in changes), 'actual JavaCompile sources')
        def family(jar):
            classes = proof['class_bytes'](jar)
            return {n: classes[n] for n in proof['family'](classes, owners)}
        old, new = family(before[0]), family(after[0])
        for label, files, actual in ((name + '-menu-old', old_sources, old),
                                     (name + '-menu-new', list(changes), new)):
            replay = proof['source_replay'](label, config, files, before[0], owners, folder,
                                            env, step, work / 'logs', deadline, root, name)
            require(replay == actual, 'independent exact family ' + label)
        require(set(new) == set(old) | added, 'class inventory')
        changed = {n for n in old if old[n] != new[n]}
        require({o + '.class' for o in oldowners} <= changed, 'required owner change')
        # Identify the two actual AAR snapshots and producing task; this does not
        # attribute a changed member to an unobserved internal Gradle task.
        print('DISC_MENU_AAR_DELTA_STAGE', json.dumps({
            'module': name + '-menu', 'before_stage': 'same-run-reviewed-prior',
            'after_stage': 'disc-menu-real-' + name,
            'producer_task': ':' + name + ':assembleRelease',
            'before_aar_sha256': before_aar_sha, 'after_aar_sha256': after_aar_sha,
        }, sort_keys=True), flush=True)
        # Reuse the existing bounded member report before the unchanged payload gate.
        proof['report'](name + '-menu', before, after, added, changed)
        expected_before = before[1]
        if name == 'lib-common':
            player_path = COMMON + 'androidx/media3/common/Player.java'
            expected_before = annotations['review'](
                before[1], after[1], old_annotations, annotations['read_member'](aar),
                (folder / 'original' / player_path).read_bytes(),
                (root / player_path).read_bytes())
        ops['delta'](expected_before, after[1], added, changed)
        proof['intermediate_family'](root, aar, after[1][0], owners, name + '-menu-after')
        require(all(sha(p) == reviewed[n] for n, p in aars.items() if n != name),
                'unrelated AAR drift ' + name)
        reviewed[name] = sha(aar)
        all_changes.update(changes)
        print('PASS_DISC_MENU_STATE_AND_COMMAND_ACTUAL_AAR', name, len(added), len(changed), flush=True)
        if name == 'lib-mpvplayer':
            jar = folder / 'actual-dovi-classes.jar'
            jar.write_bytes(after[0])
            api = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap', '-classpath', jar,
                                      '-s', '-p', 'androidx.media3.mpvplayer.MpvPlayer'], folder, env)
            require(re.search(r'ListenableFuture<java\.lang\.Boolean> setDolbyVisionOutputPolicy\(int\);\s*descriptor: \(I\)Lcom/google/common/util/concurrent/ListenableFuture;', api)
                    and re.search(r'java\.lang\.Integer getPendingDolbyVisionOutputPolicy\(\);\s*descriptor: \(\)Ljava/lang/Integer;', api),
                    'actual DV host API descriptor')
            print('PASS_MPV_DOVI_ACTUAL_AAR_SIGNATURES', sha(aar),
                  'NOT_DEVICE_OUTPUT_EXECUTION', flush=True)
            builder = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap', '-classpath', jar,
                                      '-s', '-p', 'androidx.media3.mpvplayer.MpvPlayerConfig$Builder'], folder, env)
            require(re.search(r'boolean setStartupScripts\(java\.util\.List<java\.io\.File>\);\s*descriptor: \(Ljava/util/List;\)Z', api)
                    and re.search(r'setDataSourceFactory\(androidx\.media3\.datasource\.DataSource\$Factory\);\s*descriptor: \(Landroidx/media3/datasource/DataSource\$Factory;\)Landroidx/media3/mpvplayer/MpvPlayerConfig\$Builder;', builder),
                    'actual startup and ordinary DataSource host API descriptor')
            # The public nested type is consumed by the real TV MpvUtil, not
            # a package/import-only check. Inspect the same AAR classes.jar.
            startup_api = startup_aar_inventory(aar)
            with ZipFile(BytesIO(after[0])) as archive:
                startup_member_regressions(archive.namelist())
            cancellation = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap',
                '-classpath', jar, '-public', '-s',
                'androidx.media3.mpvplayer.media.MpvStreamRegistration$CancellableSource'], folder, env)
            require('public interface androidx.media3.mpvplayer.media.MpvStreamRegistration$CancellableSource extends androidx.media3.datasource.DataSource' in cancellation
                    and re.search(r'public abstract void cancelRequest\(\);\s*descriptor: \(\)V', cancellation)
                    and re.search(r'void setStartupTeardownCallback\(java\.lang\.Runnable\);\s*descriptor: \(Ljava/lang/Runnable;\)V', api)
                    and re.search(r'void setMediaDataSourceFactory\(androidx\.media3\.common\.MediaItem, androidx\.media3\.datasource\.DataSource\$Factory\);\s*descriptor: \(Landroidx/media3/common/MediaItem;Landroidx/media3/datasource/DataSource\$Factory;\)V', api),
                    'actual startup cancellation and host lifecycle API descriptors')
            print('PASS_MPV_STARTUP_IO_ACTUAL_AAR_SIGNATURES', sha(aar),
                  json.dumps(startup_api, sort_keys=True), 'NOT_DEVICE_EXECUTION', flush=True)
    require(all(p.read_bytes() == raw for p, raw in all_changes.items()), 'source drift after build')
    print('PASS_MOTION_ACTUAL_AAR_CLASS_PROOF', 'NOT_DEVICE_RENDERER_EXECUTION', flush=True)
    require(startup_api is not None, 'startup API receipt absent')
    return {'shas': reviewed, 'added': ADDED, 'startup_api': startup_api}
