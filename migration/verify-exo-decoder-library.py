#!/usr/bin/env python3
"""Independent real Exo decoder AAR adoption and bounded dependency readiness check."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.request

PINS = {
    'migration/verify-iso-library.py': 'e6ecae46afa902b4189271d269e77f30d2de4518',
    'migration/build-media-java.py': 'acd1a17a7bf85c05d530950366e7ba16ffef3e54',
    'migration/build-native-producer.py': '7e7de0fde8ec88918cc2be2c260ec64fa1070acf',
    'migration/adopt-audio-source-port.py': 'c822938157278258e33a7e84fde16676d9083d5b',
    'migration/adopt-exo-decoder.py': '750b2e52a3bab02270a1072933f66776e8f10cf2',
    'migration/adopt-libass-position.py': '70bdcc9d4fa53ad26a61c2e47cb9fe2142a168ed',
    'migration/prepare-gradle-deps.py': '651d634ac0565d781fa525f06d802d52b453c6c1',
    'migration/probe-fixed-dependencies.py': 'cd7f3e59249073bba178cafb77a564b47c1790d9',
    'migration/prepare-host-test-closure.py': '98212fc17f8eed08779a88886bc06f2dc51906b6',
    'migration/prepare-jacoco-agent.py': 'b9ef646f38ceaccd61a1345c1aae0388c6ebb436',
    'migration/mpv-decoder/DecoderMode.java': '3422b3d57144be00e2d592ebbe99d046d861198f',
}
SDK_BYTES = (106130412, 213431622)


def require(ok, why):
    if not ok:
        raise RuntimeError('scoped Exo decoder: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fixed(src, name):
    p = src / name
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == PINS[name],
            'fixed identity ' + name)
    return p


def helper(src, name):
    return runpy.run_path(str(fixed(src, 'migration/' + name + '.py')))


def audit_cache(src, env, deps, probe):
    # Read only the actual normal Gradle cache. No seed, repair, or import.
    cache = Path(env.get('GRADLE_USER_HOME', str(Path.home() / '.gradle'))).resolve() / 'caches/modules-2/files-2.1'
    rows = {r[0]: r for r in probe['ROWS'] if r[0].startswith((
        'org.nanohttpd:', 'org.apache.commons:', 'org.robolectric:android-all-instrumented:'))}
    pins = dict(deps['PUBLISHED_SHA256'])
    pins.update(helper(src, 'prepare-host-test-closure')['PINS'])
    agent = helper(src, 'prepare-jacoco-agent')
    rows[agent['COORD']] = (agent['COORD'], probe['CENTRAL'],
                            ('sha256', agent['POM_SHA']), agent['SHA'], None)
    for coord, pin in pins.items():
        rows.setdefault(coord, (coord, probe['CENTRAL'], None, pin, None))
    for row in rows.values():
        probe['cache_file'](cache, row, 'jar')
        probe['cache_file'](cache, row, 'pom')
    cached = deps['cached_sdk_inputs'](env, allow_missing=True)
    for coord, expected in zip(deps['SDKS'], SDK_BYTES):
        if coord in cached:
            require(cached[coord][0] == expected, 'instrumented SDK size ' + coord)
    missing = [c for c in deps['SDKS'] if c not in cached]
    print('SCOPED_EXO_DECODER_INSTRUMENTED_SDK_MISSING', json.dumps(missing), flush=True)
    # At most one HEAD per missing SDK, same official origin, no redirects
    # or body requests. Stop on any failure, including rate limits. A 200
    # with correct size is metadata only, never byte or Gradle resolution proof.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
        probe['NoRedirect'](), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    stop = deps['limited'](env)
    for coord in missing:
        expected = SDK_BYTES[deps['SDKS'].index(coord)]
        group, artifact, version, stem = probe['names'](coord)
        url = probe['CENTRAL'] + group.replace('.', '/') + '/' + artifact + '/' + version + '/' + stem + '.jar'
        result = dict(coordinate=coord, expected_bytes=expected, method='HEAD', http=None,
                      bytes_verified=False, downloaded_bytes=0)
        if stop:
            result['result'] = 'NOT_RUN_AFTER_LIMIT_OR_FAILURE'
        else:
            try:
                req = urllib.request.Request(url, method='HEAD', headers={
                    'User-Agent': 'FingMi-fixed-dependency-probe/1', 'Accept-Encoding': 'identity'})
                with opener.open(req, timeout=8) as response:
                    result.update(http=response.status, content_length=response.headers.get('Content-Length'))
                    ok = response.status == 200 and result['content_length'] == str(expected)
                    result['result'] = 'METADATA_SIZE_MATCH_ONLY' if ok else 'HTTP_OR_LENGTH_MISMATCH'
                    stop = not ok
            except urllib.error.HTTPError as exc:
                result.update(http=exc.code, result='HTTP_' + str(exc.code))
                exc.close()
                stop = True
                if result['http'] == 429:
                    env['FINGMI_GRADLE_OFFLINE'] = '1'
                    print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)
            except (OSError, ValueError) as exc:
                result.update(result='NETWORK_ERROR', error_type=type(exc).__name__)
                stop = True
        print('SCOPED_EXO_DECODER_SDK_HEAD', json.dumps(result, sort_keys=True), flush=True)
    return missing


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
                'duplicate class or native payload ' + name)
        if module.get('required_class'):
            require(module['required_class'] in classes, 'required class ' + name)
        if historical and module.get('historical_aar_sha256'):
            require(sha(p) == module['historical_aar_sha256'], 'historical fixed AAR drift ' + name)
        seen.update(classes)
        result[name] = (p, sha(p), arc)
        print('SCOPED_EXO_DECODER_AAR', label, name, p.stat().st_size, result[name][1], len(classes), flush=True)
    return result


def main(src, scratch, env):
    for path in PINS:
        fixed(src, path)
    iso = helper(src, 'verify-iso-library')
    media = helper(src, 'build-media-java')
    producer = helper(src, 'build-native-producer')
    ops = helper(src, 'adopt-audio-source-port')
    adopter = helper(src, 'adopt-exo-decoder')
    position = helper(src, 'adopt-libass-position')
    deps = helper(src, 'prepare-gradle-deps')
    probe = helper(src, 'probe-fixed-dependencies')
    rows = adopter['preflight'](src)
    selection = iso['plan'](src)
    by_path = {r['path']: r for r in selection['files']}
    require(all(by_path[row['path']]['blob'] == row['base'] for row in rows),
            'original upstream decoder row identity')
    sdk = Path(env['ANDROID_HOME']) / 'platforms/android-36'
    require((sdk / 'android.jar').is_file() and re.search(
        r'(?m)^AndroidVersion\.ApiLevel\s*=\s*36\s*$', (sdk / 'source.properties').read_text()),
        'fixed compile SDK36 missing')
    print('SCOPED_EXO_DECODER_COMPILE_SDK36_JAR', sha(sdk / 'android.jar'), flush=True)
    step = producer['run_step']
    command = position['font_helper'](src)['command']
    with tempfile.TemporaryDirectory(prefix='fingmi-exo-decoder-', dir=scratch) as tmp:
        work = Path(tmp).resolve()
        root, logs = work / 'media', work / 'logs'
        root.mkdir()
        logs.mkdir()
        deadline = time.monotonic() + 2100
        # Always report the dependency inventory even when production fails.
        try:
            acquire = min(deadline, time.monotonic() + 420)
            selected = selection['files']
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                for i in range(0, len(selected), 8):
                    require(time.monotonic() < acquire, 'source acquisition deadline')
                    list(pool.map(lambda row: media['retrieve'](root, row), selected[i:i+8]))
            require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                    == {r['path'] for r in selected}
                    and blob((root / 'LICENSE').read_bytes()) == selection['license_blob'],
                    'source/license closure')
            media['configure'](root, selection, src / 'migration/DanmakuTimelineSnapshotTest.java')
            require(not (root / 'app').exists(), 'unexpected app build')
            print('SCOPED_EXO_DECODER_FIXED_SOURCE', len(selected), len(selection['modules']), flush=True)
            step('exo-decoder-baseline-assemble', command(env) + [
                ':' + m['name'] + ':assembleRelease' for m in selection['modules']],
                root, env, logs, deadline, 720)
            before = inventory(root, selection, ops, 'original', historical=True)
            enum = root / adopter['COMMON']
            require(enum.parent.resolve() == enum.parent and not enum.exists(), 'common enum collision')
            with enum.open('xb') as out:
                out.write(fixed(src, 'migration/mpv-decoder/DecoderMode.java').read_bytes())
            offline = dict(env, FINGMI_GRADLE_OFFLINE='1')
            step('exo-decoder-common-enum-assemble', command(offline) + ['--no-build-cache',
                ':lib-common:assembleRelease'], root, offline, logs, deadline, 420)
            common = inventory(root, selection, ops, 'common-enum')
            iso['unchanged'](before, common, {'lib-common'})
            ops['delta'](before['lib-common'][2][1], common['lib-common'][2][1],
                         {'androidx/media3/common/DecoderMode.class'}, set())
            require(blob(enum.read_bytes()) == adopter['COMMON_BLOB'], 'common enum source drift')
            print('PASS_SCOPED_EXO_DECODER_COMMON_REAL_AAR_DELTA', flush=True)
            aars = {n: row[0] for n, row in common.items()}
            state = adopter['adopt'](src, root, work, aars, offline, deadline, producer, position,
                                     {'shas': {n: row[1] for n, row in common.items()}}, scoped_base=True)
            after = inventory(root, selection, ops, 'decoder-adopted')
            iso['unchanged'](common, after, {'lib-exoplayer'})
            require(state['shas'] == {n: row[1] for n, row in after.items()}, 'adopter AAR identity')
            print('PASS_SCOPED_EXO_DECODER_PRODUCTION_AAR_NOT_FULL_HOST', flush=True)
        finally:
            missing = audit_cache(src, env, deps, probe)
        if missing:
            print('SCOPED_EXO_DECODER_ANDROID_JUNIT_NOT_RUN_FIXED_SDK_UNAVAILABLE', json.dumps(missing),
                  'MANDATORY_FULL_TEST_GATE_UNSATISFIED', flush=True)
        else:
            # Both JARs alone are not sufficient. Only the existing actual
            # offline Gradle graph, agent and original test may close this lane.
            test_env = dict(env, FINGMI_GRADLE_OFFLINE='1')
            owned = work / 'fixed-gradle-deps'
            owned.mkdir()
            deps['prepare_robolectric'](src, test_env, owned, cache_only=True)
            position['selection_helper'](src)['configure_runtime'](root)
            helper(src, 'prepare-jacoco-agent')['prepare'](src, root, test_env, deadline,
                                                         position, 'lib-exoplayer')
            adopter['verify'](src, root, work, aars, test_env, deadline, producer, position, state)
        print('SCOPED_EXO_DECODER_LIBRARY_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3, 'usage: verify-exo-decoder-library.py <candidate> <scratch-parent>')
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), dict(os.environ))
