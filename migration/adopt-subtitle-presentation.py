#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Post-route Exo offset adoption and bounded native frame presentation foundation."""
import hashlib
import json
import os
import re
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = 'migration/subtitle-presentation/'
EXO = 'androidx/media3/exoplayer/'
ASS = EXO + 'libass/'
JAVA = 'libraries/exoplayer/src/main/java/'
SOURCES = {
    'SubtitleOffsetDispatch.java': '7d13b3a0400f2479c889ff7016a2696be9fdfbb6',
    'OffsetContract.java': 'e79ba69e5fa90a14a3f774c95bb6f97a6bacd399',
    'LibassFramePresenter.java': 'a8078a9eb197952d031a6a569a21fb358f0359fa',
    'FrameContract.java': 'da8c29a58e0bc367ce944d0e981bbbdd1d37eee4',
    'SubtitleOffsetDispatchTest.java': 'da6227073c01750723ceb061882035d140cdb998',
}
PLAN = '63347b1e39ed2edeb8b1e067d42a79f37f0b07e5'
ROUTE = 'e18b3ab72d6e81c01bbc874a9c3e31a7780cb295'
RENDER = 'c89f5b9ecb90b6f96926ac20322c2aaf826fc8c2'
CUE_PHASES = 'da705696f8b1f18d959ef92e37e64171e141d61c'
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'
AGENT = '7d33c31b19ea5c614c8e97c1a1089ed292ca118b'
ADDED = {EXO + 'SubtitleOffsetDispatch.class', EXO + 'SubtitleOffsetDispatch$Sink.class',
         ASS + 'LibassFramePresenter.class', ASS + 'LibassFramePresenter$Raster.class'}
REPLACED = {EXO + n + '.class' for n in ('ExoPlayer', 'ExoPlayerImpl', 'ExoPlayerImplInternal', 'SimpleExoPlayer')}
TEST = EXO.replace('/', '.') + 'SubtitleOffsetDispatchTest'
CASES = {'actualExoMessageAndLegacyBroadcast', 'physicalPrewarmingRendererKeepsLogicalOffset',
         'legacyWrapperDelegatesBothOffsets'}
MARKERS = {'androidx.media3.exoplayer.OffsetContract': 'PASS_DUAL_SUBTITLE_OFFSET_CONTRACT 22',
           'androidx.media3.exoplayer.libass.FrameContract': 'PASS_LIBASS_FRAME_PRESENTATION_CONTRACT 28'}


def require(ok, why):
    if not ok:
        raise RuntimeError('subtitle presentation: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed input ' + path)
    return p


def files(src):
    return {n: fixed(src, BASE + n, oid) for n, oid in SOURCES.items()}


def plan(src):
    q = json.loads(fixed(src, BASE + 'offset-port.json', PLAN).read_bytes())
    require(q['schema'] == 1 and q['upstream'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and len(q['patches']) == 4 and {row['path'] for row in q['patches']} ==
            {JAVA + n.removesuffix('.class') + '.java' for n in REPLACED}, 'patch scope')
    return q['patches']


def preflight(src):
    files(src)
    plan(src)
    fixed(src, 'migration/adopt-libass-route.py', ROUTE)
    fixed(src, 'migration/libass-route/render-port.json', RENDER)
    fixed(src, 'migration/ordinary-cue/verify-phases.py', CUE_PHASES)
    fixed(src, 'migration/iso-subtitle/SubtitleOffsets.java', 'd6b899ae5b2b7f09e1d22074d38d464a24514845')


def run_local(src, scratch, java_home, env, step, jars=()):
    source = files(src)
    classes = scratch / 'classes'
    classes.mkdir()
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('CLASSPATH', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'):
        clean.pop(key, None)
    home = Path(java_home)
    cmd = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8', '-Xlint:all,-options',
           '-Werror', '-d', classes]
    if jars:
        cmd += ['-cp', os.pathsep.join(map(str, jars))]
    else:
        cmd += [source['SubtitleOffsetDispatch.java'], source['LibassFramePresenter.java'],
                fixed(src, 'migration/iso-subtitle/SubtitleOffsets.java',
                      'd6b899ae5b2b7f09e1d22074d38d464a24514845')]
        render = json.loads(fixed(src, 'migration/libass-route/render-port.json', RENDER).read_bytes())
        for name in ('LibassFrame.java', 'LibassImage.java'):
            rows = [row for row in render['patches'] if row['path'] == JAVA + ASS + name]
            require(len(rows) == 1, 'frame projection ' + name)
            row = rows[0]
            raw = fixed(src, 'migration/libass-position/' + name, row['base']).read_text(encoding='utf-8')
            for old, new in row['edits']:
                require(raw.count(old) == 1, 'frame projection anchor')
                raw = raw.replace(old, new, 1)
            require(blob(raw.encode()) == row['result'], 'frame projection result')
            dest = scratch / name
            dest.write_text(raw, encoding='utf-8')
            cmd.append(dest)
    cmd += [source['OffsetContract.java'], source['FrameContract.java']]
    step('subtitle-presentation-contract-javac', cmd, scratch, clean)
    cp = os.pathsep.join(map(str, (classes, *jars)))
    for clazz, marker in MARKERS.items():
        raw = step('subtitle-presentation-' + clazz.rsplit('.', 1)[1],
                   [home / 'bin/java', '-ea', '-cp', cp, clazz], scratch, clean)
        require(raw.splitlines().count(marker) == 1, 'contract ' + clazz)


def local(src):
    preflight(src)
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='subtitle-presentation-') as temp:
        run_local(src, Path(temp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def verify_legacy_wrapper(jar, scratch, env, producer):
    # Verify the actual packed class delegates, not merely the interface or a
    # synthetic wrapper. App thread/lifecycle behavior is exercised by JUnit.
    raw = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap', '-classpath', jar,
        '-p', '-c', 'androidx.media3.exoplayer.SimpleExoPlayer'], scratch, env)
    lines = raw.splitlines()
    offsets = 'androidx.media3.common.text.SubtitleOffsets'
    descriptor = offsets.replace('.', '/')
    methods = (
        ('public void setSubtitleOffsets(' + offsets + ');',
         ['aload_0', 'barrier', 'aload_0', 'getfield', 'aload_1', 'invokevirtual', 'return'],
         'setSubtitleOffsets:(L' + descriptor + ';)V'),
        ('public ' + offsets + ' getSubtitleOffsets();',
         ['aload_0', 'barrier', 'aload_0', 'getfield', 'invokevirtual', 'areturn'],
         'getSubtitleOffsets:()L' + descriptor + ';'),
    )
    for declaration, expected, target in methods:
        require(lines.count('  ' + declaration) == 1, 'actual wrapper method ' + declaration)
        i = lines.index('  ' + declaration)
        require(lines[i + 1].strip() == 'Code:', 'wrapper bytecode absent')
        instructions = []
        for line in lines[i + 2:]:
            match = re.fullmatch(r'\s+[0-9]+:\s+(\S+)(?:\s+(.*))?', line)
            if not match:
                break
            opcode, operand = match.groups()
            operand = operand or ''
            if opcode in ('invokespecial', 'invokevirtual') and operand.endswith(
                    '// Method blockUntilConstructorFinished:()V'):
                opcode = 'barrier'
            elif opcode == 'getfield':
                require(operand.endswith('// Field player:Landroidx/media3/exoplayer/ExoPlayerImpl;'),
                        'wrapper delegate field')
            elif opcode == 'invokevirtual':
                require(operand.endswith('// Method androidx/media3/exoplayer/ExoPlayerImpl.' + target),
                        'wrapper delegate target')
            instructions.append(opcode)
        require(instructions == expected, 'actual wrapper delegate order ' + declaration)
    print('PASS_SUBTITLE_OFFSETS_REAL_AAR_WRAPPER_DELEGATES', 2, 'NOT_ANDROID_EXECUTION', flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    source = files(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'prior AAR drift')
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    writes = route['project'](root, plan(src))
    fixed(root, JAVA + EXO + 'RendererHolder.java', '7bf617d2789b0cc5c71ff9bfd23f2abf461262f3')
    fixed(root, JAVA + EXO + 'text/TextRenderer.java', '98dd087266a5a72a95ae22ea7041ec701a75919f')
    additions = {root / (JAVA + prefix + name): source[name].read_bytes() for prefix, name in
                 ((EXO, 'SubtitleOffsetDispatch.java'), (ASS, 'LibassFramePresenter.java'))}
    require(all(not p.exists() and p.parent.resolve() == p.parent for p in additions), 'source collision')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-exoplayer']
    before = ops['archive'](aar)[1]
    require(ADDED.isdisjoint(before[0]) and REPLACED <= set(before[0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    for p, raw in writes.items():
        p.write_bytes(raw)
    for p, raw in additions.items():
        with p.open('xb') as out:
            out.write(raw)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    # Capture the real assembly already needed by this gate. Ordinary cue
    # must consume these exact bytes and cumulative compiler outputs, not
    # independently rebuild a second baseline AAR.
    cue = runpy.run_path(str(fixed(src, 'migration/ordinary-cue/verify-phases.py', CUE_PHASES)))
    cue_phase = cue['assemble'](src, root, work, aar, env, deadline, producer, command,
        work / 'ordinary-cue-presentation-phase', cue['OLD_OWNERS'],
        'subtitle-presentation-real-aar-assemble', sha)
    after = ops['archive'](aar)
    ops['delta'](before, after[1], ADDED, REPLACED)
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'other AAR drift')
    scratch = work / 'subtitle-presentation-final-aar'
    scratch.mkdir()
    exo = scratch / 'exo.jar'
    exo.write_bytes(after[0])
    verify_legacy_wrapper(exo, scratch, env, producer)
    common = scratch / 'common.jar'
    common.write_bytes(ops['archive'](aars['lib-common'])[0])
    shas = {n: sha(p) for n, p in aars.items()}
    def step(label, cmd, cwd, clean):
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 90)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    run_local(src, scratch, env['JAVA_HOME'], env, step, jars=(exo, common))
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during contracts')
    print('PASS_SUBTITLE_PRESENTATION_REAL_AAR_STRICT_DELTA', len(ADDED), len(REPLACED), flush=True)
    require(cue_phase['aar_sha256'] == shas['lib-exoplayer'], 'ordinary cue handoff AAR drift')
    return {'added': ADDED, 'shas': shas, 'ordinary_cue_phase': cue_phase}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before JUnit')
    module = root / 'libraries/exoplayer'
    dest = module / 'src/test/java' / (TEST.replace('.', '/') + '.java')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        out.write(files(src)['SubtitleOffsetDispatchTest.java'].read_bytes())
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in (module / 'build.gradle.kts').read_text(),
             'fixed test model')
    command = position['font_helper'](src)['command'](test_env) + [
        ':lib-exoplayer:testReleaseUnitTest', '--tests', TEST]
    label = 'subtitle-presentation-real-android-junit'
    agent['run_test_step'](producer, label, command, root, test_env, work / 'logs', deadline, 600,
                           'lib-exoplayer', (TEST,))
    log = work / 'logs' / (label + '.log')
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST + '.xml'))
    require(len(reports) == 1, 'JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows), 'JUnit result')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during JUnit')
    print('PASS_SUBTITLE_OFFSET_REAL_ANDROID_JUNIT', len(CASES), 'NOT_DEVICE_OR_PLAYERVIEW', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-subtitle-presentation.py --local <source-root>')
    local(Path(sys.argv[2]).resolve())
