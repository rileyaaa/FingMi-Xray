#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Share the existing ISO source decision with the fixed TV host, not menu emulation."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import xml.etree.ElementTree as ET

BASE = 'migration/iso-disc-preparation/'
EXO = 'androidx/media3/exoplayer/'
PACKAGE = EXO + 'source/iso/'
JAVA = 'libraries/exoplayer/src/main/java/'
TARGET = JAVA + EXO + 'source/DefaultMediaSourceFactory.java'
SOURCE = 'IsoDiscPreparation.java'
CONTRACT = 'IsoDiscPreparationContract.java'
TEST = 'IsoDiscPreparationTest.java'
SOURCES = {
    SOURCE: 'ac036d0026df065ab343161fd1cda8c9fc70f94a',
    CONTRACT: '40b879f6ec2efd4a23ccc993c293bb0d8710882e',
    TEST: '88aa9a4950a68b58a1ce01fe4f185692d46c66a1',
    'FixedFileTypes.java': '559978ad7b533c2a1ecdddd935daa9006f89e38d',
    'local-contract.py': 'f2f369ede3301f06d19ef4e7557d7f77ae41bddc',
}
PLAN = 'd7efbd81a9e3b7756e504e729da0e083c09395d1'
ROUTE = 'e18b3ab72d6e81c01bbc874a9c3e31a7780cb295'
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'
AGENT = '7d33c31b19ea5c614c8e97c1a1089ed292ca118b'
ISO_SOURCE = JAVA + EXO + 'source/iso/IsoMediaSource.java'
ISO_BASE = '668bcc477ef51a5a5cf746ff277f52b02c7a9446'
ISO_RESULT = '858082f61d0fc8497fceee3bdbcf5841dc7a953a'
PLAYBACK_PROJECT = '651dd5c652815327d467aac977c3f6443845a128'
OLD = {EXO + 'source/DefaultMediaSourceFactory', EXO + 'source/iso/IsoMediaSource'}
OWNERS = OLD | {PACKAGE + 'IsoDiscPreparation', EXO + 'source/iso/IsoEditionOwnership',
                EXO + 'source/iso/IsoEditionTimeline'}
ADDED = {PACKAGE + 'IsoDiscPreparation.class'} | {
    EXO + 'source/iso/' + name + '.class'
    for name in ('IsoEditionOwnership', 'IsoEditionOwnership$Child',
                 'IsoEditionOwnership$Uid', 'IsoEditionTimeline')}
TEST_CLASS = PACKAGE.replace('/', '.') + TEST.removesuffix('.java')
CASES = {'androidUriAndMediaItemRouteContract', 'actualFactoryUsesSameIsoRouteWithoutOpeningMedia'}
# The original TV sources are immutable staging inputs. Relocate only these
# two consumers on the owned host copy, after all other reviewed overlays.
HOST_IMPORTS = {
    'app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerEngine.java': (
        '968e64bc90344a0053b2b1783ac5d42d5ac06489', '591539b00eec1f5a5eaf58b51e0ad14552ed3857'),
    'app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java': (
        '6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa', '8438623589ce64f6eca9589d9f5947c274d1a2c8'),
}
OLD_IMPORT = b'import androidx.media3.exoplayer.iso.IsoDiscPreparation;'
NEW_IMPORT = b'import androidx.media3.exoplayer.source.iso.IsoDiscPreparation;'
HOST_CLASS = PACKAGE + 'IsoDiscPreparation.class'


def require(ok, why):
    if not ok:
        raise RuntimeError('ISO disc preparation: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed source ' + path)
    return p


def files(src):
    return {name: fixed(src, BASE + name, oid) for name, oid in SOURCES.items()}


def plan(src):
    q = json.loads(fixed(src, BASE + 'port.json', PLAN).read_bytes())
    require(q['schema'] == 1 and q['repository'] == 'FongMi/media'
            and q['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and q['prior'] == 'f0339119edd7b8343c939e97aeff459de99ffea6'
            and len(q['files']) == 1, 'plan identity')
    row = q['files'][0]
    require(row['path'] == TARGET and row['base'] == 'ae361cb342674a1d0baf7ee54384829dadb435a1'
            and row['result'] == '9bd89da5464d19285b8d9c2e370c37f95a064a88'
            and len(row['edits']) == 3, 'exact factory projection')
    return q['files']


def playback_project(src):
    return runpy.run_path(str(fixed(src, 'migration/iso-motion-playback/project.py', PLAYBACK_PROJECT)))


def apply_playback_host(src, root):
    playback_project(src)['apply_host'](src, root)


def host_references(root):
    # The original class name is not an alias for the relocated product class.
    # Find all relevant references, including fully qualified uses and rules.
    found = {}
    for folder in ('app/src', 'catvod/src'):
        directory = root / folder
        require(directory.is_dir() and directory.resolve() == directory, 'host source root ' + folder)
        for path in directory.rglob('*'):
            if path.is_file() and path.suffix in ('.java', '.kt', '.xml', '.pro', '.gradle', '.kts'):
                require(path.resolve() == path, 'linked host source')
                count = path.read_bytes().count(b'IsoDiscPreparation')
                if count:
                    found[path.relative_to(root).as_posix()] = count
    rules = root / 'app/proguard-rules.pro'
    if rules.is_file():
        require(b'IsoDiscPreparation' not in rules.read_bytes(), 'unreviewed rule reference')
    require(found == {path: 3 for path in HOST_IMPORTS}, 'unexpected host ISO references ' + repr(found))


def host_import_writes(src):
    host_references(src)
    writes = {}
    for path, (base, result) in HOST_IMPORTS.items():
        raw = fixed(src, path, base).read_bytes()
        require(raw.count(OLD_IMPORT) == 1 and NEW_IMPORT not in raw, 'original ISO import ' + path)
        revised = raw.replace(OLD_IMPORT, NEW_IMPORT, 1)
        require(blob(revised) == result, 'exact relocated host import ' + path)
        writes[path] = revised
    return writes


def apply_host_imports(src, root):
    require(root != src and root.resolve() == root, 'host relocation requires owned copy')
    writes = host_import_writes(src)
    host_references(root)
    for path, (base, _) in HOST_IMPORTS.items():
        fixed(root, path, base)
    for path, raw in writes.items():
        (root / path).write_bytes(raw)
        fixed(root, path, HOST_IMPORTS[path][1])
    host_references(root)
    print('PASS_ISO_DISC_PREPARATION_HOST_IMPORT_PROJECTION', len(writes),
          'EXACT_SOURCE_NOT_APP_JAVAC', flush=True)


def local_route(src):
    runpy.run_path(str(files(src)['local-contract.py']))['run'](src / BASE)


def preflight(src):
    playback_project(src)['preflight'](src)
    files(src)
    rows = plan(src)
    fixed(src, 'migration/adopt-libass-route.py', ROUTE)
    host_import_writes(src)
    host = 'app/src/main/java/com/fongmi/android/tv/player/'
    engine = fixed(src, host + 'exo/ExoPlayerEngine.java',
        '968e64bc90344a0053b2b1783ac5d42d5ac06489').read_text(encoding='utf-8')
    manager = fixed(src, host + 'PlayerManager.java',
        '6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa').read_text(encoding='utf-8')
    require('endingSource = IsoDiscPreparation.isIso(item) ? null : new EndTrimMediaSource(' in engine
            and 'if (IsoDiscPreparation.isIso(item)) return false;' in engine
            and '!IsoDiscPreparation.isIso(MediaItemFactory.from(spec))' in manager
            and 'IsoDiscPreparation.isIso(MediaItemFactory.from(manager.spec))' in manager,
            'fixed host preload/trim/edition consumers')
    print('PASS_ISO_DISC_PREPARATION_FIXED_HOST_CONSUMERS_NOT_JAVAC', flush=True)
    return rows


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    rows = preflight(src)
    source = files(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run previous AAR drift')
    for name, oid in {
        'FileTypes.java': 'f32a90de4d042624c14dcc6d3b4bcb6f4da7b4eb',
        'MimeTypes.java': 'af883407b0cf80224bad58d831ec89cfc88b3275',
        'C.java': '4750bd5c042b0093155ae1793f703ac7401f0e52',
        'MediaItem.java': '8404c1cc968d432bb070c4a95e5f7cd570dcbdb7',
    }.items():
        fixed(root, 'libraries/common/src/main/java/androidx/media3/common/' + name, oid)
    fixed(root, ISO_SOURCE, ISO_BASE)
    playback = playback_project(src)
    playback['contract'](src, env['JAVA_HOME'])
    iso_row, additions = playback['exo_inputs'](src)
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    writes = route['project'](root, [*rows, iso_row])
    require(set(writes) == {root / TARGET, root / ISO_SOURCE}, 'exact factory and ISO source scope')
    additions[JAVA + PACKAGE + SOURCE] = source[SOURCE].read_bytes()
    require(len(additions) == 3, 'exact ISO source addition scope')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-exoplayer']
    before = ops['archive'](aar)
    require(ADDED.isdisjoint(before[1][0]) and {n + '.class' for n in OLD} <= set(before[1][0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    scratch = work / 'iso-disc-preparation-evidence'
    scratch.mkdir()
    proof = runpy.run_path(str(fixed(src, 'migration/libass-state/single-exo-proof.py',
        '55488fccd248290f06bf74e7ec96c6d039160959')))['load'](src, scratch)
    proof['intermediate_family'](root, aar, before[1][0], OLD, 'iso-disc-preparation-before')
    saved = []
    for target in writes:
        p = scratch / 'original' / target.relative_to(root)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(target.read_bytes())
        saved.append(p)
    new_sources = dict(writes)
    for name, raw in additions.items():
        addition = root / name
        addition.parent.mkdir(parents=True, exist_ok=True)
        require(addition.parent.resolve() == addition.parent and not addition.exists()
                and not addition.is_symlink(), 'new source collision')
        new_sources[addition] = raw
    for p, raw in new_sources.items():
        p.write_bytes(raw)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script, captures = proof['capture_script'](root, scratch, modules=('lib-exoplayer',))
    step = producer['run_step']
    step('iso-disc-preparation-real-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-exoplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in new_sources), 'actual exoplayer Javac inputs')
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}
    replay_old = proof['source_replay']('iso-disc-preparation-original', config, saved, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-exoplayer')
    replay_new = proof['source_replay']('iso-disc-preparation-projected', config, list(new_sources), before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-exoplayer')
    require(replay_old == family(before[0]) and replay_new == family(after[0]), 'exact class family replay')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old), 'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require({n + '.class' for n in OLD} <= changed, 'actual factory and ISO source byte changes')
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'iso-disc-preparation-after')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'other AAR drift')
    fixed(root, TARGET, rows[0]['result'])
    fixed(root, JAVA + PACKAGE + SOURCE, SOURCES[SOURCE])
    fixed(root, ISO_SOURCE, ISO_RESULT)
    require(all(p.read_bytes() == raw for p, raw in new_sources.items()), 'ISO ownership source drift')
    shas = {n: sha(p) for n, p in aars.items()}
    print('PASS_ISO_DISC_PREPARATION_AND_OWNERSHIP_REAL_AAR_EXACT_REPLAY', json.dumps(sorted(changed)),
          'NOT_ANDROID_TEST_OR_DISC_NAVIGATION', flush=True)
    return {'shas': shas, 'added': ADDED}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before JUnit')
    source = files(src)
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in
            (module / 'build.gradle.kts').read_text(encoding='utf-8'), 'fixed release test model missing')
    # Neither test-only Android boundaries nor the FileTypes excerpt enter this real module.
    for name in (CONTRACT, TEST):
        target = module / 'src/test/java' / PACKAGE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(source[name].read_bytes())
    label = 'iso-disc-preparation-real-android-junit'
    agent['run_test_step'](producer, label,
        position['font_helper'](src)['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    log = work / 'logs' / (label + '.log')
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'missing/ambiguous ISO route JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows), 'actual ISO route JUnit failure')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during JUnit')
    print('PASS_ISO_DISC_PREPARATION_REAL_ANDROID_FACTORY_JUNIT', len(rows),
          'ROUTING_ONLY_NO_DISC_IO_NATIVE_MENU_OR_DEVICE', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local', 'usage: adopt-iso-disc-preparation.py --local <source-root>')
    src = Path(sys.argv[2]).resolve()
    files(src)
    plan(src)
    runpy.run_path(str(fixed(src, BASE + 'local-contract.py', SOURCES['local-contract.py'])))['run'](src / BASE)
