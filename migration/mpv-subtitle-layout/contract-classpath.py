#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Use real, verified dependencies for the separate strict JVM AAR contract."""
import copy
import json
from pathlib import Path
import tempfile

MODULE = 'lib-mpvplayer'


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV layout contract inputs: ' + why)


def inputs(proof, config, root, sdk, label):
    # The production replays still use the unchanged complete Gradle
    # classpath, including a proved NO-SOURCE slot. Only this separate JVM
    # contract needs a classpath containing actual class providers.
    cp, boot = proof['verified_paths'](config, root, MODULE, sdk, label)
    require(list(map(str, cp)) == config['classpath'] and
            list(map(str, boot)) == config['bootstrap'], 'ordered capture changed')
    absent = [i for i, row in enumerate(config['classpathEvidence']) if row['kind'] == 'absent']
    actual = list(cp)
    if absent:
        expected = root / ('libraries/mpvplayer/buildout/intermediates/built_in_kotlinc/'
                           'release/compileReleaseKotlin/classes')
        k = config['kotlin']
        require(len(absent) == 1 and cp[absent[0]] == expected and
                k['task'] == ':lib-mpvplayer:compileReleaseKotlin' and
                k['executed'] is True and k['skipped'] is True and k['noSource'] is True and
                k['skipMessage'] == 'NO-SOURCE' and k['failure'] is None and
                not k['kotlinSources'] and str(expected) in k['outputs'] and
                not expected.exists() and not expected.is_symlink(), 'unproved absent output slot')
        i = absent[0]
        actual = cp[:i] + cp[i+1:]
        require(actual[:i] + [expected] + actual[i:] == cp, 'contract projection drift')
        print('MPV_LAYOUT_CONTRACT_EXACT_NO_SOURCE_SLOT', json.dumps({
            'task': k['task'], 'index': i, 'path': str(expected),
            'original_count': len(cp), 'contract_count': len(actual),
            'actual_compiler_classpath_preserved': True}, sort_keys=True), flush=True)
    require(actual and all(p.exists() and not p.is_symlink() for p in (*actual, *boot)),
            'missing or linked contract class provider')
    return actual, boot


def selftest(proof):
    # Synthetic filesystem evidence only; actual task evidence is mandatory
    # in adoption. The original proof runs before every projection.
    with tempfile.TemporaryDirectory(prefix='mpv-layout-inputs-') as tmp:
        root = Path(tmp).resolve()
        sdk = root / 'sdk'
        dep = root / 'dependency.jar'
        other = root / 'second.jar'
        absent = root / ('libraries/mpvplayer/buildout/intermediates/built_in_kotlinc/'
                         'release/compileReleaseKotlin/classes')
        boot = [sdk / 'platforms/android-36/android.jar', sdk / 'build-tools/36.0.0/core-lambda-stubs.jar']
        for p in (dep, other, *boot):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(p.name.encode())
        observe = proof['observe_path']
        cfg = {'task': ':lib-mpvplayer:compileReleaseJavaWithJavac',
               'classpath': list(map(str, (dep, absent, other))), 'bootstrap': list(map(str, boot)),
               'classpathEvidence': [observe(str(p)) for p in (dep, absent, other)],
               'bootstrapEvidence': [observe(str(p)) for p in boot],
               'kotlin': {'task': ':lib-mpvplayer:compileReleaseKotlin', 'executed': True,
                          'skipped': True, 'noSource': True, 'skipMessage': 'NO-SOURCE',
                          'failure': None, 'outputs': [str(absent)], 'kotlinSources': []}}
        frozen = copy.deepcopy(cfg)
        require(inputs(proof, cfg, root, sdk, 'fixture-no-source') == ([dep, other], boot)
                and cfg == frozen and not absent.exists(), 'NO-SOURCE projection fixture')
        absent.mkdir(parents=True)
        (absent / 'Real.class').write_bytes(b'present-output-fixture')
        present = copy.deepcopy(cfg)
        present['classpathEvidence'][1] = observe(str(absent))
        present['kotlin'].update(skipped=False, noSource=False, skipMessage=None,
                                 kotlinSources=['/fixture/Real.kt'])
        require(inputs(proof, present, root, sdk, 'fixture-present-output') == ([dep, absent, other], boot),
                'real Kotlin output must be preserved')
        failures = 0
        def rejects(candidate, label):
            nonlocal failures
            try:
                inputs(proof, candidate, root, sdk, label)
            except RuntimeError:
                failures += 1
                return
            raise RuntimeError('MPV layout contract mutant accepted: ' + label)
        rejects(cfg, 'fixture-output-appeared')
        (absent / 'Real.class').unlink()
        absent.rmdir()
        for key, value in (('noSource', False), ('executed', False), ('skipped', False),
                           ('skipMessage', 'UP-TO-DATE'), ('failure', 'failed'), ('outputs', []),
                           ('kotlinSources', ['/fixture/Real.kt']), ('task', ':lib-ui:compileReleaseKotlin')):
            mutant = copy.deepcopy(cfg)
            mutant['kotlin'][key] = value
            rejects(mutant, 'fixture-' + key)
        mutant = copy.deepcopy(cfg)
        mutant['classpathEvidence'][0], mutant['classpathEvidence'][2] = (
            mutant['classpathEvidence'][2], mutant['classpathEvidence'][0])
        rejects(mutant, 'fixture-order-drift')
        dep.write_bytes(b'changed')
        rejects(cfg, 'fixture-dependency-bytes-drift')
        dep.unlink()
        mutant = copy.deepcopy(cfg)
        mutant['classpathEvidence'][0] = observe(str(dep))
        rejects(mutant, 'fixture-missing-real-dependency')
        dep.write_bytes(dep.name.encode())
        boot[0].unlink()
        mutant = copy.deepcopy(cfg)
        mutant['bootstrapEvidence'][0] = observe(str(boot[0]))
        rejects(mutant, 'fixture-missing-sdk')
        boot[0].write_bytes(boot[0].name.encode())
        rejects(present, 'fixture-real-Kotlin-output-disappeared')
        require(failures == 14, 'fixture count')
        print('PASS_MPV_LAYOUT_CONTRACT_INPUT_SELFTEST', 2, failures, flush=True)
