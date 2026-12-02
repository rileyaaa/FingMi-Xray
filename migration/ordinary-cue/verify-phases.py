#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Bind ordinary cue to the actual cumulative Exo compiler and AAR writer.

Capture the existing presentation assembly, then consume that exact AAR and
raw compiler tree. The shared phase proof covers all raw/packed
classes; the unchanged embedded proof independently accounts for the actual
TextRenderer SOURCE typedef. Neither is a normalized comparison.
"""
import hashlib
from pathlib import Path
import runpy

MODULE = 'lib-exoplayer'
EXO = 'androidx/media3/exoplayer/'
JAVA = 'libraries/exoplayer/src/main/java/'
OLD_OWNERS = {EXO + n for n in ('text/TextRenderer', 'ExoPlayerImpl',
              'ExoPlayerImplInternal', 'text/SecondaryTextOutput',
              'libass/LibassSubtitleController')}
NEW_OWNERS = {EXO + 'text/' + n for n in ('OrdinaryCueDispatch', 'OwnedTextOutput')}
PROOF = '55488fccd248290f06bf74e7ec96c6d039160959'
PHASES = 'd02fcd3d4fc1da14f274762b41451e642955cb6f'
PACKAGE = 'b81865f1ffddeb67bdb58d51aef88b28cb300086'


def require(ok, why):
    if not ok:
        raise RuntimeError('ordinary cue phase handoff: ' + why)


def fixed(src, path, oid):
    p = src / path
    require(p.is_file() and p.resolve() == p, 'fixed proof path ' + path)
    raw = p.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == oid,
            'fixed proof identity ' + path)
    return p


def helpers(src, scratch):
    proof = runpy.run_path(str(fixed(src, 'migration/libass-state/single-exo-proof.py',
                                     PROOF)))['load'](src, scratch)
    phases = runpy.run_path(str(fixed(src, 'migration/exo-decoder/verify-agp-phases.py', PHASES)))
    package = runpy.run_path(str(fixed(src, 'migration/embedded-transcript/verify-package.py', PACKAGE)))
    return proof, phases, package


def source_identity(root, owners):
    require(owners in (OLD_OWNERS, OLD_OWNERS | NEW_OWNERS), 'fixed owner inventory')
    rows = {}
    for owner in sorted(owners):
        p = root / (JAVA + owner + '.java')
        require(p.is_file() and p.resolve() == p, 'actual owner source ' + owner)
        rows[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return rows


def check_handoff(root, aar, state, owners, sha):
    require(state['aar'] == aar and state['root'] == root
            and state['owners'] == owners and aar.is_file() and aar.resolve() == aar
            and sha(aar) == state['aar_sha256'], 'same-task AAR container identity')
    require(source_identity(root, owners) == state['sources'],
            'cumulative owner source changed after real JavaCompile')


def assemble(src, root, work, aar, env, deadline, producer, command, folder, owners, label, sha):
    folder.mkdir()
    proof, phases, package = helpers(src, folder)
    witness = {phases['OUTER'].removesuffix('.class')}
    require(witness.isdisjoint(owners), 'packaging witness overlaps cue owners')
    sources = source_identity(root, owners)
    initial = sha(aar)
    # The decoder helper's complete raw/transform/pack maps cover every class.
    # Its *family* policy is confined to its own fixed MediaCodecRenderer
    # witness. The cue owners get a separate, equally strict TextRenderer
    # policy from the embedded helper, with the very same real tasks.
    script, captures, phase, trace = phases['install'](root, folder, proof, witness)
    bundle = package['capture'](root, folder, {MODULE: owners}, {MODULE: aar})
    tasks = [item for task in ('compileReleaseJavaWithJavac', 'extractReleaseAnnotations',
             'syncReleaseLibJars', 'bundleReleaseAar') for item in (':' + MODULE + ':' + task, '--rerun')]
    producer['run_step'](label, command + ['--no-build-cache',
        '--init-script', script, '--init-script', phase, '--init-script', bundle,
        *tasks, ':' + MODULE + ':assembleRelease'], root, env, work / 'logs', deadline, 600)
    state = {'root': root, 'aar': aar, 'owners': set(owners), 'sources': sources,
             'folder': folder, 'captures': captures, 'trace': trace,
             'initial_sha256': initial, 'aar_sha256': sha(aar)}
    check_handoff(root, aar, state, owners, sha)
    package['verify_bundle'](folder, MODULE, root, aar, initial)
    print('ORDINARY_CUE_SAME_TASK_CAPTURE', label, initial, state['aar_sha256'],
          'NO_BASELINE_REBUILD_OR_AAR_REPLACEMENT', flush=True)
    return state


def collect(root, aar, env, ops, state, owners, proof, phases, package, label, sha):
    check_handoff(root, aar, state, owners, sha)
    archive = ops['archive'](aar)
    # Emit the actual first difference, even if the subsequent proof fails.
    raw, packed = phases['snapshot'](root, aar, proof, ops, owners,
                                     label + '-cue-family')
    witness = {phases['OUTER'].removesuffix('.class')}
    witness_raw, witness_packed = phases['snapshot'](
        root, aar, proof, ops, witness, label + '-packaging-witness')
    phase = phases['validate_renderer_witness'](state['trace'], witness_raw, witness_packed)
    config = proof['load_capture'](state['captures'], MODULE, root, Path(env['ANDROID_HOME']))
    require(set(state['sources']) <= set(config['sources']), 'actual Javac owner membership')
    siblings, raw_jar = phases['raw_sibling_archive'](
        root, aar, config, phase, archive[1][0], label)
    phases['equal'](label + '-cue-disk-to-same-task-raw',
        raw, {n: siblings[n] for n in proof['family'](siblings, owners)})
    phases['equal'](label + '-cue-aar-to-same-task-pack',
        packed, {n: phase['packOutputAll'][n] for n in proof['family'](phase['packOutputAll'], owners)})
    package['verify_bundle'](state['folder'], MODULE, root, aar, state['initial_sha256'])
    check_handoff(root, aar, state, owners, sha)
    return archive, config, phase, siblings, raw_jar


def verify_family(state, owners, archive, replay, raw, proof, package):
    # Independent javac bytes are compared with the real RAW family, not with
    # the transformed class. The separate installed AGP replay must then
    # exactly match the ACTUAL classes.jar in the original AAR container.
    packaged, observed = package['verify'](
        state['folder'], MODULE, owners, archive, replay, proof)
    require(observed == raw, 'independent and complete same-task raw maps differ')
    require(package['TYPEDEF'] in raw and package['TYPEDEF'] not in packaged,
            'fixed TextRenderer typedef phase evidence missing')
    entries = proof['class_bytes'](archive[0])
    require(packaged == {n: entries[n] for n in proof['family'](entries, owners)},
            'actual packed cue family byte identity')
    return packaged
