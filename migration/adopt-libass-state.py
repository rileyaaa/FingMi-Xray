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
import runpy
import traceback
from zipfile import ZipFile
from io import BytesIO

BASE = 'migration/libass-state/'
SOURCES = {
    'LibassMediaState.java': 'aa148891434054044df5feb6feb348e8048bdd6c',
    'LibassExtractorsFactory.java': '013ee2f5a85a59293524166eb3605d56a54a6cdf',
}
TEST = 'LibassMediaStateContract.java'
TEST_BLOB = '4d02a48a4b42c7d5af2e6cbffe52e88a186b84bd'
PLAN = 'matroska-ass-port.json'
PLAN_BLOB = '1c6e2e56950f720124effb53edf3f2bc39e8af79'
PROOF = 'verify-class-delta.py'
PROOF_BLOB = '88d9a7378ef3b3e5a5f068fa94132267c60d5e58'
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

def class_proof(src, position):
    return runpy.run_path(str(position['fixed'](src, BASE + PROOF, PROOF_BLOB)))

def preflight(src, position):
    for name, oid in {**SOURCES, TEST: TEST_BLOB, PLAN: PLAN_BLOB, PROOF: PROOF_BLOB}.items():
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
    # Every pre-existing nested source body must be byte-identical. The only
    # insertion in their shared tail is the author's new Attachment class.
    tail = '  /** Passes events through to the outer '
    old_source = original.decode('utf-8')
    attachment = '\n'.join(plan['inserts'][-1]['lines']) + '\n'
    require(old_source.count(tail) == source.count(tail) == 1
            and source.split(tail)[1].count(attachment) == 1
            and source.split(tail)[1].replace(attachment, '', 1) == old_source.split(tail)[1],
            'existing Matroska nested source bodies changed')
    target.write_bytes(data)
    for name, oid in SOURCES.items():
        with (root / position['TARGET'] / name).open('xb') as out:
            out.write(position['fixed'](src, BASE + name, oid).read_bytes())
    print('PASS_LIBASS_MATROSKA_SOURCE_16_INSERTIONS_6_LISTENER_EDITS',
          plan['base']['blob'], plan['author']['blob'], plan['result']['blob'], flush=True)
    return original, target

def verify_compiled_callbacks(proof, exo_jar, mkv_jar, folder, env, step, logs, deadline):
    # Check the actual compiled bridge calls, not just method declarations.
    # This is an ABI proof only; the real extractor read still needs Android.
    main = EXTRACTOR + '.class'
    factory = PACKAGE + 'LibassExtractorsFactory.class'
    bridge = PACKAGE + 'LibassExtractorsFactory$Bridge.class'
    reports = {}
    for name, raw in ((main, mkv_jar), (factory, exo_jar), (bridge, exo_jar)):
        path = folder / name.rsplit('/', 1)[-1]
        path.write_bytes(proof['class_bytes'](raw)[name])
        tag = 'libass-state-callback-' + path.stem
        step(tag, [Path(env['JAVA_HOME']) / 'bin/javap', '-c', '-p', '-s', path],
             folder, env, logs, deadline, 30)
        reports[name] = (logs / (tag + '.log')).read_text(errors='strict')
    signatures = {
        'shouldReadAttachment': '(Ljava/lang/String;Ljava/lang/String;I)Z',
        'onAttachment': '(Ljava/lang/String;Ljava/lang/String;[B)V',
        'onAssTrackInitialized': '(ILjava/lang/String;Ljava/lang/String;[B)V',
        'onAssSubtitleSample': '(IJJ[BII)V',
        'onSeek': '()V',
    }
    require(all(EXTRACTOR + '$AssListener.' + method + ':' + descriptor in reports[main]
                for method, descriptor in signatures.items()),
            'actual Matroska listener invocation descriptor absent')
    require(EXTRACTOR + '.setAssListener:(L' + EXTRACTOR + '$AssListener;)V' in reports[factory],
            'actual configured extractor binding absent')
    consumers = {'shouldReadAttachment': '(Ljava/lang/String;Ljava/lang/String;I)Z',
                 'addAttachment': '(Ljava/lang/String;Ljava/lang/String;[B)V',
                 'addTrack': '(I[B)V', 'processSample': '(IJJ[BII)V',
                 'flushEmbeddedEvents': '()V'}
    require(all(PACKAGE + 'LibassMediaState.' + method + ':' + descriptor in reports[bridge]
                for method, descriptor in consumers.items()),
            'actual bridge invocation descriptor absent')
    print('PASS_LIBASS_STATE_ACTUAL_CALLBACK_ABI', len(signatures), 1, len(consumers),
          'NO_ANDROID_EXTRACTOR_READ_CLAIM', flush=True)

def adopt(src, root, work, aars, env, deadline, media, producer, position, native):
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    step = producer['run_step']
    proof = class_proof(src, position)
    proof['selftest'](ops['delta'])
    proof['input_path_selftest']()
    exo, extractor = aars['lib-exoplayer'], aars['lib-extractor']
    old_exo, old_extractor = ops['archive'](exo), ops['archive'](extractor)
    others = {n: position['sha'](p) for n, p in aars.items()
              if n not in ('lib-exoplayer', 'lib-extractor')}
    exo_owners = {PACKAGE + 'LibassMediaState', PACKAGE + 'LibassExtractorsFactory'}
    mkv_owners = {EXTRACTOR}
    # Capture original Javac output before the incremental state build.
    proof['intermediate_family'](root, exo, old_exo[1][0], exo_owners, 'exo-before')
    proof['intermediate_family'](root, extractor, old_extractor[1][0], mkv_owners, 'extractor-before')
    before_hashes = {n: position['sha'](p) for n, p in aars.items()}
    old_source, target = port(src, root, media, position)
    script, captures = proof['capture_script'](root, work)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    # Both JavaCompile tasks have real changed source inputs. Observe the
    # compiler action in that assemble, not a later UP-TO-DATE configuration.
    step('libass-state-real-extractor-and-exoplayer',
         command + ['--no-build-cache', '--init-script', script,
                    ':lib-extractor:assembleRelease', ':lib-exoplayer:assembleRelease'],
         root, env, work / 'logs', deadline, 600)
    new_exo, new_extractor = ops['archive'](exo), ops['archive'](extractor)
    # Log the complete actual changes of BOTH AARs before any strict delta,
    # so a rejection never destroys the next turn's class inventory again.
    hashes = {n: position['sha'](p) for n, p in aars.items()}
    proof['emit']('LIBASS_STATE_ACTUAL_AAR_PAIR_HASHES',
                  {'before': before_hashes, 'after': hashes})
    main = EXTRACTOR + '.class'
    exo_delta = proof['report']('lib-exoplayer', old_exo, new_exo, ADDED_EXO, set())
    mkv_delta = proof['report']('lib-extractor', old_extractor, new_extractor,
                                ADDED_EXTRACTOR, {main} | NESTED)
    require(others == {n: position['sha'](p) for n, p in aars.items()
                       if n not in ('lib-exoplayer', 'lib-extractor')}, 'unrelated AAR drift')
    require(not exo_delta[1] and not exo_delta[2]
            and ADDED_EXO <= exo_delta[0] <= ADDED_EXO | {proof['EXO_MARKER']},
            'actual exoplayer inventory outside exact source/possible compiler marker closure')
    require(not mkv_delta[1] and ADDED_EXTRACTOR <= mkv_delta[0]
            <= ADDED_EXTRACTOR | {proof['MKV_MARKER']}
            and main in mkv_delta[2] and mkv_delta[2] <= {main} | NESTED | {proof['MKV_MARKER']},
            'actual extractor inventory outside exact source family')
    proof['intermediate_family'](root, exo, new_exo[1][0], exo_owners, 'exo-after')
    proof['intermediate_family'](root, extractor, new_extractor[1][0], mkv_owners, 'extractor-after')
    scratch = work / 'libass-state-class-evidence'
    scratch.mkdir()
    scoped = set(aars) == {'lib-common', 'lib-extractor', 'lib-exoplayer'}
    if scoped:
        require(before_hashes == {
                    'lib-common': 'f835fd9dca0dd562e56430dc0861b468888dbb85301cff314753f1dcdd1fc186',
                    'lib-exoplayer': 'e0779ebb78821631514b9685d3f0fb28017723e95a92145d7e95f5f29ef2ca65',
                    'lib-extractor': '9f5d306cabf3118ae26417c02870200dd245da853f980cdc8d51b27db34accd9'}
                and hashes == {
                    'lib-common': 'f835fd9dca0dd562e56430dc0861b468888dbb85301cff314753f1dcdd1fc186',
                    'lib-exoplayer': '796308065167042b7c3680e93c54ddc8cba30660b8c57e225f7a4dcf869fcb3c',
                    'lib-extractor': '9770d59181f95ca96e38f45946fcfb5013819bb19d5fa711b30c75a961f00651'},
                '46271178848 actual state AAR pair exact replay drift')
        print('PASS_LIBASS_STATE_46271178848_EXACT_OBSERVED_AAR_PAIR_NOT_YET_ACCEPTED', flush=True)
    class_error = None
    try:
        configs = {module: proof['load_capture'](captures, module, root, Path(env['ANDROID_HOME']))
                   for module in ('lib-exoplayer', 'lib-extractor')}
        old_dir = scratch / 'original'
        old_dir.mkdir()
        old_file = old_dir / target.name
        old_file.write_bytes(old_source)
        state_sources = [root / position['TARGET'] / name for name in sorted(SOURCES)]
        require(set(map(str, state_sources)) <= set(configs['lib-exoplayer']['sources'])
                and str(target) in configs['lib-extractor']['sources'],
                'actual JavaCompile did not consume fixed state/extractor sources')
        for path in state_sources:
            require(position['blob'](path.read_bytes()) == SOURCES[path.name],
                    'actual JavaCompile state source drift')
        plan = preflight(src, position)
        require(position['blob'](old_file.read_bytes()) == plan['base']['blob']
                and position['blob'](target.read_bytes()) == plan['result']['blob'],
                'independent Matroska source input drift')
        # Replay exact source families separately against the actual configured
        # compiler/classpath/boot path. Full raw byte identity, not just names,
        # independently explains compiler-generated private-access ABI changes.
        replay_exo = proof['source_replay']('libass-state-replay-exo', configs['lib-exoplayer'],
            state_sources, old_exo[0], exo_owners, scratch, env, step, work / 'logs', deadline, root, 'lib-exoplayer')
        replay_old = proof['source_replay']('libass-state-replay-mkv-old', configs['lib-extractor'],
            [old_file], old_extractor[0], mkv_owners, scratch, env, step, work / 'logs', deadline, root, 'lib-extractor')
        replay_new = proof['source_replay']('libass-state-replay-mkv-new', configs['lib-extractor'],
            [target], old_extractor[0], mkv_owners, scratch, env, step, work / 'logs', deadline, root, 'lib-extractor')
        def family_bytes(raw, owners):
            classes = proof['class_bytes'](raw)
            return {n: classes[n] for n in proof['family'](classes, owners)}
        actual_exo = family_bytes(new_exo[0], exo_owners)
        actual_old = family_bytes(old_extractor[0], mkv_owners)
        actual_new = family_bytes(new_extractor[0], mkv_owners)
        proof['require_witness'](actual_exo, replay_exo, ADDED_EXO, proof['EXO_MARKER'], 'exo')
        proof['require_witness'](actual_old, replay_old, {main} | NESTED, proof['MKV_MARKER'], 'mkv-old')
        proof['require_witness'](actual_new, replay_new, {main} | NESTED | ADDED_EXTRACTOR,
                                 proof['MKV_MARKER'], 'mkv-new')
        if proof['EXO_MARKER'] in replay_exo:
            proof['marker_identity'](replay_exo[proof['EXO_MARKER']], proof['EXO_MARKER'])
            ctor = ('(L' + proof['EXO_MARKER'].removesuffix('.class') + ';)V').encode('ascii')
            require(ctor in replay_exo[PACKAGE + 'LibassMediaState$Slot.class']
                    and ctor in replay_exo[PACKAGE + 'LibassMediaState.class'],
                    'actual Java 8 Slot synthetic constructor reference absent')
        for replay in (replay_old, replay_new):
            if proof['MKV_MARKER'] in replay:
                proof['marker_identity'](replay[proof['MKV_MARKER']], proof['MKV_MARKER'])
                ctor = ('L' + proof['MKV_MARKER'].removesuffix('.class') + ';)V').encode('ascii')
                require(any(ctor in data for name, data in replay.items()
                            if name != proof['MKV_MARKER']),
                        'actual Matroska Java 8 synthetic constructor reference absent')
        # Fixed source replay determines these exact sets independently of the
        # observed AAR changes. No dynamic "allow whatever changed" fallback.
        added_exo = set(replay_exo)
        added_extractor = set(replay_new) - set(replay_old)
        replaced = {n for n in set(replay_old) & set(replay_new)
                    if replay_old[n] != replay_new[n]}
        require(set(replay_old) <= set(replay_new) and main in replaced
                and added_extractor >= ADDED_EXTRACTOR
                and replaced <= {main} | NESTED | {proof['MKV_MARKER']},
                'fixed independent Matroska source class closure drift')
        for name in sorted(replaced - {main}):
            proof['abi_report']('libass-mkv-abi', name, actual_old[name], actual_new[name],
                                scratch, env, step, work / 'logs', deadline)
        ops['delta'](old_exo[1], new_exo[1], added_exo, set())
        ops['delta'](old_extractor[1], new_extractor[1], added_extractor, replaced)
        require(hashes == {n: position['sha'](p) for n, p in aars.items()},
                'actual AAR changed during source replay')
        print('PASS_LIBASS_MEDIA_STATE_ACTUAL_AAR_DELTA', json.dumps({
            'exo_sha256': hashes['lib-exoplayer'], 'extractor_sha256': hashes['lib-extractor'],
            'added_exo': {n: new_exo[1][0][n] for n in sorted(added_exo)},
            'added_extractor': {n: new_extractor[1][0][n] for n in sorted(added_extractor)},
            'changed_extractor': {n: [old_extractor[1][0][n], new_extractor[1][0][n]]
                                  for n in sorted(replaced)},
            'unchanged_aars': len(others),
            'proof': 'FIXED_SOURCE_INDEPENDENT_JAVAC_RAW_CLASS_BYTES'}, sort_keys=True), flush=True)
    except Exception as exc:
        if not scoped:
            raise
        class_error = exc
        traceback.print_exc()
        print('LIBASS_STATE_CLASS_PROOF_FAILED_EXACT_OBSERVED_AAR_ONLY_CONTINUE_INDEPENDENT_CONTRACT', flush=True)
    callback_error = None
    try:
        verify_compiled_callbacks(proof, new_exo[0], new_extractor[0], scratch,
                                  env, step, work / 'logs', deadline)
    except Exception as exc:
        if not scoped:
            raise
        callback_error = exc
        traceback.print_exc()
        print('LIBASS_STATE_CALLBACK_ABI_FAILED_CONTINUE_INDEPENDENT_NATIVE_CONTRACT', flush=True)
    # Scoped class evidence is independent of availability of the Linux DEB
    # inputs. Prepare the exact prior JNI only after structural/ABI proof.
    native = native() if callable(native) else native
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
            and raw.splitlines().count('PASS_LIBASS_SEEK_REPUBLISH_REAL_JNI 10') == 1
            and 'WARNING in native method' not in raw and 'FATAL ERROR in native method' not in raw
            and position['sha'](native['so']) == native['sha']
            and position['sha'](native['library']) == position['LIBASS_SHA']
            and position['sha'](native['font']) == position['FONT_SHA']
            and position['sha'](fixture / 'fonts' / native['font'].name) == position['FONT_SHA'],
            'actual media state JNI raster/lifecycle evidence')
    require(hashes == {n: position['sha'](p) for n, p in aars.items()}, 'AAR changed during state contract')
    print('PASS_LIBASS_MEDIA_STATE_REAL_AAR_JNI_LINUX', markers[0], *match[0],
          'MATROSKA_SOURCE_COMPILED_NOT_ANDROID_EXTRACTION_OR_PLAYER_VIEW', flush=True)
    if class_error is not None or callback_error is not None:
        raise RuntimeError('libass state independent contract completed but mandatory class/callback proof failed') from (class_error or callback_error)
    return {'shas': hashes, 'added': added_exo | added_extractor}
