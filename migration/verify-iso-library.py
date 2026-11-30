#!/usr/bin/env python3
"""Real scoped ISO production AAR build; never a full build or Android runtime test."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import time

PINS = {
    'migration/build-media-java.py': 'acd1a17a7bf85c05d530950366e7ba16ffef3e54',
    'migration/native-media-source.json': '81a7f4e07dfae4d373e865c1dcf7d20d51d76385',
    'migration/media-java-source.json': '60ab9031f281f04d805323e8f396603d3b02e3bb',
    'migration/build-native-producer.py': 'a96360f763cd54fbe8b30da29d2da7b20d82ec6e',
    'migration/adopt-media-source-ports.py': 'dedbaaf88aafc2cbcc871a47b5c7bedd1c4d8561',
    'migration/adopt-audio-source-port.py': 'c822938157278258e33a7e84fde16676d9083d5b',
    'migration/adopt-iso-disc-preparation.py': 'ef1a208c85e4fca6d2e1cbedfbc73efb6a7ab773',
    'migration/libass-state/verify-class-delta.py': '88d9a7378ef3b3e5a5f068fa94132267c60d5e58',
    'migration/iso-library/payload-audit.py': 'd428a71713bb42b0260fac4a416be1bdbcd6045c',
    'migration/iso-library/IsoEditionAarContract.java': '23f1229a6f6d8687f116d7c030d9a2d651ebf9bf',
    'LICENSE.md': 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7',
}
EXCLUDED = ('decoder_ffmpeg', 'mpvplayer')
MODULES = ('common', 'database', 'datasource', 'datasource_okhttp', 'ui_danmaku',
           'container', 'decoder', 'extractor', 'exoplayer')
JAVA = 'libraries/exoplayer/src/main/java/'
PKG = 'androidx/media3/exoplayer/'
FACTORY = JAVA + PKG + 'source/DefaultMediaSourceFactory.java'
SOURCE = JAVA + PKG + 'source/iso/IsoMediaSource.java'
FACTORY_BASE = '5f4f23d57f52713fe6692033e80a1bb782bc668b'
FACTORY_RESULT = 'ed4a5b4e3a0092324c2464a42c0d5c625178dda5'
OLD = {FACTORY[len(JAVA):-5], SOURCE[len(JAVA):-5]}
TEST = 'androidx.media3.exoplayer.source.iso.IsoEditionAarContract'


def require(ok, why):
    if not ok:
        raise RuntimeError('scoped ISO library: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fixed(src, name, oid=None):
    p = src / name
    require(p.is_file() and p.resolve() == p and not p.is_symlink()
            and blob(p.read_bytes()) == (oid or PINS[name]), 'identity ' + name)
    return p


def helper(src, name):
    return runpy.run_path(str(fixed(src, name)))


def plan(src):
    base = json.loads(fixed(src, 'migration/native-media-source.json').read_bytes())
    old = json.loads(fixed(src, 'migration/media-java-source.json').read_bytes())
    require(base['commit'] == old['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and base['tree'] == old['tree'] == 'b7a4d78a2168bd5065034d37a242b7e51785ea4e'
            and base['license_blob'] == old['license_blob']
            and base['patches'] == old['patches'] and base['test_blob'] == old['test_blob'],
            'fixed source provenance')
    rows = [r for r in base['files'] if not r['path'].startswith(
        tuple('libraries/' + m + '/' for m in EXCLUDED))]
    mods = [m for m in base['modules'] if m['dir'] not in EXCLUDED]
    by_path = {r['path']: r for r in rows}
    require(tuple(m['dir'] for m in mods) == MODULES
            and len(rows) == len(by_path) == 1159
            and sum(r['bytes'] for r in rows) == 11719892
            and all(by_path.get(r['path']) == r for r in old['files'])
            and all(not r['path'].endswith(('.so', '.a', '.aar', '.apk', '.dll'))
                    and '/jni/' not in r['path'] and '/jniLibs/' not in r['path']
                    for r in rows), 'source selection closure')
    return dict(base, files=rows, modules=mods)


def project(root, row):
    p = fixed(root, row['path'], row['base'])
    raw = p.read_bytes()
    for old, new in row['edits']:
        a, b = old.encode(), new.encode()
        require(a and raw.count(a) == 1, 'source anchor ' + row['path'])
        raw = raw.replace(a, b, 1)
    require(blob(raw) == row['result'], 'source output ' + row['path'])
    return p, raw


def inventory(root, selection, ops, label, historical=False):
    result, seen = {}, set()
    for module in selection['modules']:
        name = module['name']
        files = list((root / 'libraries' / module['dir'] / 'buildout/outputs/aar').glob(name + '-release.aar'))
        require(len(files) == 1 and files[0].resolve() == files[0], 'actual AAR ' + name)
        p = files[0]
        arc = ops['archive'](p)
        classes, _, payload = arc[1]
        require(not seen.intersection(classes)
                and not any(n.endswith(('.so', '.a', '.apk', '.aar', '.dll')) for n in payload),
                'duplicate class or unexpected native payload ' + name)
        if module.get('required_class'):
            require(module['required_class'] in classes, 'required class ' + name)
        if historical and module.get('historical_aar_sha256'):
            require(sha(p) == module['historical_aar_sha256'], 'historical fixed AAR drift ' + name)
        seen.update(classes)
        result[name] = (p, sha(p), arc)
        print('SCOPED_ISO_AAR', label, name, p.stat().st_size, result[name][1], len(classes), flush=True)
    return result


def unchanged(before, after, changed):
    require(set(before) == set(after)
            and all(before[n][0] == after[n][0] for n in before)
            and all(before[n][1] == after[n][1] for n in before if n not in changed),
            'unrelated AAR identity drift')


def main(src, scratch, env):
    for path in PINS:
        fixed(src, path)
    media = helper(src, 'migration/build-media-java.py')
    producer = helper(src, 'migration/build-native-producer.py')
    ports = helper(src, 'migration/adopt-media-source-ports.py')
    ops = helper(src, 'migration/adopt-audio-source-port.py')
    adopter = helper(src, 'migration/adopt-iso-disc-preparation.py')
    payload = helper(src, 'migration/iso-library/payload-audit.py')
    full_rows = adopter['preflight'](src)
    require(len(full_rows) == 1 and full_rows[0]['path'] == FACTORY, 'fixed host factory route')
    factory = dict(full_rows[0], base=FACTORY_BASE, result=FACTORY_RESULT)
    playback = adopter['playback_project'](src)
    iso_row, additions = playback['exo_inputs'](src)
    additions[JAVA + PKG + 'iso/IsoDiscPreparation.java'] = adopter['files'](src)[adopter['SOURCE']].read_bytes()
    require(len(additions) == 3 and len(adopter['ADDED']) == 5, 'production source additions')
    selection = plan(src)
    sdk = Path(env['ANDROID_HOME']) / 'platforms/android-36'
    require((sdk / 'android.jar').is_file() and re.search(
        r'(?m)^AndroidVersion\.ApiLevel\s*=\s*36\s*$', (sdk / 'source.properties').read_text()),
        'preinstalled compile SDK36 absent or wrong')
    print('SCOPED_ISO_COMPILE_SDK36_JAR', sha(sdk / 'android.jar'), flush=True)
    step = producer['run_step']
    with tempfile.TemporaryDirectory(prefix='fingmi-iso-library-', dir=scratch) as tmp:
        work = Path(tmp).resolve()
        root, logs = work / 'media', work / 'logs'
        root.mkdir()
        logs.mkdir()
        deadline = time.monotonic() + 1700
        acquire = min(deadline, time.monotonic() + 420)
        rows = selection['files']
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for i in range(0, len(rows), 8):
                require(time.monotonic() < acquire, 'source acquisition deadline')
                list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+8]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                == {r['path'] for r in rows}
                and blob((root / 'LICENSE').read_bytes()) == selection['license_blob'],
                'source tree or license drift')
        media['configure'](root, selection, src / 'migration/DanmakuTimelineSnapshotTest.java')
        require(not (root / 'app').exists(), 'unexpected app build')
        print('SCOPED_ISO_FIXED_SOURCE', len(rows), 11719892, len(MODULES), flush=True)
        # The existing production-only configuration is used unchanged. This
        # lane never claims any JUnit/SDK28/SDK36 instrumented-runtime result.
        step('iso-library-original-assemble', ports['command'](env) + [
            ':' + m['name'] + ':assembleRelease' for m in selection['modules']],
            root, env, logs, deadline, 720)
        before = inventory(root, selection, ops, 'original', historical=True)
        original, _, stable = ports['iso_sources'](root)
        require(blob(original.encode()) == ports['ISO_BEFORE'], 'fixed original ISO source')
        ports['install_iso'](root, src, stable, ports['ISO_AFTER'])
        offline = dict(env, FINGMI_GRADLE_OFFLINE='1')
        step('iso-library-uri-assemble', ports['command'](offline) + [
            ':lib-datasource:assembleRelease', ':lib-exoplayer:assembleRelease'],
            root, offline, logs, deadline, 420)
        uri = inventory(root, selection, ops, 'uri')
        unchanged(before, uri, {'lib-datasource', 'lib-exoplayer'})
        ops['delta'](before['lib-datasource'][2][1], uri['lib-datasource'][2][1],
                     {'androidx/media3/datasource/IsoUri.class'}, set())
        ops['delta'](before['lib-exoplayer'][2][1], uri['lib-exoplayer'][2][1],
                     set(), {SOURCE[len(JAVA):-5] + '.class'})
        print('PASS_SCOPED_ISO_REAL_URI_AAR_EXACT_DELTA', flush=True)
        # Keep the factory's original non-ISO branches in this independent
        # lane. The full lane still uses its own later Libass-aware base.
        writes = dict([project(root, factory), project(root, iso_row)])
        saved = []
        for p in writes:
            q = work / 'original' / p.relative_to(root)
            q.parent.mkdir(parents=True, exist_ok=True)
            q.write_bytes(p.read_bytes())
            saved.append(q)
        for path, raw in additions.items():
            p = root / path
            require(not p.exists() and not p.is_symlink(), 'new source collision ' + path)
            p.parent.mkdir(parents=True, exist_ok=True)
            require(p.parent.resolve() == p.parent, 'addition parent')
            writes[p] = raw
        proof_bytes = fixed(src, 'migration/libass-state/verify-class-delta.py').read_bytes()
        a = b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',))"
        b = b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-exoplayer',))"
        require(proof_bytes.count(a) == 1, 'proof scope enumeration')
        proof_file = work / 'proof.py'
        proof_file.write_bytes(proof_bytes.replace(a, b))
        proof = runpy.run_path(str(proof_file))
        exo = uri['lib-exoplayer']
        uri_bytes = payload['snapshot'](exo[0], exo[1])
        proof['intermediate_family'](root, exo[0], exo[2][1][0], OLD, 'iso-library-before')
        for p, raw in writes.items():
            p.write_bytes(raw)
        script, captures = proof['capture_script'](root, work, modules=('lib-exoplayer',))
        step('iso-library-owner-assemble', ports['command'](offline) + [
            '--no-build-cache', '--init-script', script, ':lib-exoplayer:assembleRelease'],
            root, offline, logs, deadline, 480)
        final = inventory(root, selection, ops, 'owner')
        unchanged(uri, final, {'lib-exoplayer'})
        new = final['lib-exoplayer']
        owners = {p.relative_to(root / JAVA).as_posix().removesuffix('.java') for p in writes}
        require(owners == adopter['OWNERS'], 'exact owner family')
        added = adopter['ADDED']

        def compare_payload(label, artifact):
            count = payload['report'](label, uri_bytes, payload['snapshot'](artifact[0], artifact[1]))
            require(bool(count) == (exo[2][1][1:] != artifact[2][1][1:]),
                    'byte evidence and strict archive inventory disagree')
            return count

        def exact_replay(artifact, captured, folder, label):
            config = proof['load_capture'](captured, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
            require(all(str(p) in config['sources'] for p in writes), 'actual JavaCompile input inventory')
            def family(arc):
                classes = proof['class_bytes'](arc[0])
                return {n: classes[n] for n in proof['family'](classes, owners)}
            old_family, new_family = family(exo[2]), family(artifact[2])
            for suffix, paths, actual in (
                ('original-replay', saved, old_family),
                ('projected-replay', list(writes), new_family)):
                replay = proof['source_replay'](label + '-' + suffix, config, paths, exo[2][0], owners,
                    folder, offline, step, logs, deadline, root, 'lib-exoplayer')
                require(replay == actual, 'independent source replay ' + suffix)
            require(set(new_family) == set(old_family) | added and added.isdisjoint(old_family),
                    'exact owner class additions')
            changed = {n for n in old_family if old_family[n] != new_family[n]}
            require({n + '.class' for n in OLD} <= changed, 'missing factory/source byte change')
            old_classes, new_classes = exo[2][1][0], artifact[2][1][0]
            require(set(old_classes).isdisjoint(added)
                    and set(new_classes) == set(old_classes) | added
                    and {n for n in old_classes if old_classes[n] != new_classes[n]} == changed,
                    'unexpected class delta before payload comparison')
            proof['intermediate_family'](root, artifact[0], new_classes, owners, label)
            return changed

        mismatch = compare_payload('owner-incremental', new)
        changed = exact_replay(new, captures, work, 'iso-library')
        if mismatch:
            # A single controlled same-source clean build distinguishes stale
            # incremental outputs from persistent generated/payload changes.
            # Never strip/rewrite the AAR, relax the delta, or accept nested ZIP
            # layout equivalence as byte equality.
            incremental_classes = new[2][1][0]
            clean_work = work / 'clean-owner'
            clean_work.mkdir()
            step('iso-library-owner-clean', ports['command'](offline) +
                ['--no-build-cache', ':lib-exoplayer:clean'], root, offline, logs, deadline, 120)
            require(not new[0].exists() and all(p.read_bytes() == raw for p, raw in writes.items()),
                    'clean did not remove output or changed source')
            clean_script, clean_captures = proof['capture_script'](root, clean_work, modules=('lib-exoplayer',))
            step('iso-library-owner-clean-assemble', ports['command'](offline) +
                ['--no-build-cache', '--init-script', clean_script, ':lib-exoplayer:assembleRelease'],
                root, offline, logs, deadline, 480)
            final = inventory(root, selection, ops, 'owner-clean')
            unchanged(uri, final, {'lib-exoplayer'})
            new = final['lib-exoplayer']
            clean_mismatch = compare_payload('owner-clean', new)
            require(new[2][1][0] == incremental_classes, 'clean build changed class bytes')
            require(exact_replay(new, clean_captures, clean_work, 'iso-library-clean') == changed,
                    'clean build changed exact replay delta')
            print('SCOPED_ISO_PAYLOAD_CLEAN_CONTROL', mismatch, clean_mismatch,
                  'PERSISTENT_DELTA' if clean_mismatch else 'STRICT_BYTES_RESTORED', flush=True)
        ops['delta'](exo[2][1], new[2][1], added, changed)
        require(all(p.read_bytes() == raw for p, raw in writes.items()), 'source drift')
        print('PASS_SCOPED_ISO_REAL_OWNER_AAR_EXACT_REPLAY', json.dumps(sorted(added)),
              json.dumps(sorted(changed)), new[1], flush=True)
        # No Android stubs, no production source in this javac invocation.
        jar = work / 'actual-exoplayer-classes.jar'
        jar.write_bytes(new[2][0])
        classes = work / 'owner-contract-classes'
        classes.mkdir()
        java = Path(env['JAVA_HOME']) / 'bin'
        test = fixed(src, 'migration/iso-library/IsoEditionAarContract.java')
        step('iso-library-owner-contract-compile', [java / 'javac', '--release', '8',
            '-encoding', 'UTF-8', '-Xlint:all,-options', '-Werror', '-implicit:none',
            '-sourcepath', '', '-cp', jar, '-d', classes, test],
            work, offline, logs, deadline, 60)
        require({p.relative_to(classes).as_posix() for p in classes.rglob('*.class')}
                == {TEST.replace('.', '/') + '.class'}, 'contract recompiled production class')
        label = 'iso-library-owner-contract-run'
        step(label, [java / 'java', '-cp', os.pathsep.join(map(str, (classes, jar))), TEST],
             work, offline, logs, deadline, 30)
        require((logs / (label + '.log')).read_text().strip()
                == 'PASS_ISO_EDITION_OWNER_AAR_JVM 17', 'actual AAR owner contract')
        require(all(sha(v[0]) == v[1] for v in final.values()), 'AAR changed during contract')
        print('PASS_SCOPED_ISO_LIBRARY_ONLY_NO_ANDROID_RUNTIME_NAVIGATION_FULL_HOST_OR_APK', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3, 'usage: verify-iso-library.py <candidate> <scratch-parent>')
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), dict(os.environ))
