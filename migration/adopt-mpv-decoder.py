#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fixed TV MPV video decoder API and real same-run Media3 consumer port."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

BASE = 'migration/mpv-decoder/'
PLAN = '60ef9202b15db5574ce8fecefec00dbe0d9f17b0'
PROOF = '88d9a7378ef3b3e5a5f068fa94132267c60d5e58'
MPV_PROOF = '1feddf2f7d23e7d0bb4c1d8b9c5a3db6dfc2b15f'
COMMON = 'androidx/media3/common/'
MPV = 'androidx/media3/mpvplayer/'
TARGETS = {
    'DecoderMode.java': ('libraries/common/src/main/java/' + COMMON,
                         '3422b3d57144be00e2d592ebbe99d046d861198f'),
    'MpvDecoderMode.java': ('libraries/mpvplayer/src/main/java/' + MPV,
                            'c976e10d67166747a72d672fa833334fe2208acf'),
}
TEST = 'MpvDecoderModeTest.java'
TEST_BLOB = 'a6eb1e4ecaf6bb94c4ea4809a9a92d74cb3d3f98'
COMMON_ADDED = {COMMON + 'DecoderMode.class'}
MPV_ADDED = {MPV + 'MpvDecoderMode.class', MPV + 'MpvDecoderMode$OptionWriter.class'}
OWNERS = {MPV + n for n in ('MpvPlayer', 'MpvPlayerHosts', 'options/MpvOptions', 'MpvDecoderMode')}
MARKER = 'PASS_MPV_DECODER_MODE_JVM 40 POLICY_ONLY_NOT_NATIVE_OR_HOST'
EXPECTED = (
    ('MpvPlayer.java', '773b1560def27c628974a498dab3de6e8cc1e58f', 'b96daa7af9a492798d39b450b243a3d60851c434', 7),
    ('options/MpvOptions.java', 'b112109dbfb8e1b0e7ea2add787890316b9cf49b', '64ce3001dd1dbd95647c4fb28e8d0e9e9c54f72e', 6),
    ('MpvPlayerHosts.java', 'e7c584bff2e92e62c46801bd67ad21f5dce6609e', '377d06d904cf1f108de1ad4a3107e06be031930c', 1),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV decoder adoption: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid,
            'fixed source drift ' + path)
    return p


def project(raw, edits):
    for old, new in edits:
        old, new = old.encode('utf-8'), new.encode('utf-8')
        require(old and raw.count(old) == 1, 'nonunique exact source anchor')
        raw = raw.replace(old, new, 1)
    return raw


def source_preflight(src):
    files = [fixed(src, BASE + name, oid) for name, (_, oid) in TARGETS.items()]
    files.append(fixed(src, BASE + TEST, TEST_BLOB))
    plan = json.loads(fixed(src, BASE + 'port.json', PLAN).read_bytes())
    require(plan['schema'] == 1 and plan['repository'] == 'FongMi/media'
            and plan['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and len(plan['files']) == len(EXPECTED), 'port plan identity')
    for row, (name, base, result, count) in zip(plan['files'], EXPECTED):
        require(row['path'] == 'libraries/mpvplayer/src/main/java/' + MPV + name
                and row['base'] == base and row['result'] == result and len(row['edits']) == count,
                'exact MPV source projection identity')
    return files, plan['files']


def preflight(src):
    _, rows = source_preflight(src)
    host = 'app/src/main/java/com/fongmi/android/tv/'
    checks = (
        ('setting/PlayerSetting.java', 'd1baff7bba540fd1a2bc24377771f789c0375699',
         ('mode.name()', 'DecoderMode.values()', 'mode != DecoderMode.SOFTWARE')),
        ('ui/dialog/DecoderSettingPanel.java', '85493815739b5515a722daede18935f1045e1b1b',
         ('player.getSupportedDecoderModes(trackType)', 'player.setDecoderMode(trackType, mode)')),
        ('player/mpv/MpvUtil.java', '23a5812369a20c978b4cd7015af31c0cbb6a16f1',
         ('MpvDecoderMode.fromCommonDecoderMode(', '.setVideoDecoderMode(mode)',
          'options.add("hwdec-software-fallback")')),
        ('player/mpv/MpvPlayerEngine.java', 'cdd833c714e878850c2a192d1fe426c3f0b5a532',
         ('List.of(DecoderMode.AUTO, DecoderMode.HARDWARE, DecoderMode.FFMPEG)',
          'player.getVideoDecoderMode().toCommonDecoderMode()',
          'player.setVideoDecoderMode(MpvDecoderMode.fromCommonDecoderMode(mode))')),
        ('player/PlayerManager.java', '6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa',
         ('engine.setDecoderMode(trackType, mode)', 'PlayerSetting.putDecoderMode(getEngine(), trackType, mode)')),
    )
    for path, oid, anchors in checks:
        data = fixed(src, host + path, oid).read_text(encoding='utf-8')
        require(all(anchor in data for anchor in anchors), 'fixed TV decoder consumer drift ' + path)
    fixed(src, 'migration/libass-state/verify-class-delta.py', PROOF)
    print('PASS_MPV_DECODER_FIXED_TV_CONSUMERS_NOT_HOST_JAVAC', len(checks), flush=True)
    return rows


def proof_for_mpv(src, scratch):
    # Reuse the exact previous compiler evidence implementation; only extend
    # its module allowlist for this separate invocation. Original code/pins stay.
    raw = fixed(src, 'migration/libass-state/verify-class-delta.py', PROOF).read_bytes()
    raw = project(raw, (
        ("modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',))",
         "modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-mpvplayer',))"),
        ("module in ('lib-exoplayer', 'lib-extractor', 'lib-ui')",
         "module in ('lib-exoplayer', 'lib-extractor', 'lib-ui', 'lib-mpvplayer')"),
    ))
    require(blob(raw) == MPV_PROOF, 'compiler evidence projection drift')
    p = scratch / 'verify-mpv-javac.py'
    with p.open('xb') as stream:
        stream.write(raw)
    return runpy.run_path(str(p))


def run_tests(src, scratch, java_home, env, step, jars=()):
    files, _ = source_preflight(src)
    java_home = Path(java_home).resolve()
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    classes = scratch / 'test-classes'
    classes.mkdir()
    test_class = MPV + TEST[:-5] + '.class'
    command = [java_home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
               '-Xlint:all,-options', '-Werror', '-d', classes]
    if jars:
        command += ['-classpath', os.pathsep.join(map(str, jars))]
        files = files[-1:]
    step('mpv-decoder-policy-compile', command + files, scratch, clean)
    expected = {test_class} if jars else {test_class} | COMMON_ADDED | MPV_ADDED
    require({p.relative_to(classes).as_posix() for p in classes.rglob('*.class')} == expected,
            'policy compiler class inventory drift')
    log = step('mpv-decoder-policy-jvm', [java_home / 'bin/java', '-ea', '-cp',
        os.pathsep.join(map(str, (classes, *jars))), 'androidx.media3.mpvplayer.MpvDecoderModeTest'],
        scratch, clean)
    require(log.splitlines().count(MARKER) == 1, 'actual policy test marker absent')


def local(src):
    javac = shutil.which('javac')
    require(javac is not None, 'JDK missing')
    def step(label, cmd, cwd, env):
        p = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(p.stdout, end='', flush=True)
        return p.stdout
    with tempfile.TemporaryDirectory(prefix='mpv-decoder-local-') as tmp:
        run_tests(src, Path(tmp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    rows = preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'prior AAR identity drift')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    names = ('lib-common', 'lib-mpvplayer')
    before = {n: ops['archive'](aars[n]) for n in names}
    others = {n: sha(p) for n, p in aars.items() if n not in names}
    scratch = work / 'mpv-decoder-evidence'
    scratch.mkdir()
    proof = proof_for_mpv(src, scratch)
    proof['intermediate_family'](root, aars['lib-mpvplayer'], before['lib-mpvplayer'][1][0],
                                 OWNERS - {MPV + 'MpvDecoderMode'}, 'mpv-decoder-before')
    original = scratch / 'original'
    original.mkdir()
    old_sources, new_sources = [], []
    for row in rows:
        target = fixed(root, row['path'], row['base'])
        raw = target.read_bytes()
        saved = original / target.name
        saved.write_bytes(raw)
        old_sources.append(saved)
        data = project(raw, row['edits'])
        require(blob(data) == row['result'] and b'Apache License, Version 2.0' in data,
                'fixed projected MPV source drift')
        target.write_bytes(data)
        new_sources.append(target)
    for name, (directory, oid) in TARGETS.items():
        path = root / directory / name
        with path.open('xb') as stream:
            stream.write(fixed(src, BASE + name, oid).read_bytes())
        if name == 'MpvDecoderMode.java':
            new_sources.append(path)
    script, capture = proof['capture_script'](root, scratch, modules=('lib-mpvplayer',))
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('mpv-decoder-real-aar-assemble', command + ['--no-build-cache',
        '--init-script', script, ':lib-common:assembleRelease', ':lib-mpvplayer:assembleRelease'],
        root, env, work / 'logs', deadline, 600)
    after = {n: ops['archive'](aars[n]) for n in names}
    ops['delta'](before['lib-common'][1], after['lib-common'][1], COMMON_ADDED, set())
    config = proof['load_capture'](capture, 'lib-mpvplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in new_sources), 'actual Javac source closure drift')
    old_jar, new_jar = before['lib-mpvplayer'][0], after['lib-mpvplayer'][0]
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}
    actual_old, actual_new = family(old_jar), family(new_jar)
    replay_old = proof['source_replay']('mpv-decoder-original', config, old_sources, old_jar,
        OWNERS, scratch, env, producer['run_step'], work / 'logs', deadline, root, 'lib-mpvplayer')
    replay_new = proof['source_replay']('mpv-decoder-projected', config, new_sources, old_jar,
        OWNERS, scratch, env, producer['run_step'], work / 'logs', deadline, root, 'lib-mpvplayer')
    require(actual_old == replay_old and actual_new == replay_new,
            'independent Javac family byte mismatch')
    require(set(replay_new) == set(replay_old) | MPV_ADDED and not set(replay_old) & MPV_ADDED,
            'fixed MPV family inventory drift')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    for owner in OWNERS - {MPV + 'MpvDecoderMode'}:
        require(proof['family'](changed, {owner}), 'real projected class did not change ' + owner)
    ops['delta'](before['lib-mpvplayer'][1], after['lib-mpvplayer'][1], MPV_ADDED, changed)
    proof['intermediate_family'](root, aars['lib-mpvplayer'], after['lib-mpvplayer'][1][0],
                                 OWNERS, 'mpv-decoder-after')
    require(others == {n: sha(p) for n, p in aars.items() if n not in names}, 'unrelated AAR drift')
    jars = []
    for n in names:
        jar = scratch / (n + '.jar')
        jar.write_bytes(after[n][0])
        jars.append(jar)
    def step(label, cmd, cwd, clean):
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 60)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    shas = {n: sha(p) for n, p in aars.items()}
    run_tests(src, scratch, env['JAVA_HOME'], env, step, jars=tuple(jars))
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR changed during policy tests')
    for row in rows:
        fixed(root, row['path'], row['result'])
    print('PASS_MPV_DECODER_REAL_AAR_EXACT_JAVAC_AND_POLICY', json.dumps(sorted(changed)),
          '40 NOT_NATIVE_OR_HOST_COMPILE', flush=True)
    return {'shas': shas, 'added': COMMON_ADDED | MPV_ADDED}


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-mpv-decoder.py --local <candidate-source-root>')
    local(Path(sys.argv[2]).resolve())
