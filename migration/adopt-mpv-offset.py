#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""MPV logical subtitle offsets: fixed Java adoption and independent source contracts."""
import hashlib
import json
import os
from pathlib import Path
import resource
import runpy
import shutil
import subprocess
import sys
import tempfile

BASE = 'migration/mpv-offset/'
MPV = 'androidx/media3/mpvplayer/'
CORE = MPV + 'core/'
JAVA = 'libraries/mpvplayer/src/main/java/'
SOURCE = 'MpvSubtitleDelay.java'
CONTRACT = 'MpvSubtitleDelayContract.java'
NATIVE = 'native-clock-contract.c'
FILES = {SOURCE: '8b0411d8250e9d827a5254727af928af2ddab87e',
         CONTRACT: 'fab9beb06c682e240044bfbfc9a6492e17d2aaaa',
         NATIVE: '5b0d8a2dc1d8fcc8dd22649b9826d3d66f6816e9'}
PLAN = 'd74489b9e1a28710e79cce688870c8895d359019'
DECODER = '756f2030ba0441b80446eaa1e9eb2793d840f50e'
VALUE = 'd6b899ae5b2b7f09e1d22074d38d464a24514845'
EXPECTED = {
    'core/MpvPlayerInfo.java': ('a039990f68e7c53a644add57656a7061bd149f50', 'dd00d682b8a41e1f182c2a3cc1bac9ec622984b1'),
    'MpvPlayer.java': ('b96daa7af9a492798d39b450b243a3d60851c434', '3a0b6f22dc18aa6cd811cc40a1ee5c700403ff3f'),
    'nativebridge/MpvPlaybackProperties.java': ('37b514b9189cedaf8da59d1d8df6c256d61afcdb', '69439948bdc17b26be78fb9ac1a2d146f1044d20'),
    'MpvPerFileOptionsComposer.java': ('2dd0a8b92cee9676a89a63be5ee48620880a0d29', '8bd60d545cae3c010a924e917b98791ad9997ed6'),
    'core/MpvPlaybackEventHandler.java': ('a8d60cd8e59b24d761b172a301c5d155ae6d2eb3', 'f98ccc7a76d85575d06c4484d26fbeeddfe9d00e'),
    'MpvPlayerHosts.java': ('377d06d904cf1f108de1ad4a3107e06be031930c', '3e4a01dd838af9c96647e695d4f852b4419e15f8'),
}
OLD = {MPV + n.removesuffix('.java') for n in EXPECTED}
OWNERS = OLD | {CORE + 'MpvSubtitleDelay'}
ADDED = {CORE + n + '.class' for n in ('MpvSubtitleDelay', 'MpvSubtitleDelay$Writer')}
MARKER = 'PASS_MPV_SUBTITLE_DELAY_CONTRACT 25'
CLOCK_MARKER = 'PASS_FIXED_MPV_CLOCK_EXCERPTS 26 NOT_LIBMPV'
CLASS = CORE.replace('/', '.') + CONTRACT.removesuffix('.java')
JAVA_MUTANTS = (
    ('swap_secondary', 'offsets.secondaryMs / 1000.0', 'offsets.primaryMs / 1000.0', 'independent runtime property mapping'),
    ('wrong_property', '"secondary-sub-delay"', '"sub-delay"', 'both zeros explicitly written'),
    ('wrong_units', 'offsets.primaryMs / 1000.0', 'offsets.primaryMs / 100.0', 'independent runtime property mapping'),
    ('reset_secondary', 'offsetMs, requested.secondaryMs', 'offsetMs, 0', 'legacy primary must retain secondary'),
    ('shared_state', 'private SubtitleOffsets requested', 'private static SubtitleOffsets requested', 'separate player has no inherited values'),
)
C_MUTANTS = (
    ('clock_same_slot', 'opts->sub_delay[sub->order]', 'opts->sub_delay[0]', 2, 'fabs(got - expected)'),
    ('clock_sign', 'pts * sub->play_dir - delay', 'pts * sub->play_dir + delay', 1, 'fabs(got - expected)'),
    ('track_id_guess', 'mpctx->current_track[n][STREAM_SUB] == track', 'mpctx->current_track[n][STREAM_SUB]->id == track->id', 1, 'got == expected'),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV subtitle offsets: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed source ' + path)
    return p


def files(src):
    return {name: fixed(src, BASE + name, oid) for name, oid in FILES.items()}


def plan(src):
    q = json.loads(fixed(src, BASE + 'port.json', PLAN).read_bytes())
    require(q['schema'] == 1 and q['repository'] == 'FongMi/media'
            and q['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and len(q['files']) == len(EXPECTED), 'plan identity')
    require({row['path']: (row['base'], row['result']) for row in q['files']} ==
            {JAVA + MPV + n: pair for n, pair in EXPECTED.items()}, 'exact port scope')
    return q['files']


def preflight(src):
    files(src)
    rows = plan(src)
    fixed(src, 'migration/adopt-mpv-decoder.py', DECODER)
    fixed(src, 'migration/iso-subtitle/SubtitleOffsets.java', VALUE)
    host = 'app/src/main/java/com/fongmi/android/tv/'
    checks = (
        ('player/mpv/MpvPlayerEngine.java', 'cdd833c714e878850c2a192d1fe426c3f0b5a532',
         ('return player.getSubtitleOffsets();', 'player.setSubtitleOffsets(offsets);', 'player.setMediaItem(item, startPositionMs);')),
        ('player/PlayerManager.java', '6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa',
         ('manager.getSubtitleOffsets()', 'manager.setSubtitleOffsets(subtitleOffsets)', 'engine.setSubtitleOffsets(offsets)')),
        ('ui/dialog/SubtitleOffsetPanel.java', '6133125e4e4f991c7beedae40f06d296b8589088',
         ('SubtitleOffsetUtil.shift(previous, deltaMs, primary || linked, !primary || linked)', 'player.setSubtitleOffsets(next)')),
        ('utils/SubtitleOffsetUtil.java', 'f13f39d021cfdd56f9c576b65c5b032316858c6d', ('MAX_OFFSET_MS = 300_000',)),
    )
    for path, oid, anchors in checks:
        raw = fixed(src, host + path, oid).read_text(encoding='utf-8')
        require(all(anchor in raw for anchor in anchors), 'fixed TV consumer ' + path)
    print('PASS_MPV_OFFSET_FIXED_TV_CONSUMERS_NOT_HOST_JAVAC', len(checks), flush=True)
    return rows


def java_contract(src, scratch, java_home, env, step, jars=()):
    source = files(src)
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    home = Path(java_home).resolve()
    classes = scratch / 'classes'
    classes.mkdir()
    command = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
               '-Xlint:all,-options', '-Werror', '-d', classes]
    if jars:
        command += ['-classpath', os.pathsep.join(map(str, jars))]
    else:
        command += [fixed(src, 'migration/iso-subtitle/SubtitleOffsets.java', VALUE), source[SOURCE]]
    step('mpv-offset-contract-javac', command + [source[CONTRACT]], scratch, clean)
    result = step('mpv-offset-contract-jvm', [home / 'bin/java', '-ea', '-cp',
        os.pathsep.join(map(str, (classes, *jars))), CLASS], scratch, clean)
    require(result.splitlines().count(MARKER) == 1, 'actual Java contract marker')


def native_contract(src, scratch, env, step):
    source = files(src)[NATIVE]
    cc = shutil.which('cc', path=env.get('PATH'))
    require(cc is not None, 'C compiler missing')
    target = scratch / 'clock-probe'
    step('mpv-offset-clock-cc', [cc, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', source, '-lm', '-o', target], scratch, env)
    raw = step('mpv-offset-clock-excerpts', [target], scratch, env)
    require(raw.splitlines().count(CLOCK_MARKER) == 1, 'actual source excerpt marker')


def local(src):
    source = files(src)
    plan(src)
    javac = shutil.which('javac')
    cc = shutil.which('cc')
    require(javac and cc, 'local JDK or C compiler missing')
    home = Path(javac).resolve().parent.parent
    clean = dict(os.environ, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    def run(cmd, cwd):
        return subprocess.run(list(map(str, cmd)), cwd=cwd, env=clean, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    def step(label, cmd, cwd, env):
        result = run(cmd, cwd)
        require(result.returncode == 0, label + ': ' + result.stdout)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='mpv-offset-local-') as temp:
        scratch = Path(temp).resolve()
        java_contract(src, scratch, home, clean, step)
        native_contract(src, scratch, clean, step)
        original = source[SOURCE].read_text(encoding='utf-8')
        for name, old, new, assertion in JAVA_MUTANTS:
            require(original.count(old) == 1, 'mutant anchor ' + name)
            case = scratch / name
            case.mkdir()
            candidate = case / SOURCE
            candidate.write_text(original.replace(old, new), encoding='utf-8')
            classes = case / 'classes'
            classes.mkdir()
            step(name + '-compile', [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
                 '-Xlint:all,-options', '-Werror', '-d', classes, candidate,
                 fixed(src, 'migration/iso-subtitle/SubtitleOffsets.java', VALUE), source[CONTRACT]], case, clean)
            result = run([home / 'bin/java', '-ea', '-cp', classes, CLASS], case)
            require(result.returncode == 1 and 'AssertionError: ' + assertion in result.stdout,
                    'negative control ' + name)
            print('PASS_REJECTED_JAVA_MUTANT', name, next(line for line in result.stdout.splitlines()
                  if 'AssertionError:' in line), flush=True)
        original = source[NATIVE].read_text(encoding='utf-8')
        for name, old, new, count, assertion in C_MUTANTS:
            require(original.count(old) == count, 'mutant anchor ' + name)
            case = scratch / name
            case.mkdir()
            candidate = case / NATIVE
            candidate.write_text(original.replace(old, new), encoding='utf-8')
            binary = case / 'probe'
            step(name + '-compile', [cc, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', candidate,
                 '-lm', '-o', binary], case, clean)
            result = run([binary], case)
            require(result.returncode == -6 and 'Assertion' in result.stdout and assertion in result.stdout,
                    'negative control ' + name)
            print('PASS_REJECTED_C_MUTANT', name, 'SIGABRT', assertion, flush=True)
        print('PASS_MPV_OFFSET_NEGATIVE_CONTROLS', len(JAVA_MUTANTS) + len(C_MUTANTS), flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    rows = preflight(src)
    source = files(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run decoder AAR drift')
    fixed(root, 'libraries/common/src/main/java/androidx/media3/common/text/SubtitleOffsets.java', VALUE)
    for name, oid in {
        'nativebridge/MpvClient.java': '892e3f497adc4169f34ecaa303a7212506df3ac4',
        'nativebridge/MpvPropertyAccessor.java': 'b5e528cedb0eacb1b9174a1db8ec15a8c5c4990d',
        'nativebridge/MpvCommandDispatcher.java': 'bbf8ce63239fa91a88656e633ba2ada63968953a',
        'nativebridge/MpvNativeLifecycle.java': '599a1ee73885c15d4186502b4f4b2bc4238607cf',
        'nativebridge/MpvEventAdapter.java': '3fc334d033a6b100e18aa7d92d5736a6f89cc8f9',
        'nativebridge/MpvNativeSessionRegistry.java': '08debbff3abfeb70178c9dd14c9d76f5848e3d7f',
        'media/MpvMediaLoader.java': '12d67d6d3fd3bb12161450dfc176de5465c0a312',
        'options/MpvPerFileOptions.java': '7cdfb5c255177827926a8c864b41fc4f1bce1c54',
        'util/MpvUtil.java': '88fa59beea9bdff9a088fd0fa22ee300f339b5f2',
    }.items():
        fixed(root, JAVA + MPV + name, oid)
    decoder = runpy.run_path(str(fixed(src, 'migration/adopt-mpv-decoder.py', DECODER)))
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-mpvplayer']
    before = ops['archive'](aar)
    require(ADDED.isdisjoint(before[1][0]) and {n + '.class' for n in OLD} <= set(before[1][0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}
    scratch = work / 'mpv-offset-evidence'
    scratch.mkdir()
    proof = decoder['proof_for_mpv'](src, scratch)
    proof['intermediate_family'](root, aar, before[1][0], OLD, 'mpv-offset-before')
    original = scratch / 'original'
    original.mkdir()
    old_sources, new_sources, writes = [], [], {}
    for row in rows:
        target = fixed(root, row['path'], row['base'])
        raw = target.read_bytes()
        data = decoder['project'](raw, row['edits'])
        require(blob(data) == row['result'] and b'Apache License, Version 2.0' in data, 'projected source identity')
        saved = original / target.name
        saved.write_bytes(raw)
        old_sources.append(saved)
        writes[target] = data
        new_sources.append(target)
    target = root / (JAVA + CORE + SOURCE)
    require(not target.exists() and target.parent.resolve() == target.parent, 'source collision')
    for path, data in writes.items():
        path.write_bytes(data)
    with target.open('xb') as stream:
        stream.write(source[SOURCE].read_bytes())
    new_sources.append(target)
    script, capture = proof['capture_script'](root, scratch, modules=('lib-mpvplayer',))
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step = producer['run_step']
    step('mpv-offset-real-aar-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-mpvplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](capture, 'lib-mpvplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in new_sources), 'actual Javac inputs')
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}
    replay_old = proof['source_replay']('mpv-offset-original', config, old_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    replay_new = proof['source_replay']('mpv-offset-projected', config, new_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    require(replay_old == family(before[0]) and replay_new == family(after[0]), 'independent exact family bytes')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old), 'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    for owner in OLD:
        require(proof['family'](changed, {owner}), 'projected class did not change ' + owner)
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'mpv-offset-after')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}, 'other AAR drift')
    jars = []
    for name in ('lib-common', 'lib-mpvplayer'):
        jar = scratch / (name + '.jar')
        jar.write_bytes(ops['archive'](aars[name])[0])
        jars.append(jar)
    def local_step(label, cmd, cwd, clean):
        step(label, cmd, cwd, clean, work / 'logs', deadline, 90)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    shas = {n: sha(p) for n, p in aars.items()}
    java_contract(src, scratch, env['JAVA_HOME'], env, local_step, jars=tuple(jars))
    native_contract(src, scratch, env, local_step)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during contracts')
    for row in rows:
        fixed(root, row['path'], row['result'])
    print('PASS_MPV_OFFSET_REAL_AAR_EXACT_JAVAC_AND_SOURCE_CONTRACTS', json.dumps(sorted(changed)),
          '25 26 NOT_PRODUCT_NATIVE_OR_DEVICE', flush=True)
    return {'shas': shas, 'added': ADDED}


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local', 'usage: adopt-mpv-offset.py --local <source-root>')
    local(Path(sys.argv[2]).resolve())
