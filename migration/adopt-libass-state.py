#!/usr/bin/env python3
"""Source-backed ASS Matroska callback and per-media slot adoption.

Build actual extractor/exoplayer AARs, pin source insertion-only history,
check all non-target payloads, and run real AAR Java state through the already
verified Linux JNI. Android extractor/PlayerView/session tests remain required.
"""
import hashlib
import json
import os
from pathlib import Path
import re
from zipfile import ZipFile
from io import BytesIO

BASE = 'migration/libass-state/'
SOURCES = {
    'LibassMediaState.java': 'aa148891434054044df5feb6feb348e8048bdd6c',
    'LibassExtractorsFactory.java': '013ee2f5a85a59293524166eb3605d56a54a6cdf',
}
TEST = 'LibassMediaStateContract.java'
TEST_BLOB = '373e794d564081a86579d9ec2ee6164df7fa14d8'
PLAN = 'matroska-ass-port.json'
PLAN_BLOB = '1c6e2e56950f720124effb53edf3f2bc39e8af79'
PACKAGE = 'androidx/media3/exoplayer/libass/'
EXTRACTOR = 'androidx/media3/extractor/mkv/MatroskaExtractor'
ADDED_EXO = {PACKAGE + name + '.class' for name in (
    'LibassMediaState', 'LibassMediaState$Entry', 'LibassMediaState$Slot',
    'LibassMediaState$FontAttachment', 'LibassExtractorsFactory', 'LibassExtractorsFactory$Bridge')}
ADDED_EXTRACTOR = {EXTRACTOR + suffix + '.class' for suffix in ('$Attachment', '$AssListener')}
NESTED = {EXTRACTOR + suffix + '.class' for suffix in (
    '$Flags', '$InnerEbmlProcessor', '$ChapterEntry', '$Track',
    '$MatroskaSeekMap', '$MatroskaSeekMap$CuePointData')}
AUTHOR = {
    'LibassMediaState.java': ('b524eb3f37a138c29bed9acde15173f6d46c52f8', 10123),
    'LibassExtractorsFactory.java': ('dd6ce628dc1d5613fbb535bcf5e20f1f10b3b551', 2599),
}

def require(ok, why):
    if not ok:
        raise RuntimeError('libass state adoption: ' + why)

def preflight(src, position):
    for name, oid in {**SOURCES, TEST: TEST_BLOB, PLAN: PLAN_BLOB}.items():
        position['fixed'](src, BASE + name, oid)
    plan = json.loads((src / BASE / PLAN).read_bytes())
    require(plan['repository'] == 'FongMi/media'
            and plan['path'] == 'libraries/extractor/src/main/java/' + EXTRACTOR + '.java'
            and plan['base']['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and plan['base']['blob'] == '9cae8be0110251017bea5cb3c621d9e522f936b4'
            and plan['author']['commit'] == position['AUTHOR_REF']
            and plan['author']['blob'] == '2bb57d3e99f3cb2e3e82183453fdbbd072511579'
            and plan['result']['blob'] == '9320c06c7683adc4d6485d71f52c13ec2e371242'
            and len(plan['inserts']) == 16 and len(plan['listener_edits']) == 6
            and sum(len(x['lines']) for x in plan['inserts']) == 126,
            'fixed exact Matroska producer plan')
    return plan

def port(src, root, media, position):
    plan = preflight(src, position)
    target = position['fixed'](root, plan['path'], plan['base']['blob'])
    original = target.read_bytes()
    require(len(original) == plan['base']['bytes'], 'fixed base size')
    lines = original.decode('utf-8').split('\n')
    for hunk in reversed(plan['inserts']):
        at = hunk['before_line'] - 1
        require(0 <= at <= len(lines), 'invalid exact insertion position')
        lines[at:at] = hunk['lines']
    source = '\n'.join(lines)
    author = position['retrieve'](media, plan['repository'], plan['author']['commit'],
        plan['path'], plan['author']['blob'], plan['author']['bytes'])
    require(source.encode('utf-8') == author
            and b'Apache License, Version 2.0' in author,
            '16 pure insertions do not exactly reproduce same-author ASS producer')
    for name, (oid, size) in AUTHOR.items():
        data = position['retrieve'](media, plan['repository'], plan['author']['commit'],
            position['AUTHOR_BASE'] + 'java/' + PACKAGE + name, oid, size)
        require(b'Apache License, Version 2.0' in data, 'same-author Java license absent')
    for edit in plan['listener_edits']:
        require(source.count(edit['old']) == 1, 'exact listener edit anchor drift')
        source = source.replace(edit['old'], edit['new'], 1)
    data = source.encode('utf-8')
    require(len(data) == plan['result']['bytes']
            and position['blob'](data) == plan['result']['blob'], 'producer result identity')
    target.write_bytes(data)
    for name, oid in SOURCES.items():
        with (root / position['TARGET'] / name).open('xb') as out:
            out.write(position['fixed'](src, BASE + name, oid).read_bytes())
    print('PASS_LIBASS_MATROSKA_SOURCE_16_INSERTIONS_6_LISTENER_EDITS',
          plan['base']['blob'], plan['author']['blob'], plan['result']['blob'], flush=True)

def debug_only_nested_delta(name, old_jar, new_jar, folder, env, step, logs, deadline):
    # For existing nested classes only, a pure source insertion may move
    # debug line-number positions. Do not accept changed instructions,
    # descriptors, constant-pool entries, attributes, or other debug data.
    # javap -v includes all of those. Normalize only line-number values and
    # the physical path, file timestamp and checksum header.
    reports = []
    for label, raw in (('before', old_jar), ('after', new_jar)):
        with ZipFile(BytesIO(raw)) as z:
            content = z.read(name)
        path = folder / (label + '-' + name.rsplit('/', 1)[-1])
        path.write_bytes(content)
        tag = 'libass-nested-' + label + '-' + name.rsplit('/', 1)[-1]
        step(tag, [Path(env['JAVA_HOME']) / 'bin/javap', '-v', '-p', path],
             folder, env, logs, deadline, 30)
        raw_report = (logs / (tag + '.log')).read_text(errors='strict')
        report = []
        for line in raw_report.splitlines():
            if line.startswith('Classfile ') or line.strip().startswith('Last modified ') \
                    or line.strip().startswith('SHA-256 checksum '):
                continue
            line = re.sub(r'^(\s*line )\d+(: \d+)$', r'\g<1>0\g<2>', line)
            report.append(line)
        require(any('Constant pool:' in line for line in report), 'javap verbose evidence missing')
        reports.append((len(content), report))
    require(reports[0] == reports[1], 'nested class change beyond exact line debug metadata: ' + name)
    print('PASS_LIBASS_MATROSKA_NESTED_DEBUG_ONLY', name, flush=True)

def adopt(src, root, work, aars, env, deadline, media, producer, position, native):
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    step = producer['run_step']
    exo, extractor = aars['lib-exoplayer'], aars['lib-extractor']
    old_exo, old_extractor = ops['archive'](exo), ops['archive'](extractor)
    others = {n: position['sha'](p) for n, p in aars.items()
              if n not in ('lib-exoplayer', 'lib-extractor')}
    port(src, root, media, position)
    step('libass-state-real-extractor-and-exoplayer',
         font['command'](env) + [':lib-extractor:assembleRelease', ':lib-exoplayer:assembleRelease'],
         root, env, work / 'logs', deadline, 600)
    new_exo, new_extractor = ops['archive'](exo), ops['archive'](extractor)
    ops['delta'](old_exo[1], new_exo[1], ADDED_EXO, set())
    old = old_extractor[1][0]
    new = new_extractor[1][0]
    main = EXTRACTOR + '.class'
    require({n for n in old if n.startswith(EXTRACTOR + '$')} == NESTED,
            'fixed old Matroska nested class closure drift')
    changes = {n for n in old if old[n] != new.get(n)}
    require(main in changes and changes <= {main} | NESTED,
            'unexpected extractor class changes: ' + ','.join(sorted(changes)))
    scratch = work / 'libass-state-class-evidence'
    scratch.mkdir()
    for name in sorted(changes - {main}):
        debug_only_nested_delta(name, old_extractor[0], new_extractor[0], scratch,
                                env, step, work / 'logs', deadline)
    ops['delta'](old_extractor[1], new_extractor[1], ADDED_EXTRACTOR, changes)
    require(others == {n: position['sha'](p) for n, p in aars.items()
                       if n not in ('lib-exoplayer', 'lib-extractor')}, 'unrelated AAR drift')
    hashes = {n: position['sha'](p) for n, p in aars.items()}
    print('PASS_LIBASS_MEDIA_STATE_ACTUAL_AAR_DELTA', json.dumps({
        'exo_sha256': hashes['lib-exoplayer'], 'extractor_sha256': hashes['lib-extractor'],
        'added_exo': {n: new_exo[1][0][n] for n in sorted(ADDED_EXO)},
        'added_extractor': {n: new[n] for n in sorted(ADDED_EXTRACTOR)},
        'changed_extractor': {n: [old[n], new[n]] for n in sorted(changes)},
        'unchanged_aars': len(others)}, sort_keys=True), flush=True)
    jar = work / 'libass-state-actual-aar.jar'
    jar.write_bytes(new_exo[0])
    classes = scratch / 'classes'
    classes.mkdir()
    java = Path(env['JAVA_HOME']) / 'bin'
    step('libass-state-contract-javac', [java / 'javac', '--release', '21', '-cp', jar,
         '-d', classes, position['fixed'](src, BASE + TEST, TEST_BLOB)],
         scratch, native['env'], work / 'logs', deadline, 60)
    fixture = scratch / 'fixture'
    fixture.mkdir()
    step('libass-state-real-jni', [java / 'java', '-Xcheck:jni', '-cp',
         str(classes) + os.pathsep + str(jar),
         'androidx.media3.exoplayer.libass.LibassMediaStateContract',
         jar, native['so'], fixture, native['font']], scratch, native['env'], work / 'logs', deadline, 90)
    raw = (work / 'logs/libass-state-real-jni.log').read_text(errors='strict')
    match = re.findall(r'(?m)^LIBASS_MEDIA_STATE_REAL_RASTER embedded=([1-9][0-9]*) secondary=([1-9][0-9]*) external=([1-9][0-9]*) next=([1-9][0-9]*)$', raw)
    markers = re.findall(r'(?m)^PASS_LIBASS_MEDIA_STATE_CONTRACT ([1-9][0-9]+)$', raw)
    require(len(match) == 1 and markers == ['40']
            and 'WARNING in native method' not in raw and 'FATAL ERROR in native method' not in raw
            and position['sha'](native['so']) == native['sha']
            and position['sha'](native['library']) == position['LIBASS_SHA']
            and position['sha'](native['font']) == position['FONT_SHA']
            and position['sha'](fixture / 'fonts' / native['font'].name) == position['FONT_SHA'],
            'actual media state JNI raster/lifecycle evidence')
    require(hashes == {n: position['sha'](p) for n, p in aars.items()}, 'AAR changed during state contract')
    print('PASS_LIBASS_MEDIA_STATE_REAL_AAR_JNI_LINUX', markers[0], *match[0],
          'MATROSKA_SOURCE_COMPILED_NOT_ANDROID_EXTRACTION_OR_PLAYER_VIEW', flush=True)
    return {'shas': hashes, 'added': ADDED_EXO | ADDED_EXTRACTOR}
