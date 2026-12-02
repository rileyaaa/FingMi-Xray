#!/usr/bin/env python3
"""Real fixed ContentType AAR and source-vs-binary Javac proof. No native/APK."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import sys
import tempfile
import time

PINS = {
    'migration/verify-iso-library.py': '67c5f05cecea28d3e8a5f7710c7789618354f147',
    'migration/build-media-java.py': 'acd1a17a7bf85c05d530950366e7ba16ffef3e54',
    'migration/build-native-producer.py': 'fbc5c204087a8b4d5c4275911859cfba775433f2',
    'migration/adopt-audio-source-port.py': 'c822938157278258e33a7e84fde16676d9083d5b',
    'migration/adopt-content-type.py': 'f19181ba7967fb42f6a069d91da51c537d8d327c',
    'migration/adopt-libass-position.py': '8d762c3161a03ecd037b8a47ad53d521de1e4ff6',
    'migration/exo-decoder/verify-agp-phases.py': 'd02fcd3d4fc1da14f274762b41451e642955cb6f',
    'migration/libass-state/single-exo-proof.py': '55488fccd248290f06bf74e7ec96c6d039160959',
    'migration/embedded-transcript/verify-package.py': 'b81865f1ffddeb67bdb58d51aef88b28cb300086',
    'migration/content-type/timeline-replay-port.json': 'a4a5a82efe917408f50fc4463f7e113e94cf5569',
    'migration/content-type/ContentTypeResolvingMediaSource.java': '1171f515cbd489b0169cf0c58810ce931d99e1b9',
    'migration/prepare-gradle-deps.py': '02a03f5239703db8b409c385840d5252410f7052',
    'migration/prepare-jacoco-agent.py': 'd4499618eaf90a5b4c7e58e58481254cb51e8f20',
}
PKG = 'androidx/media3/exoplayer/source/'
JAVA = 'libraries/exoplayer/src/main/java/' + PKG
FORWARD = PKG + 'ForwardingTimeline'
OWNERS = {PKG + 'ContentTypeResolvingMediaSource', PKG + 'ContentTypeProbe'}
ANONYMOUS = PKG + 'ContentTypeResolvingMediaSource$1.class'
NAMED = PKG + 'ContentTypeResolvingMediaSource$ItemIdentityTimeline.class'
HISTORY = ('26df7dbe52690b30f565bff82e9118e10eec07ae04ccc66284599bb67f8d431e',
           'ff02dba7212709710d89b40d6ee990e5dac537533141f02c31fd388bd6bc7628')


def require(ok, why):
    if not ok:
        raise RuntimeError('scoped ContentType: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fixed(src, path):
    p = src / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == PINS[path],
            'fixed identity ' + path)
    return p


def helper(src, path):
    return runpy.run_path(str(fixed(src, 'migration/' + path + '.py')))


def old_source(src, wrapper, folder):
    port = json.loads(fixed(src, 'migration/content-type/timeline-replay-port.json').read_bytes())
    raw = wrapper.read_bytes()
    require(port['path'] == 'migration/content-type/' + wrapper.name
            and blob(raw) == port['fixed_blob'] == PINS[port['path']]
            and port['original_blob'] == '2fd573211fe35305af322be97c40f62ce6d3c1f2'
            and raw.count(port['new'].encode()) == 1, 'fixed reverse witness')
    restored = raw.replace(port['new'].encode(), port['old'].encode(), 1)
    require(blob(restored) == port['original_blob'], 'original source not reproduced')
    folder.mkdir()
    target = folder / wrapper.name
    target.write_bytes(restored)
    return target


def source_binary_proof(src, root, scratch, env, producer, deadline, proof,
                        config, raw_jar, manifest, actual, added):
    wrapper = root / (JAVA + 'ContentTypeResolvingMediaSource.java')
    probe = root / (JAVA + 'ContentTypeProbe.java')
    forward = root / (JAVA + 'ForwardingTimeline.java')
    require(blob(forward.read_bytes()) == 'becf42395e9a2297782ced303aca0de81c435a3b'
            and all(str(p) in config['sources'] for p in (wrapper, probe, forward)),
            'actual source vs binary input membership')
    original = old_source(src, wrapper, scratch / 'historical-source')
    logs = scratch.parent / 'logs'
    step = producer['run_step']

    def replay(label, source, joint):
        sources = [probe, source] + ([forward] if joint else [])
        owners = OWNERS | ({FORWARD} if joint else set())
        result = proof['source_replay'](label, config, sources, raw_jar, owners,
            scratch, env, step, logs, deadline, root, 'lib-exoplayer')
        if joint:
            require(sha(result.pop(FORWARD + '.class')) == manifest[FORWARD + '.class'],
                    'independent fixed superclass does not match actual raw class')
        return result

    split = replay('content-old-binary-parent', original, False)
    joint = replay('content-old-source-parent', original, True)
    old_added = (added - {NAMED}) | {ANONYMOUS}
    require(set(split) == set(joint) == old_added and
            {n for n in split if split[n] != joint[n]} == {ANONYMOUS},
            'historical difference is not confined to anonymous subclass')
    old_hashes = (sha(split[ANONYMOUS]), sha(joint[ANONYMOUS]))
    sizes = (len(split[ANONYMOUS]), len(joint[ANONYMOUS]))
    print('CONTENT_TYPE_ORIGINAL_SOURCE_BINARY', json.dumps({
        'name': ANONYMOUS, 'binary_parent_sha256': old_hashes[0],
        'source_parent_sha256': old_hashes[1], 'sizes': sizes,
        'historical_exact_hash_pair': old_hashes == HISTORY,
        'historical_sizes_match': sizes == (1907, 1900)}, sort_keys=True), flush=True)
    require(sizes[0] - sizes[1] == 7, 'unreviewed original compiler difference')
    javap = Path(env['JAVA_HOME']) / 'bin/javap'
    disasm = []
    for label, parameter in (('content-old-binary-parent', 'arg0'),
                             ('content-old-source-parent', 'timeline')):
        p = scratch / label / 'classes' / ANONYMOUS
        detail = producer['output']([javap, '-p', '-v', p], scratch, env, timeout=30)
        signature = r'(?m)^\s+\d+\s+\d+\s+2\s+' + parameter + r'\s+Landroidx/media3/common/Timeline;\s*$'
        match = re.search(signature, detail)
        require(match, 'actual constructor debug parameter ' + parameter)
        print('CONTENT_TYPE_ORIGINAL_CONSTRUCTOR_LOCAL', label, match.group().strip(), flush=True)
        disasm.append(producer['output']([javap, '-p', '-c', '-s', p], scratch, env, timeout=30))
    require(disasm[0] == disasm[1], 'original executable disassembly differs')
    binary = replay('content-fixed-binary-parent', wrapper, False)
    source = replay('content-fixed-source-parent', wrapper, True)
    require(set(binary) == set(source) == added and binary == source == actual,
            'fixed source/binary replay does not exactly reproduce production AAR')
    require({n: sha(v) for n, v in binary.items()} ==
            {n: manifest[n] for n in added}, 'fixed replay/raw compiler class drift')
    print('PASS_CONTENT_TYPE_REAL_SOURCE_BINARY_REPLAY', len(binary),
          'EXACT_RAW_AND_AAR_BYTES', 'HISTORICAL_PAIR_MATCH=' + str(old_hashes == HISTORY), flush=True)


def main(src, parent, env):
    for path in PINS:
        fixed(src, path)
    iso = helper(src, 'verify-iso-library')
    media = helper(src, 'build-media-java')
    producer = helper(src, 'build-native-producer')
    ops = helper(src, 'adopt-audio-source-port')
    adopter = helper(src, 'adopt-content-type')
    position = helper(src, 'adopt-libass-position')
    phases = helper(src, 'exo-decoder/verify-agp-phases')
    package = helper(src, 'embedded-transcript/verify-package')
    deps = helper(src, 'prepare-gradle-deps')
    adopter['preflight'](src)
    selection = iso['plan'](src)
    step = producer['run_step']
    command = position['font_helper'](src)['command']
    sdk = Path(env['ANDROID_HOME']) / 'platforms/android-36'
    require((sdk / 'android.jar').is_file() and re.search(
        r'(?m)^AndroidVersion\.ApiLevel\s*=\s*36\s*$', (sdk / 'source.properties').read_text()),
        'fixed SDK36 missing')
    print('SCOPED_CONTENT_TYPE_COMPILE_SDK36_JAR', iso['sha'](sdk / 'android.jar'), flush=True)
    with tempfile.TemporaryDirectory(prefix='fingmi-content-type-', dir=parent) as tmp:
        work = Path(tmp).resolve()
        root, logs = work / 'media', work / 'logs'
        root.mkdir()
        logs.mkdir()
        deadline = time.monotonic() + 1500
        acquire = min(deadline, time.monotonic() + 420)
        rows = selection['files']
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for i in range(0, len(rows), 8):
                require(time.monotonic() < acquire, 'source acquisition deadline')
                list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+8]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                == {r['path'] for r in rows}
                and blob((root / 'LICENSE').read_bytes()) == selection['license_blob'],
                'source/license closure')
        media['configure'](root, selection, src / 'migration/DanmakuTimelineSnapshotTest.java')
        require(not (root / 'app').exists(), 'unexpected app build')
        print('SCOPED_CONTENT_TYPE_FIXED_SOURCE', len(rows), len(selection['modules']), flush=True)
        step('content-type-baseline-assemble', command(env) + [
            ':' + m['name'] + ':assembleRelease' for m in selection['modules']],
            root, env, logs, deadline, 720)
        before = iso['inventory'](root, selection, ops, 'content-type-original', historical=True)
        aars = {n: row[0] for n, row in before.items()}
        offline = dict(env, FINGMI_GRADLE_OFFLINE='1')
        state = adopter['adopt'](src, root, work, aars, offline, deadline, producer, position,
                                 {'shas': {n: row[1] for n, row in before.items()}})
        adopted = iso['inventory'](root, selection, ops, 'content-type-adopted')
        iso['unchanged'](before, adopted, {'lib-exoplayer'})
        require(state['shas'] == {n: row[1] for n, row in adopted.items()}, 'adopted AAR drift')
        aar = aars['lib-exoplayer']
        scratch = work / 'source-binary-proof'
        scratch.mkdir()
        frozen = scratch / 'original-adopted.aar'
        shutil.copyfile(aar, frozen)
        expected = state['shas']['lib-exoplayer']
        package['fixed_reference'](frozen, aar, expected)
        proof = helper(src, 'libass-state/single-exo-proof')['load'](src, scratch)
        witnesses = OWNERS | {phases['OUTER'].removesuffix('.class')}
        prior_raw, prior_pack = phases['snapshot'](root, aar, proof, ops, witnesses,
                                                  'content-type-before-rerun')
        capture = scratch / 'rerun'
        capture.mkdir()
        script, inputs, phase, trace = phases['install'](root, capture, proof, witnesses)
        step('content-type-same-stage-full-javac', command(offline) + ['--no-build-cache',
            '--init-script', script, '--init-script', phase,
            ':lib-exoplayer:compileReleaseJavaWithJavac', '--rerun',
            ':lib-exoplayer:syncReleaseLibJars', '--rerun', ':lib-exoplayer:assembleRelease'],
            root, offline, logs, deadline, 600)
        rebuilt, accepted = package['compare_rebuild']('lib-exoplayer', frozen, aar, expected, ops)
        require(accepted and state['shas'] == {n: iso['sha'](p) for n, p in aars.items()},
                'fixed production AAR not byte-identical after actual full Javac')
        raw, packed = phases['snapshot'](root, aar, proof, ops, witnesses, 'content-type-rerun')
        phases['equal']('content-type-original-to-rerun-raw', prior_raw, raw)
        phases['equal']('content-type-original-to-rerun-pack', prior_pack, packed)
        result = phases['validate_content_type_witness'](trace, raw, packed)
        config = proof['load_capture'](inputs, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
        manifest, raw_jar = phases['raw_sibling_archive'](
            root, aar, config, result, rebuilt[1][0], 'content-type-rerun')
        added = adopter['ADDED']
        classes = proof['class_bytes'](rebuilt[0])
        actual = {n: classes[n] for n in proof['family'](classes, OWNERS)}
        require(set(actual) == added and NAMED in added and ANONYMOUS not in added,
                'fixed class inventory')
        source_binary_proof(src, root, scratch, offline, producer, deadline, proof,
                            config, raw_jar, manifest, actual, added)
        require(state['shas'] == {n: iso['sha'](p) for n, p in aars.items()},
                'AAR drift during independent witness')
        package['fixed_reference'](frozen, aar, expected)
        print('PASS_CONTENT_TYPE_REAL_AAR_FULL_JAVAC_REBUILD', expected, flush=True)
        # New source requires its original five JUnit cases, not prior test
        # credit. Use the normal pinned resolver; no repeated HEAD/direct GET.
        owned = work / 'fixed-gradle-deps'
        owned.mkdir()
        deps['prepare_robolectric'](src, env, owned, cache_only=deps['limited'](env))
        deps['verify_sdk'](env)
        position['selection_helper'](src)['configure_runtime'](root)
        helper(src, 'prepare-jacoco-agent')['prepare'](src, root, env, deadline,
                                                     position, 'lib-exoplayer')
        adopter['verify'](src, root, work, aars, dict(env, FINGMI_GRADLE_OFFLINE='1'),
                          deadline, producer, position, state)
        package['fixed_reference'](frozen, aar, expected)
        print('SCOPED_CONTENT_TYPE_LIBRARY_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3, 'usage: verify-content-type-library.py <candidate> <scratch-parent>')
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), dict(os.environ))
