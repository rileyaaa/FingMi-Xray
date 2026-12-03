"""Qualify an actual official AVIF AAR before adding the exact host constraint."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from io import BytesIO

OLD = 'org.aomedia.avif.android:avif:1.1.1.14d8e3c4'
NEW = 'org.aomedia.avif.android:avif:1.3.0.841110fd'
REBUILD_PREFIX = NEW + '-fingmi16k-'
GLIDE = 'com.github.bumptech.glide:avif-integration:5.0.9'
SCOPES = ('leanbackReleaseRuntimeClasspath', 'mobileReleaseRuntimeClasspath')
ABIS = ('arm64-v8a', 'armeabi-v7a')
AVIF_SO = 'libavif_android.so'
ORIGIN_MIRROR = 'https://maven-central.storage-download.googleapis.com/maven2/'
DECODER = 'org.aomedia.avif.android.AvifDecoder'
GLIDE_DECODER = 'com.bumptech.glide.integration.avif.AvifByteBufferBitmapDecoder'
RECEIPT = 'fingmi-host-native-inputs.json'
# Verified independently against the official Central AAR/POM and Gradle cache
# in run 46922796538, candidate 143608848778, L12236-37.
PINNED_AVIF_ORIGIN = {
    OLD: (2075107, 'd46e1e215388a6ccd9cd2e333929ba3f03671e5e72a7ab1f1f0a2a35c8bd66a5',
          '2f098a4c17f4540f50e302e8203fac3f69f5b4d63adc86841244a0a7e9f62ccc'),
    NEW: (1958849, 'd2e3e0ac5ca2512b12527027b3bf815c54afdb3a2261855ed0f1ca8d06ab0c97',
          '9909b13b535c17869462ef113b2d8b942c1974b0f5203c68e894ccd13b8dec39'),
}


def require(ok, reason):
    if not ok:
        raise RuntimeError('host native inputs: ' + reason)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def artifact_path(row, env, rebuilt=None):
    coord = row['coordinate']
    require(re.fullmatch(r'[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+', coord), 'coordinate')
    p = Path(row['file'])
    cache = Path(env['GRADLE_USER_HOME']).resolve() / 'caches/modules-2/files-2.1'
    require(p.is_file() and not p.is_symlink() and p.resolve() == p, 'raw module artifact absent')
    if rebuilt and coord == rebuilt['coordinate']:
        owned = Path(rebuilt['repository_aar'])
        require((p == owned or p.is_relative_to(cache)) and digest(p) == rebuilt['sha256'],
                'rebuilt AVIF raw artifact identity drift')
    else:
        require(p.is_relative_to(cache), 'raw module artifact absent')
    return p


def exact_aar(row, coordinate, env, rebuilt=None):
    require(row['coordinate'] == coordinate, 'AAR coordinate drift')
    p = artifact_path(row, env, rebuilt)
    if rebuilt and coordinate == rebuilt['coordinate'] and p == Path(rebuilt['repository_aar']):
        require(p.name == 'avif-' + coordinate.rsplit(':', 1)[1] + '.aar', 'rebuilt local repository filename')
        return p
    group, module, version = coordinate.split(':')
    cache = Path(env['GRADLE_USER_HOME']).resolve() / 'caches/modules-2/files-2.1'
    with p.open('rb') as f:
        sha1 = hashlib.file_digest(f, 'sha1').hexdigest().lstrip('0') or '0'
    require(p.relative_to(cache).parts == (group, module, version, sha1, f'{module}-{version}.aar'), 'AAR cache identity')
    return p


def logical_identity(row):
    # Use structured Gradle identity, not a coordinate/filename approximation.
    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    def entries(values, fields, nullable=()):
        require(isinstance(values, list), 'runtime variant identity list absent')
        for value in values:
            require(isinstance(value, dict) and set(value) == set(fields) and
                    all(nonempty(value[k]) or (k in nullable and value[k] is None) for k in fields),
                    'runtime variant identity field absent')
        encoded = [json.dumps(value, sort_keys=True, separators=(',', ':')) for value in values]
        require(len(encoded) == len(set(encoded)), 'runtime variant identity duplicate field')
        return tuple(sorted(encoded))

    variant = row.get('variant')
    require(nonempty(row.get('artifact_id')) and isinstance(variant, dict) and
            set(variant) == {'owner', 'display_name', 'attributes', 'capabilities'} and
            nonempty(variant['owner']) and nonempty(variant['display_name']),
            'runtime artifact/variant identity absent')
    attrs = entries(variant['attributes'], ('name', 'type', 'value'))
    require(len({a['name'] for a in variant['attributes']}) == len(attrs), 'runtime variant attribute name collision')
    caps = entries(variant['capabilities'], ('group', 'name', 'version'), ('version',))
    return (row['artifact_id'], variant['owner'], variant['display_name'], attrs, caps)


def runtime_inventory(root, env, version, audit, rebuilt=None):
    data = json.loads((root / 'fingmi-host-native-runtime.json').read_text(encoding='utf-8'))
    require(set(data) == {'rows', 'edges'}, 'actual runtime inventory shape')
    require(set(x['configuration'] for x in data['rows']) == set(SCOPES) and len(data['edges']) == 2,
            'unexpected runtime scope')
    cache = Path(env['GRADLE_USER_HOME']).resolve() / 'caches/modules-2/files-2.1'
    keys = {}
    selected = {}
    # Every logical occurrence remains visible, while identical raw module bytes
    # are audited once per physical cache path and SHA-256, across both scopes.
    by_file = {}

    def describe(record):
        row, path, relative, sha = record
        return {'artifact_id': row.get('artifact_id'), 'variant': row.get('variant'),
                'cache_relative_path': relative, 'sha256': sha}

    def collision(k, left, right, decision):
        info = {'scope': k[0], 'coordinate': k[1], 'filename': k[2],
                'left': describe(left), 'right': describe(right), 'decision': decision}
        message = json.dumps(info, sort_keys=True)
        # Gradle metadata is module/variant data; never print the raw file field
        # or the runner's workspace/Gradle home even in an unexpected display name.
        for prefix in (str(cache), str(cache.parents[2]), str(root.resolve()), str(Path.home())):
            if prefix != '/':
                message = message.replace(prefix, '<runner-path>')
        print('HOST_RUNTIME_ARTIFACT_COLLISION', message, flush=True)

    for scope in SCOPES:
        edges = [x for x in data['edges'] if x['configuration'] == scope]
        require(edges == [{'configuration': scope, 'from': GLIDE, 'requested': OLD, 'selected': version}],
                'actual Glide AVIF dependency edge drift ' + scope)
        print('HOST_AVIF_ACTUAL_EDGE', scope, GLIDE, OLD, version, flush=True)
        rows = [x for x in data['rows'] if x['configuration'] == scope]
        require(rows, 'runtime artifact inventory absent ' + scope)
        groups = {}
        for row in rows:
            p = artifact_path(row, env, rebuilt)
            k = (scope, row['coordinate'], p.name)
            relative = (p.relative_to(cache).as_posix() if p.is_relative_to(cache) else
                        'owned-avif-rebuild/' + p.name)
            groups.setdefault(k, []).append((row, p, relative, digest(p)))
        chosen = {}
        for k, records in groups.items():
            first = records[0]
            seen = {}
            for index, record in enumerate(records):
                row, p, relative, sha = record
                try:
                    identity = logical_identity(row)
                except RuntimeError:
                    other = first if index else (records[1] if len(records) > 1 else record)
                    collision(k, other, record, 'REJECTED_INCOMPLETE_IDENTITY')
                    raise
                if (relative, sha) != first[2:]:
                    collision(k, first, record, 'REJECTED_DIFFERENT_CACHE_ENTITY_OR_BYTES')
                    require(False, 'runtime artifact cache entity/content collision')
                if identity in seen:
                    collision(k, seen[identity], record, 'EXACT_REPEAT')
                    continue
                if index:
                    collision(k, first, record, 'DISTINCT_LOGICAL_SAME_FILE')
                seen[identity] = record
                keys[k + (identity,)] = (relative, sha)
                chosen.setdefault(row['coordinate'], {})[(relative, sha)] = (row, p)
                if p.suffix in ('.aar', '.jar'):
                    physical = (relative, sha)
                    if physical not in by_file:
                        with ZipFile(p) as z:
                            has_native = any(n.lower().endswith('.so') and
                                             ('/arm64-v8a/' in n or '/armeabi-v7a/' in n)
                                             for n in z.namelist())
                        by_file[physical] = audit['native_inventory'](p, k[1]) if has_native else None
                    info = by_file[physical]
                    if info is not None:
                        print('HOST_NATIVE_RUNTIME_PROVIDER', scope, k[1], k[2], sha, len(info[0]),
                              json.dumps(info[1]), flush=True)
        selected[scope] = {}
        for coord in (version, GLIDE):
            matches = chosen.get(coord, {})
            require(len(matches) == 1, 'actual AAR selection missing or ambiguous ' + coord)
            (physical, (row, p)), = matches.items()
            require(exact_aar(row, coord, env, rebuilt) == p and digest(p) == physical[1],
                    'selected AAR cache bytes drift ' + coord)
            selected[scope][coord] = p
        require({coord for coord in chosen if coord.startswith(OLD.rsplit(':', 1)[0] + ':')} == {version},
                'multiple AVIF versions')
    for coord in (version, GLIDE):
        require(selected[SCOPES[0]][coord] == selected[SCOPES[1]][coord], 'flavor AAR identity mismatch ' + coord)
        # Compare the exact physical digest observed independently in each scope.
        require({value for k, value in keys.items() if k[:2] == (SCOPES[0], coord)} ==
                {value for k, value in keys.items() if k[:2] == (SCOPES[1], coord)},
                'flavor AAR content mismatch ' + coord)
    return keys, selected[SCOPES[0]]


def selftest_runtime_inventory():
    # Owned synthetic ZIP/cache/Gradle-metadata fixtures only. No Android, ELF,
    # Maven origin, Gradle resolution or actual host claim is made here.
    import copy
    import contextlib
    import tempfile
    from io import StringIO

    with tempfile.TemporaryDirectory(prefix='host-runtime-identity-') as tmp:
        root = Path(tmp).resolve()
        env = {'GRADLE_USER_HOME': str(root / 'gradle')}
        cache = Path(env['GRADLE_USER_HOME']) / 'caches/modules-2/files-2.1'
        calls = []

        def make_artifact(coord, name, payload):
            group, module, version = coord.split(':')
            data = BytesIO()
            with ZipFile(data, 'w') as z:
                z.writestr('jni/arm64-v8a/libfixture.so', payload)
            content = data.getvalue()
            sha1 = hashlib.sha1(content).hexdigest().lstrip('0') or '0'
            p = cache / group / module / version / sha1 / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
            return p

        other = 'example.fixture:other:1'
        paths = {c: make_artifact(c, c.split(':')[1] + '-' + c.split(':')[2] + '.aar', c)
                 for c in (OLD, NEW, GLIDE, other)}

        def row(scope, coord):
            p = paths[coord]
            return {'configuration': scope, 'coordinate': coord, 'file': str(p),
                    'artifact_id': p.name + ' (' + coord + ')',
                    'variant': {'owner': coord, 'display_name': 'runtime',
                                'attributes': [{'name': 'usage', 'type': 'Usage', 'value': 'java-runtime'},
                                               {'name': 'category', 'type': 'Category', 'value': 'library'}],
                                'capabilities': [{'group': coord.split(':')[0], 'name': coord.split(':')[1],
                                                  'version': coord.split(':')[2]}]}}

        def inventory(version=OLD):
            return {'rows': [row(s, c) for s in SCOPES for c in (version, GLIDE, other)],
                    'edges': [{'configuration': s, 'from': GLIDE, 'requested': OLD, 'selected': version}
                              for s in SCOPES]}

        def native(path, label):
            calls.append(path)
            return ([{'fixture': True}], [])

        def run(data, version=OLD, failure=None, decision=None):
            calls.clear()
            (root / 'fingmi-host-native-runtime.json').write_text(json.dumps(data), encoding='utf-8')
            output = StringIO()
            with contextlib.redirect_stdout(output):
                try:
                    result = runtime_inventory(root, env, version, {'native_inventory': native})
                except RuntimeError as exc:
                    require(failure is not None and failure in str(exc), 'fixture wrong rejection ' + str(exc))
                    result = None
                else:
                    require(failure is None, 'fixture accepted ' + str(failure))
            log = output.getvalue()
            if decision:
                require(decision in log and '"cache_relative_path"' in log and '"sha256"' in log and
                        '"left"' in log and '"right"' in log and str(root) not in log, 'fixture collision diagnostic')
            return result

        data = inventory()
        before, _ = run(data)
        require(len(before) == 6 and len(calls) == len(set(calls)) == 3, 'fixture baseline/physical audit count')
        duplicate = copy.deepcopy(data)
        duplicate['rows'].append(copy.deepcopy(data['rows'][2]))
        require(run(duplicate, decision='EXACT_REPEAT')[0] == before and len(calls) == 3, 'fixture exact duplicate')
        variant = copy.deepcopy(duplicate)
        v = copy.deepcopy(data['rows'][2])
        v['variant']['attributes'][0]['value'] = 'different-usage'
        variant['rows'].append(v)
        distinct, _ = run(variant, decision='DISTINCT_LOGICAL_SAME_FILE')
        require(len(distinct) == 7 and len(calls) == 3, 'fixture distinct variant retained')
        reordered = copy.deepcopy(variant)
        reordered['rows'].reverse()
        for item in reordered['rows']:
            item['variant']['attributes'].reverse()
            item['variant']['capabilities'].reverse()
        require(run(reordered)[0] == distinct and len(calls) == 3, 'fixture stable order')
        after, _ = run(inventory(NEW), NEW)
        def nonavif(rows):
            return {k: value for k, value in rows.items() if not k[1].startswith(OLD.rsplit(':', 1)[0] + ':')}
        require(nonavif(after) == nonavif(before), 'fixture exact AVIF-only change')
        old_bytes = paths[other].read_bytes()
        try:
            changed = make_artifact(other, paths[other].name, 'different bytes')
            paths[other].write_bytes(changed.read_bytes())
            changed_graph, _ = run(data)
            require(nonavif(changed_graph) != nonavif(before), 'fixture non-AVIF byte drift')
        finally:
            paths[other].write_bytes(old_bytes)

        # Distinct physical cache paths are forbidden even for the same bytes.
        alternate = paths[other].parent.parent / 'other-cache-entity' / paths[other].name
        alternate.parent.mkdir()
        alternate.write_bytes(old_bytes)
        conflict = copy.deepcopy(duplicate)
        conflict['rows'][-1]['file'] = str(alternate)
        run(conflict, failure='cache entity/content collision', decision='REJECTED_DIFFERENT_CACHE_ENTITY_OR_BYTES')
        alternate.write_bytes(changed.read_bytes())
        run(conflict, failure='cache entity/content collision', decision='REJECTED_DIFFERENT_CACHE_ENTITY_OR_BYTES')
        missing = copy.deepcopy(duplicate)
        del missing['rows'][-1]['variant']
        run(missing, failure='identity absent', decision='REJECTED_INCOMPLETE_IDENTITY')
        badedge = inventory()
        badedge['edges'][0]['selected'] = NEW
        run(badedge, failure='dependency edge drift')
        multiversion = inventory()
        multiversion['rows'].append(row(SCOPES[0], NEW))
        run(multiversion, failure='multiple AVIF versions')
        # A local exact rebuilt artifact is a distinct version, not a cache edit.
        payload = paths[NEW].read_bytes()
        sha = hashlib.sha256(payload).hexdigest()
        coordinate = REBUILD_PREFIX + sha
        owned = root / 'owned-avif' / ('avif-' + coordinate.rsplit(':', 1)[1] + '.aar')
        owned.parent.mkdir()
        owned.write_bytes(payload)
        paths[coordinate] = owned
        rebuilt = {'coordinate': coordinate, 'repository_aar': str(owned), 'sha256': sha}
        sample = inventory(coordinate)
        (root / 'fingmi-host-native-runtime.json').write_text(json.dumps(sample), encoding='utf-8')
        with contextlib.redirect_stdout(StringIO()):
            graph, selected = runtime_inventory(root, env, coordinate, {'native_inventory': native}, rebuilt)
        require(nonavif(graph) == nonavif(before) and selected[coordinate] == owned,
                'fixture rebuilt exact module and non-AVIF graph')
        other_owned = owned.with_name('wrong.aar')
        other_owned.write_bytes(payload)
        for altered in (dict(sample['rows'][0], file=str(other_owned)), dict(sample['rows'][0], coordinate=NEW)):
            require(altered != sample['rows'][0], 'fixture altered row')
            try:
                artifact_path(altered, env, rebuilt)
            except RuntimeError:
                pass
            else:
                raise AssertionError('accepted wrong owned AVIF artifact')
        owned.write_bytes(b'drift')
        try:
            artifact_path(sample['rows'][0], env, rebuilt)
        except RuntimeError:
            pass
        else:
            raise AssertionError('accepted rebuilt AVIF byte drift')
        print('PASS_HOST_AVIF_REBUILT_RUNTIME_FIXTURES 1 positive 3 negative NO_GRADLE', flush=True)
    print('PASS_HOST_RUNTIME_IDENTITY_FIXTURES 6 positive/change 5 negative NO_ANDROID_NO_APK', flush=True)


# The independent release pins above remain the trust anchor. Gradle's SHA-1
# directory is a storage identity only, never a substitute for the release SHA.
ORIGIN_KEYS = tuple((coordinate, suffix) for coordinate in (OLD, NEW)
                    for suffix in ('aar', 'pom'))
ORIGIN_RECEIPT = 'avif-origins.json'
ORIGIN_PREPARATION_SECONDS = 90
ORIGIN_WRAPPER_SHA256 = 'acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a'


def origin_cache(env):
    home = Path(env['GRADLE_USER_HOME'])
    require(home.is_absolute() and home.resolve() == home and home.is_dir(),
            'AVIF Gradle cache home identity')
    if env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1':
        parent = Path(env['FINGMI_WORK'])
        require(parent.is_absolute() and parent.resolve() == parent
                and home == parent / 'full-gradle-home'
                and env.get('FINGMI_REPOSITORY_POLICY_HOME') == str(home)
                and home.stat().st_uid == os.getuid()
                and (home.stat().st_mode & 0o777) == 0o700,
                'AVIF same-run Gradle home identity')
    cache = home / 'caches/modules-2/files-2.1'
    require(cache.resolve() == cache and (not cache.exists() or cache.is_dir()),
            'AVIF Gradle cache path')
    return cache


def origin_key(coordinate, suffix):
    require((coordinate, suffix) in ORIGIN_KEYS, 'AVIF unreviewed coordinate/artifact')
    return coordinate + '@' + suffix


def verify_origin_pom(data, coordinate):
    xml = ET.fromstring(data)
    ns = {'p': 'http://maven.apache.org/POM/4.0.0'}
    def value(key):
        return xml.findtext('p:' + key, namespaces=ns)
    require(':'.join((value('groupId') or '', value('artifactId') or '', value('version') or '')) == coordinate and
            value('packaging') == 'aar' and value('url') == 'https://github.com/AOMediaCodec/libavif' and
            xml.findtext('p:licenses/p:license/p:name', namespaces=ns) == 'BSD 2-Clause License' and
            not xml.findall('p:dependencies/p:dependency', ns),
            'official AVIF POM identity/license/dependency drift')


def pinned_origin_file(path, cache, coordinate, suffix, pins):
    origin_key(coordinate, suffix)
    require(path.is_file() and not path.is_symlink() and path.resolve() == path
            and path.is_relative_to(cache), 'AVIF raw cache file identity')
    group, module, version = coordinate.split(':')
    size, aar_sha, pom_sha = pins[coordinate]
    actual_size = path.stat().st_size
    # Historical independent evidence pins both AAR sizes and all four
    # SHA-256 values. POM size is bounded and recorded, not invented.
    require((actual_size == size if suffix == 'aar' else 0 < actual_size <= 64 * 1024),
            'AVIF pinned origin size drift ' + origin_key(coordinate, suffix))
    with path.open('rb') as stream:
        data = stream.read(actual_size + 1)
    require(len(data) == actual_size, 'AVIF cache read size drift')
    sha = hashlib.sha256(data).hexdigest()
    sha1 = hashlib.sha1(data).hexdigest().lstrip('0') or '0'
    require(path.relative_to(cache).parts ==
            (group, module, version, sha1, f'{module}-{version}.{suffix}'),
            'AVIF canonical Gradle cache identity ' + origin_key(coordinate, suffix))
    require(sha == (aar_sha if suffix == 'aar' else pom_sha),
            'AVIF pinned origin SHA256 drift ' + origin_key(coordinate, suffix))
    if suffix == 'pom':
        verify_origin_pom(data, coordinate)
    return {'path': path.relative_to(cache).as_posix(), 'bytes': actual_size, 'sha256': sha}


def origin_inventory(env, *, pins=PINNED_AVIF_ORIGIN):
    cache = origin_cache(env)
    rows = {}
    for coordinate, suffix in ORIGIN_KEYS:
        group, module, version = coordinate.split(':')
        folder = cache / group / module / version
        require(folder.resolve() == folder and (not folder.exists() or folder.is_dir()),
                'AVIF cache coordinate folder identity')
        paths = sorted(folder.glob(f'*/{module}-{version}.{suffix}'))
        require(len(paths) <= 1, 'AVIF ambiguous cache entity ' + origin_key(coordinate, suffix))
        if paths:
            rows[origin_key(coordinate, suffix)] = pinned_origin_file(
                paths[0], cache, coordinate, suffix, pins)
    return rows


def complete_origins(rows):
    return set(rows) == {origin_key(*key) for key in ORIGIN_KEYS}


def resolved_origins(root, env, *, pins=PINNED_AVIF_ORIGIN):
    cache = origin_cache(env)
    rows = origin_inventory(env, pins=pins)
    require(complete_origins(rows), 'AVIF four fixed cache entities incomplete')
    target = root / 'resolved.json'
    require(target.is_file() and target.resolve() == target and target.stat().st_size <= 65536,
            'AVIF Gradle resolution manifest identity')
    actual = json.loads(target.read_text(encoding='utf-8'))
    require(isinstance(actual, list) and len(actual) == 4, 'AVIF Gradle resolution inventory')
    seen = set()
    for row in actual:
        require(isinstance(row, dict) and set(row) == {'coordinate', 'suffix', 'file'},
                'AVIF Gradle resolution row')
        key = origin_key(row['coordinate'], row['suffix'])
        require(key not in seen and row['file'] == str(cache / rows[key]['path']),
                'AVIF Gradle resolution/cache entity drift')
        seen.add(key)
    require(seen == set(rows), 'AVIF Gradle four-entity closure')
    return rows


def acquire_origins(scan, attempt, resolved, limited, env):
    """One cache-first lane; at most one normal online Gradle preparation."""
    initial = scan()
    if complete_origins(initial):
        print('PASS_HOST_AVIF_ORIGIN_CACHE_HIT_4_NO_NETWORK', flush=True)
        return initial
    require(not limited(env), 'AVIF fixed cache incomplete in offline mode')
    rc, reason = attempt(False)
    if reason == 'RATE_LIMIT' or env.get('FINGMI_GRADLE_OFFLINE') == '1':
        # Respect the repository-wide stop latch. At most one read-only
        # cache recheck; no mirror failover, online retry or clearing the latch.
        env['FINGMI_GRADLE_OFFLINE'] = '1'
        print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)
        recovered = scan()
        print('HOST_AVIF_429_CACHE_RECHECK', len(recovered), 'OF_4',
              'COMPLETE' if complete_origins(recovered) else 'INCOMPLETE',
              'NO_FURTHER_ONLINE_REQUEST', flush=True)
        raise RuntimeError('host native inputs: AVIF origin rate limited; candidate stopped')
    require(rc == 0 and reason == 'PASS', 'AVIF origin preparation rejected ' + reason)
    online = resolved()
    require(complete_origins(online), 'AVIF online four-entity closure')
    rc, reason = attempt(True)
    require(rc == 0 and reason == 'PASS' and env.get('FINGMI_GRADLE_OFFLINE') != '1',
            'AVIF offline replay rejected ' + reason)
    offline = resolved()
    require(online == offline, 'AVIF offline replay identity drift')
    print('PASS_HOST_AVIF_ORIGIN_NORMAL_MIRROR_AND_OFFLINE_REPLAY_4', flush=True)
    return offline


def origin_receipt_path(env):
    parent = Path(env['FINGMI_WORK']) / 'fixed-gradle-deps'
    require(parent.is_dir() and parent.resolve() == parent and parent.stat().st_uid == os.getuid(),
            'AVIF owned receipt directory')
    return parent / ORIGIN_RECEIPT


def origin_receipt(env, rows):
    require(complete_origins(rows) and re.fullmatch(r'[0-9a-f]{40}', env['GITHUB_SHA'])
            and re.fullmatch(r'[1-9][0-9]*', env['GITHUB_RUN_ID'])
            and re.fullmatch(r'[1-9][0-9]*', env['GITHUB_RUN_ATTEMPT']),
            'AVIF source receipt run identity')
    return {'trigger': env['GITHUB_SHA'], 'run': env['GITHUB_RUN_ID'],
            'attempt': env['GITHUB_RUN_ATTEMPT'], 'files': rows}


def prepared_origins(env):
    rows = origin_inventory(env)
    require(complete_origins(rows), 'AVIF four pinned origins absent')
    if env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1':
        path = origin_receipt_path(env)
        require(path.is_file() and path.resolve() == path and path.stat().st_nlink == 1
                and path.stat().st_uid == os.getuid() and path.stat().st_size <= 65536,
                'AVIF prepared receipt identity')
        require(json.loads(path.read_text(encoding='utf-8')) == origin_receipt(env, rows),
                'AVIF prepared receipt/cache content drift')
    return rows


def prepare_origins(src, prepared, env, owned, deps, deadline):
    # Same freshly owned Gradle home and existing reviewed init script as the
    # real TV host. No direct Python HTTP, new repositories, or cache writes.
    cache = origin_cache(env)
    # Check the actual shared resolver classifier for this approved origin.
    # Fixture strings never enter the runner's rate-limit log.
    prefix = "Could not GET '" + ORIGIN_MIRROR + "fixture'. Received status code "
    require(deps['classify'](prefix + '429') == 'RATE_LIMIT'
            and all(deps['classify'](prefix + str(code)) == 'OTHER_FAILURE'
                    for code in (401, 403, 451)), 'AVIF resolver refusal classification')
    require(env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1'
            and owned == Path(env['FINGMI_WORK']) / 'fixed-gradle-deps'
            and owned.resolve() == owned and owned.is_dir(),
            'AVIF owned preparation context')
    init = cache.parents[2] / 'init.d/fingmi-repositories.init.gradle'
    policy = src / 'migration/gradle-repositories.init.gradle'
    def blob(data):
        return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
    require(policy.is_file() and policy.resolve() == policy
            and blob(policy.read_bytes()) == 'feb5861c870f35a37844ea6c1643a9219a0d455f'
            and init.is_file() and init.resolve() == init
            and init.read_bytes() == policy.read_bytes(),
            'AVIF existing mirror policy identity')
    path = origin_receipt_path(env)
    require(not os.path.lexists(path), 'AVIF preparation receipt collision')
    deadline = min(deadline, time.monotonic() + ORIGIN_PREPARATION_SECONDS)
    require(deadline - time.monotonic() > 0, 'AVIF preparation deadline')
    with tempfile.TemporaryDirectory(prefix='avif-origins-', dir=owned) as tmp:
        root = Path(tmp)
        for name in deps['WRAPPER']:
            source = prepared / name
            require(source.is_file() and source.resolve() == source, 'AVIF wrapper file identity')
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        props = (root / deps['WRAPPER'][2]).read_text(encoding='utf-8')
        require('gradle-9.7.1-bin.zip' in props and
                props.splitlines().count('distributionSha256Sum=' + ORIGIN_WRAPPER_SHA256) == 1,
                'AVIF exact wrapper distribution identity')
        (root / 'settings.gradle').write_text("rootProject.name = 'fingmi-avif-origins'\n", encoding='utf-8')
        (root / 'gradle.properties').write_text(
            'org.gradle.java.installations.auto-download=false\n'
            'org.gradle.java.installations.auto-detect=false\n', encoding='utf-8')
        (root / 'build.gradle').write_text('''
import groovy.json.JsonOutput
import org.gradle.api.artifacts.component.ModuleComponentIdentifier
repositories { mavenCentral() }
tasks.register('prepareFixedDependencies') {
    doLast {
        if (project.repositories.size() != 1 ||
            project.repositories.iterator().next().url.toString().replaceAll('/+$', '') != ''' +
            "'" + ORIGIN_MIRROR.rstrip('/') + "'" + ''') {
            throw new GradleException('AVIF fixed normal Central mirror policy drift')
        }
        def rows = []
        ''' + json.dumps([OLD, NEW]) + '''.each { coord ->
            ['aar', 'pom'].each { suffix ->
                def conf = configurations.detachedConfiguration(dependencies.create(coord + '@' + suffix))
                conf.transitive = false
                def artifacts = conf.incoming.artifacts.artifacts
                if (artifacts.size() != 1) throw new GradleException('AVIF exact artifact inventory')
                def artifact = artifacts.iterator().next()
                def id = artifact.id.componentIdentifier
                if (!(id instanceof ModuleComponentIdentifier)) throw new GradleException('AVIF module identity')
                rows.add([coordinate: id.group + ':' + id.module + ':' + id.version,
                          suffix: suffix, file: artifact.file.canonicalPath])
            }
        }
        file('resolved.json').text = JsonOutput.toJson(rows)
    }
}
''', encoding='utf-8')
        def attempt(offline):
            # A bounded normal prepare and one offline replay share 90s.
            end = deadline if offline else min(deadline - 20, time.monotonic() + 60)
            return deps['attempt'](root, env, 'avif-origins-' + ('offline' if offline else 'prepare'),
                                   offline, end)
        rows = acquire_origins(lambda: origin_inventory(env), attempt,
                               lambda: resolved_origins(root, env), deps['limited'], env)
    require(time.monotonic() < deadline, 'AVIF preparation completed after deadline')
    with path.open('x', encoding='utf-8') as stream:
        json.dump(origin_receipt(env, rows), stream, sort_keys=True)
    require(prepared_origins(env) == rows, 'AVIF origin receipt readback drift')
    print('PASS_HOST_AVIF_ORIGIN_PREPARED_BEFORE_NATIVE_4', json.dumps(rows, sort_keys=True), flush=True)


def selftest_origin_cache():
    import contextlib
    import io
    # Synthetic cache bytes/manifest and scripted resolver outcomes. Never
    # contact Maven or pretend these fixtures are production AVIF artifacts.
    def rejected(action, expected):
        try:
            action()
        except RuntimeError as exc:
            require(expected in str(exc), 'AVIF origin negative reason ' + str(exc))
        else:
            raise AssertionError('AVIF origin negative accepted ' + expected)

    with tempfile.TemporaryDirectory(prefix='avif-origin-cache-contract-') as tmp:
        root = Path(tmp).resolve()
        home = root / 'gradle'
        home.mkdir()
        env = {'GRADLE_USER_HOME': str(home)}
        cache = origin_cache(env)
        pins, payloads, paths = {}, {}, {}
        def put(coordinate, suffix, data):
            g, m, v = coordinate.split(':')
            path = cache / g / m / v / (hashlib.sha1(data).hexdigest().lstrip('0') or '0') / f'{m}-{v}.{suffix}'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return path
        for coordinate in (OLD, NEW):
            group, module, version = coordinate.split(':')
            aar = ('synthetic AAR ' + coordinate).encode()
            pom = (f'<project xmlns="http://maven.apache.org/POM/4.0.0">'
                   f'<groupId>{group}</groupId><artifactId>{module}</artifactId><version>{version}</version>'
                   '<packaging>aar</packaging><url>https://github.com/AOMediaCodec/libavif</url>'
                   '<licenses><license><name>BSD 2-Clause License</name></license></licenses>'
                   '</project>').encode()
            pins[coordinate] = (len(aar), hashlib.sha256(aar).hexdigest(), hashlib.sha256(pom).hexdigest())
            for suffix, data in (('aar', aar), ('pom', pom)):
                key = origin_key(coordinate, suffix)
                payloads[key] = data
                paths[key] = put(coordinate, suffix, data)
        scan = lambda: origin_inventory(env, pins=pins)
        baseline = scan()
        require(complete_origins(baseline), 'AVIF fixture origin closure')
        manifest = [{'coordinate': coordinate, 'suffix': suffix,
                     'file': str(paths[origin_key(coordinate, suffix)])}
                    for coordinate, suffix in ORIGIN_KEYS]
        target = root / 'resolved.json'
        target.write_text(json.dumps(manifest), encoding='utf-8')
        require(resolved_origins(root, env, pins=pins) == baseline, 'AVIF fixture actual resolution')
        old_key = origin_key(OLD, 'aar')
        old_path, old_data = paths[old_key], payloads[old_key]
        old_path.unlink()
        wrong = put(OLD, 'aar', bytes([old_data[0] ^ 1]) + old_data[1:])
        rejected(scan, 'pinned origin SHA256 drift')
        wrong.unlink()
        old_path.write_bytes(old_data)
        bad_dir = old_path.parent.parent / 'wrong-cache-sha'
        bad_dir.mkdir()
        duplicate = bad_dir / old_path.name
        duplicate.write_bytes(old_data)
        rejected(scan, 'ambiguous cache entity')
        old_path.unlink()
        rejected(scan, 'canonical Gradle cache identity')
        duplicate.unlink()
        old_path.symlink_to(root / 'missing-target')
        rejected(scan, 'raw cache file identity')
        old_path.unlink()
        old_path.write_bytes(old_data)
        old_path.unlink()
        wrong = put(OLD, 'aar', old_data + b'x')
        rejected(scan, 'pinned origin size drift')
        wrong.unlink()
        old_path.write_bytes(old_data)
        pom_key = origin_key(NEW, 'pom')
        pom_path, pom_data = paths[pom_key], payloads[pom_key]
        pom_path.unlink()
        require(len(scan()) == 3 and not complete_origins(scan()), 'AVIF missing POM not detected')
        wrong_pom = pom_data.replace(NEW.split(':')[-1].encode(), b'wrong-version')
        wrong = put(NEW, 'pom', wrong_pom)
        rejected(scan, 'pinned origin SHA256 drift')
        wrong_pin = dict(pins)
        wrong_pin[NEW] = (*pins[NEW][:2], hashlib.sha256(wrong_pom).hexdigest())
        rejected(lambda: origin_inventory(env, pins=wrong_pin), 'POM identity/license/dependency drift')
        wrong.unlink()
        pom_path.write_bytes(pom_data)
        manifest[0]['file'] = str(paths[origin_key(NEW, 'aar')])
        target.write_text(json.dumps(manifest), encoding='utf-8')
        rejected(lambda: resolved_origins(root, env, pins=pins), 'resolution/cache entity drift')
        require(scan() == baseline, 'AVIF fixture restored identity')

    # Cache hit, normal mirror acquisition + offline replay, 429 handling
    # with/without all four local files, explicit denial and pin mismatch.
    # The fake resolver must never receive a second online request.
    partial = dict(baseline)
    partial.pop(origin_key(NEW, 'pom'))
    def lane(scans, results, *, offline=False, expected=None, expected_calls=(), expected_scans=None,
             resolved_rows=None):
        calls, reads, checks = [], [], []
        state = {'FINGMI_GRADLE_OFFLINE': '1'} if offline else {}
        def read():
            checks.append(1)
            require(len(checks) <= len(scans), 'unexpected cache scan')
            return scans[len(checks) - 1]
        def attempt(mode):
            calls.append(mode)
            require(len(calls) <= len(results), 'unexpected resolver request')
            return results[len(calls) - 1]
        def resolved():
            reads.append(1)
            if resolved_rows is not None:
                return resolved_rows[len(reads) - 1]
            return baseline
        action = lambda: acquire_origins(read, attempt, resolved,
                                        lambda e: e.get('FINGMI_GRADLE_OFFLINE') == '1', state)
        # Never let fixture rate-limit labels latch the actual CI transport.
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            if expected is None:
                require(action() == baseline, 'AVIF fixture acquisition identity')
            else:
                rejected(action, expected)
        if expected == 'origin rate limited':
            require(output.getvalue().count('HOST_AVIF_429_CACHE_RECHECK ') == 1
                    and output.getvalue().count('GRADLE_OFFLINE_AFTER_RATE_LIMIT') == 1,
                    'AVIF fixture bounded rate-limit receipt')
        require(tuple(calls) == expected_calls and
                len(checks) == (len(scans) if expected_scans is None else expected_scans),
                'AVIF fixture resolver or cache recheck count')
        return state, reads
    lane([baseline], [], offline=True)
    lane([baseline], [])
    lane([partial], [(0, 'PASS'), (0, 'PASS')], expected_calls=(False, True))
    lane([partial], [], offline=True, expected='cache incomplete in offline mode')
    for recovered in (partial, baseline):
        state, reads = lane([partial, recovered], [(1, 'RATE_LIMIT')],
                            expected='origin rate limited', expected_calls=(False,))
        require(state.get('FINGMI_GRADLE_OFFLINE') == '1' and not reads,
                'AVIF rate limit cleared or unproven resolution accepted')
    for reason in ('OTHER_FAILURE', 'ACCESS_DENIED', 'TIMEOUT'):
        lane([partial], [(1, reason)], expected='preparation rejected ' + reason,
             expected_calls=(False,))
    lane([partial], [(0, 'PASS'), (0, 'PASS')], expected='offline replay identity drift',
         expected_calls=(False, True), resolved_rows=[baseline, partial])
    def corrupt():
        raise RuntimeError('host native inputs: AVIF pinned origin SHA256 drift')
    requests = []
    rejected(lambda: acquire_origins(corrupt, lambda mode: requests.append(mode),
                                    lambda: baseline, lambda e: False, {}),
             'pinned origin SHA256 drift')
    require(not requests, 'AVIF corrupt cache triggered network')
    print('PASS_HOST_AVIF_ORIGIN_CACHE_PIN_AND_RATE_LIMIT_CONTRACT '
          'FOUR_ENTITIES CACHE_HIT MIRROR_OFFLINE_REPLAY 429_SINGLE_RECHECK '
          'WRONG_HASH_SIZE_LAYOUT_POM_DENIAL NO_NETWORK_FIXTURES', flush=True)


def verify_origin(path, coordinate, env, rows, deadline, producer):
    producer['budget_timeout'](deadline, 20, 'avif-origin')
    cache = origin_cache(env)
    aar = rows[origin_key(coordinate, 'aar')]
    pom = rows[origin_key(coordinate, 'pom')]
    require(path == cache / aar['path']
            and pinned_origin_file(path, cache, coordinate, 'aar', PINNED_AVIF_ORIGIN) == aar
            and pinned_origin_file(cache / pom['path'], cache, coordinate, 'pom', PINNED_AVIF_ORIGIN) == pom,
            'AVIF actual selected AAR/POM drift ' + coordinate)
    producer['budget_timeout'](deadline, 20, 'avif-origin', completed=True)
    print('PASS_HOST_AVIF_PINNED_ORIGIN_CACHE', coordinate, aar['bytes'], aar['sha256'],
          pom['bytes'], pom['sha256'], 'BSD-2-Clause', flush=True)
    return aar['sha256']


JNI_NAME = r'(?:Java_org_aomedia_avif_android_AvifDecoder_[A-Za-z0-9_]+|JNI_OnLoad)'
# Exact target token, not the weak undefined JNI_OnLoad_libavif_android
# import observed on all four official ARM objects in 46931170921.
JNI_TARGET = re.compile(r'(?<![A-Za-z0-9_])' + JNI_NAME + r'(?![A-Za-z0-9_])')
JNI_DISPLAY = re.compile(r'(' + JNI_NAME + r')(?:(@{1,2})([A-Za-z0-9_.+\-]+))?(?:\s+\(([0-9]+)\))?')
DYN_ROW = re.compile(r'\s*(\d+):\s+([0-9a-fA-F]+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.+)')


def jni_symbol_evidence(symbols, nm_symbols):
    """Accept only defined, externally visible dynamic functions; compare both tools."""
    readelf_rows, nm_rows, errors, weak_imports = [], [], [], []
    exports, nm_exports = [], []
    for line in symbols.splitlines():
        if re.search(r'\bJNI_OnLoad_libavif_android\b', line):
            match = DYN_ROW.fullmatch(line)
            weak_imports.append(line.strip())
            if not match or match[8].strip() != 'JNI_OnLoad_libavif_android' or match.groups()[3:7] != ('NOTYPE', 'WEAK', 'DEFAULT', 'UND'):
                errors.append('UNEXPECTED_AVIF_WEAK_IMPORT')
            continue
        if not JNI_TARGET.search(line):
            continue
        row = {'raw': line.strip()}
        readelf_rows.append(row)
        match = DYN_ROW.fullmatch(line)
        name = JNI_DISPLAY.fullmatch(match[8].strip()) if match else None
        if not match or not name:
            row['accepted'] = False
            errors.append('READELF_JNI_ROW_FORMAT')
            continue
        _, value, size, kind, binding, visibility, section, _ = match.groups()
        base, marker, version, version_index = name.groups()
        accepted = (kind == 'FUNC' and binding in ('GLOBAL', 'WEAK') and
                    visibility in ('DEFAULT', 'PROTECTED') and section.isdecimal() and
                    int(section) > 0 and marker != '@' and
                    (marker == '@@' or version_index in (None, '1')))
        row.update(name=base, version_marker=marker, version=version, version_index=version_index,
                   value=value, size=int(size), type=kind, binding=binding, visibility=visibility,
                   section=section, accepted=accepted)
        if accepted:
            exports.append(base)
        else:
            errors.append('NONQUALIFYING_JNI_ROW')
    for line in nm_symbols.splitlines():
        if JNI_TARGET.search(line) is None and 'JNI_OnLoad_libavif_android' not in line:
            continue
        row = {'raw': line.strip()}
        nm_rows.append(row)
        fields = line.split()
        name = JNI_DISPLAY.fullmatch(fields[0]) if fields else None
        if not name or len(fields) not in (3, 4) or not all(re.fullmatch(r'[0-9a-fA-F]+', x) for x in fields[2:]):
            row['accepted'] = False
            errors.append('NM_JNI_ROW_FORMAT')
            continue
        base, marker, version, version_index = name.groups()
        accepted = fields[1] in ('T', 'W') and marker != '@'
        row.update(name=base, version_marker=marker, version=version, type=fields[1], accepted=accepted)
        if accepted:
            nm_exports.append(base)
        else:
            errors.append('NONQUALIFYING_NM_JNI_ROW')
    if len(exports) != len(set(exports)) or len(nm_exports) != len(set(nm_exports)):
        errors.append('DUPLICATE_JNI_EXPORT')
    if set(exports) != set(nm_exports):
        errors.append('READELF_NM_JNI_DISAGREEMENT')
    if not any(s.startswith('Java_') for s in exports):
        errors.append('AVIF_JAVA_JNI_EXPORTS_ABSENT')
    legacy = sorted({line.split()[-1] for line in symbols.splitlines() if ' UND ' not in line and
                     re.search(r'\b(?:Java_org_aomedia_avif_android_AvifDecoder_\w+|JNI_OnLoad)$', line)})
    return {'readelf_rows': readelf_rows, 'nm_rows': nm_rows, 'exports': sorted(set(exports)),
            'nm_exports': sorted(set(nm_exports)), 'legacy_exports': legacy, 'errors': sorted(set(errors)),
            'weak_imports': weak_imports,
            'readelf_line_count': len(symbols.splitlines()), 'nm_line_count': len(nm_symbols.splitlines())}


def selftest_jni_symbols():
    j = 'Java_org_aomedia_avif_android_AvifDecoder_getInfo'
    def row(name, kind='FUNC', binding='GLOBAL', visibility='DEFAULT', section='7'):
        return f'  12: 0000000000010200 32 {kind} {binding} {visibility} {section} {name}'
    def nm(name, kind='T'):
        return f'{name} {kind} 10200 20'
    good = jni_symbol_evidence(row(j), nm(j))
    assert good['exports'] == [j] and not good['errors']
    versioned = jni_symbol_evidence(row(j + '@@LIBAVIF_1.0 (2)'), nm(j + '@@LIBAVIF_1.0'))
    assert versioned['exports'] == [j] and not versioned['errors'] and not versioned['legacy_exports']
    weak = jni_symbol_evidence(row(j, binding='WEAK', visibility='PROTECTED'), nm(j, 'W'))
    assert weak['exports'] == [j] and not weak['errors']
    for bad in (row(j, section='UND'), row(j, section='ABS'), row(j, binding='LOCAL'),
                row(j, visibility='HIDDEN'), row(j, kind='OBJECT'), row(j + '@LIBAVIF_1.0 (2)'),
                row(j + ' (2)'), 'malformed ' + j):
        evidence = jni_symbol_evidence(bad, '')
        assert not evidence['exports'] and evidence['errors'], evidence
    assert jni_symbol_evidence(row(j), '')['errors']
    assert jni_symbol_evidence(row('JNI_OnLoad'), nm('JNI_OnLoad'))['errors']
    assert jni_symbol_evidence(row(j) + '\n' + row(j), nm(j))['errors']
    # Literal NDK LLVM rows from 46931170921 L12246/48.
    sentinel = '66: 0000000000000000     0 NOTYPE  WEAK   DEFAULT   UND JNI_OnLoad_libavif_android'
    arm64 = '67: 0000000000032744   412 FUNC    GLOBAL DEFAULT    16 ' + j + '@@VERS_1.0'
    arm32 = '75: 0001d3d1   376 FUNC    GLOBAL DEFAULT    16 ' + j + '@@VERS_1.0'
    for raw in (arm64, arm32):
        actual = jni_symbol_evidence(sentinel + '\n' + raw, nm(j + '@@VERS_1.0'))
        assert actual['exports'] == [j] and not actual['errors'] and actual['weak_imports'] == [sentinel], actual
    for bad in (sentinel.replace('UND', '16'), sentinel.replace('WEAK', 'GLOBAL')):
        assert jni_symbol_evidence(bad + '\n' + arm64, nm(j + '@@VERS_1.0'))['errors']
    assert jni_symbol_evidence(arm64 + '\n' + row(j, section='UND'), nm(j + '@@VERS_1.0'))['errors']
    # Replay the exact four prior runner target-row subsets (not new ELF runs).
    recorded = json.loads("[{\"label\":\"avif-1.1.1.14d8e3c4.aar arm64-v8a\",\"readelf\":\"74: 0000000000000000     0 NOTYPE  WEAK   DEFAULT   UND JNI_OnLoad_libavif_android\\n75: 0000000000032f54   412 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0\\n76: 00000000000332a0   172 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0\\n77: 00000000000333a4   928 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0\\n78: 000000000003374c    12 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0\\n79: 0000000000033758    16 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0\\n80: 000000000003388c    32 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0\\n81: 00000000000d6738    40 FUNC    GLOBAL DEFAULT    16 JNI_OnLoad@@VERS_1.0\\n82: 0000000000032f20    52 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0\\n83: 0000000000033768    80 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0\\n84: 00000000000337b8    40 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0\\n85: 00000000000337e0   172 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0\",\"nm\":\"JNI_OnLoad@@VERS_1.0 T d6738 28\\nJava_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0 T 333a4 3a0\\nJava_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0 T 332a0 ac\\nJava_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0 T 3388c 20\\nJava_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0 T 32f54 19c\\nJava_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0 T 32f20 34\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0 T 3374c c\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0 T 33758 10\\nJava_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0 T 33768 50\\nJava_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0 T 337b8 28\\nJava_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0 T 337e0 ac\",\"expected\":[\"JNI_OnLoad\",\"Java_org_aomedia_avif_android_AvifDecoder_createDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_decode\",\"Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_getInfo\",\"Java_org_aomedia_avif_android_AvifDecoder_isAvifImage\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex\",\"Java_org_aomedia_avif_android_AvifDecoder_nthFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_resultToString\",\"Java_org_aomedia_avif_android_AvifDecoder_versionString\"]},{\"label\":\"avif-1.1.1.14d8e3c4.aar armeabi-v7a\",\"readelf\":\"76: 00000000     0 NOTYPE  WEAK   DEFAULT   UND JNI_OnLoad_libavif_android\\n77: 0001d4e1   376 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0\\n78: 0001d781   116 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0\\n79: 0001d839   896 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0\\n80: 0001dbc7     8 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0\\n81: 0001dbcf     8 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0\\n82: 0001dcbd    18 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0\\n83: 000a5b31    28 FUNC    GLOBAL DEFAULT    15 JNI_OnLoad@@VERS_1.0\\n84: 0001d4c5    28 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0\\n85: 0001dbd9    60 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0\\n86: 0001dc15    26 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0\\n87: 0001dc31   140 FUNC    GLOBAL DEFAULT    15 Java_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0\",\"nm\":\"JNI_OnLoad@@VERS_1.0 T a5b30 1c\\nJava_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0 T 1d838 380\\nJava_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0 T 1d780 74\\nJava_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0 T 1dcbc 12\\nJava_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0 T 1d4e0 178\\nJava_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0 T 1d4c4 1c\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0 T 1dbc6 8\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0 T 1dbce 8\\nJava_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0 T 1dbd8 3c\\nJava_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0 T 1dc14 1a\\nJava_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0 T 1dc30 8c\",\"expected\":[\"JNI_OnLoad\",\"Java_org_aomedia_avif_android_AvifDecoder_createDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_decode\",\"Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_getInfo\",\"Java_org_aomedia_avif_android_AvifDecoder_isAvifImage\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex\",\"Java_org_aomedia_avif_android_AvifDecoder_nthFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_resultToString\",\"Java_org_aomedia_avif_android_AvifDecoder_versionString\"]},{\"label\":\"avif-1.3.0.841110fd.aar arm64-v8a\",\"readelf\":\"66: 0000000000000000     0 NOTYPE  WEAK   DEFAULT   UND JNI_OnLoad_libavif_android\\n67: 0000000000032744   412 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0\\n68: 0000000000032aa4   148 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0\\n69: 0000000000032bb0   912 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0\\n70: 0000000000032f48    12 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0\\n71: 0000000000032f54    16 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0\\n72: 0000000000033088    32 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0\\n73: 00000000000cdf24    40 FUNC    GLOBAL DEFAULT    16 JNI_OnLoad@@VERS_1.0\\n74: 0000000000032710    52 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0\\n75: 0000000000032f64    80 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0\\n76: 0000000000032fb4    40 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0\\n77: 0000000000032fdc   172 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0\",\"nm\":\"JNI_OnLoad@@VERS_1.0 T cdf24 28\\nJava_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0 T 32bb0 390\\nJava_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0 T 32aa4 94\\nJava_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0 T 33088 20\\nJava_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0 T 32744 19c\\nJava_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0 T 32710 34\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0 T 32f48 c\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0 T 32f54 10\\nJava_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0 T 32f64 50\\nJava_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0 T 32fb4 28\\nJava_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0 T 32fdc ac\",\"expected\":[\"JNI_OnLoad\",\"Java_org_aomedia_avif_android_AvifDecoder_createDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_decode\",\"Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_getInfo\",\"Java_org_aomedia_avif_android_AvifDecoder_isAvifImage\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex\",\"Java_org_aomedia_avif_android_AvifDecoder_nthFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_resultToString\",\"Java_org_aomedia_avif_android_AvifDecoder_versionString\"]},{\"label\":\"avif-1.3.0.841110fd.aar armeabi-v7a\",\"readelf\":\"74: 00000000     0 NOTYPE  WEAK   DEFAULT   UND JNI_OnLoad_libavif_android\\n75: 0001d3d1   376 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0\\n76: 0001d67d    74 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0\\n77: 0001d721   828 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0\\n78: 0001da6b     8 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0\\n79: 0001da73     8 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0\\n80: 0001db61    18 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0\\n81: 0009cb41    28 FUNC    GLOBAL DEFAULT    16 JNI_OnLoad@@VERS_1.0\\n82: 0001d3b5    28 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0\\n83: 0001da7d    60 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0\\n84: 0001dab9    26 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0\\n85: 0001dad5   140 FUNC    GLOBAL DEFAULT    16 Java_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0\",\"nm\":\"JNI_OnLoad@@VERS_1.0 T 9cb40 1c\\nJava_org_aomedia_avif_android_AvifDecoder_createDecoder@@VERS_1.0 T 1d720 33c\\nJava_org_aomedia_avif_android_AvifDecoder_decode@@VERS_1.0 T 1d67c 4a\\nJava_org_aomedia_avif_android_AvifDecoder_destroyDecoder@@VERS_1.0 T 1db60 12\\nJava_org_aomedia_avif_android_AvifDecoder_getInfo@@VERS_1.0 T 1d3d0 178\\nJava_org_aomedia_avif_android_AvifDecoder_isAvifImage@@VERS_1.0 T 1d3b4 1c\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrame@@VERS_1.0 T 1da6a 8\\nJava_org_aomedia_avif_android_AvifDecoder_nextFrameIndex@@VERS_1.0 T 1da72 8\\nJava_org_aomedia_avif_android_AvifDecoder_nthFrame@@VERS_1.0 T 1da7c 3c\\nJava_org_aomedia_avif_android_AvifDecoder_resultToString@@VERS_1.0 T 1dab8 1a\\nJava_org_aomedia_avif_android_AvifDecoder_versionString@@VERS_1.0 T 1dad4 8c\",\"expected\":[\"JNI_OnLoad\",\"Java_org_aomedia_avif_android_AvifDecoder_createDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_decode\",\"Java_org_aomedia_avif_android_AvifDecoder_destroyDecoder\",\"Java_org_aomedia_avif_android_AvifDecoder_getInfo\",\"Java_org_aomedia_avif_android_AvifDecoder_isAvifImage\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_nextFrameIndex\",\"Java_org_aomedia_avif_android_AvifDecoder_nthFrame\",\"Java_org_aomedia_avif_android_AvifDecoder_resultToString\",\"Java_org_aomedia_avif_android_AvifDecoder_versionString\"]}]")
    for row in recorded:
        actual = jni_symbol_evidence(row['readelf'], row['nm'])
        require(actual['exports'] == row['expected'] and len(actual['exports']) == 11 and
                not actual['errors'] and len(actual['weak_imports']) == 1, 'recorded LLVM row replay ' + row['label'])
    print('PASS_HOST_AVIF_JNI_SYMBOL_FIXTURES 5 positive 14 negative 4 recorded LLVM row replays NO_ANDROID_NO_AAR', flush=True)


def inspect_native(aar, folder, abi, raw, audit, producer, env, deadline, readelf):
    target = folder / (abi + '-' + AVIF_SO)
    target.write_bytes(raw)
    result = audit['elf'](raw, abi)
    print('HOST_AVIF_ACTUAL_AAR_ELF', aar.name, abi, json.dumps(result, sort_keys=True), flush=True)
    errors = []
    # The pinned NDK's normal LLVM tools, no substitute toolchain. Collect
    # command failures independently so a failed symbol parse never hides
    # the other ABI or the candidate AAR's actual ELF evidence.
    def output(label, command):
        try:
            return producer['output'](command, folder, env, deadline=deadline)
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(label + '_' + type(exc).__name__)
            return ''

    symbols = output('READELF_DYNSYM', [readelf, '--dyn-syms', '--wide', target])
    nm = output('LLVM_NM_DYNSYM', [Path(readelf).with_name('llvm-nm'), '-D', '--defined-only',
                                  '--format=posix', target])
    dynamic = output('READELF_DYNAMIC', [readelf, '-dW', target])
    evidence = jni_symbol_evidence(symbols, nm)
    errors.extend(evidence['errors'])
    soname = re.findall(r'\(SONAME\).*\[([^\]]+)\]', dynamic)
    needed = sorted(re.findall(r'\(NEEDED\).*\[([^\]]+)\]', dynamic))
    if soname != [AVIF_SO]:
        errors.append('AVIF_SONAME')
    if not needed:
        errors.append('AVIF_NEEDED_ABSENT')
    evidence.update(errors=sorted(set(errors)), soname=soname, needed=needed,
                    native_sha256=result.get('sha256'))
    print('HOST_AVIF_ACTUAL_AAR_JNI', aar.name, abi, json.dumps(evidence, sort_keys=True), flush=True)
    versions = {row['name']: (row['version_marker'], row['version']) for row in evidence['readelf_rows'] if row['accepted']}
    return {'elf': result, 'exports': evidence['exports'], 'versions': versions,
            'needed': needed, 'soname': soname, 'errors': evidence['errors']}


def jar_and_native(aar, folder, audit, producer, env, deadline, readelf):
    folder.mkdir()
    with ZipFile(aar) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None and names.count('classes.jar') == 1,
                'AVIF AAR ZIP/class inventory')
        wanted = {'jni/' + abi + '/' + AVIF_SO for abi in ABIS}
        require({n for n in names if n.endswith('.so') and any('/' + abi + '/' in n for abi in ABIS)} == wanted,
                'AVIF ARM native inventory')
        jar = folder / 'classes.jar'
        jar.write_bytes(z.read('classes.jar'))
        with ZipFile(jar) as classes:
            entries = classes.namelist()
            require(len(entries) == len(set(entries)) and classes.testzip() is None, 'AVIF classes.jar integrity')
            declared = {n for n in entries if n.endswith('.class')}
            require({DECODER.replace('.', '/') + '.class', DECODER.replace('.', '/') + '$Info.class'} <= declared,
                    'AVIF decoder API missing')
        native = {}
        for abi in ABIS:
            native[abi] = inspect_native(aar, folder, abi, z.read('jni/' + abi + '/' + AVIF_SO),
                                         audit, producer, env, deadline, readelf)
        api = {}
        for name in sorted(declared):
            cls = name[:-6].replace('/', '.')
            api[cls] = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap', '-p', '-s', '-classpath', jar, cls],
                                          folder, env, deadline=deadline)
    return api, native


def qualify(old, new, glide, folder, audit, env, deadline, producer, readelf, rebuild, old_sha, new_sha):
    folder.mkdir()
    require(digest(old) == old_sha == PINNED_AVIF_ORIGIN[OLD][1]
            and digest(new) == new_sha == PINNED_AVIF_ORIGIN[NEW][1], 'AVIF qualified source byte drift')
    inspected = {}
    failures = []
    for label, aar in (('old', old), ('new', new)):
        try:
            inspected[label] = jar_and_native(aar, folder / label, audit, producer, env, deadline, readelf)
        except (RuntimeError, OSError, subprocess.SubprocessError, BadZipFile) as exc:
            failures.append(label + ':' + type(exc).__name__)
            print('HOST_AVIF_AAR_INSPECTION_FAILED', aar.name, type(exc).__name__, flush=True)
    # Only after collecting both AARs' available four-ABI evidence evaluate
    # compatibility. Do not classify a baseline ELF error as a candidate error.
    require(not failures and set(inspected) == {'old', 'new'}, 'AVIF AAR inspection incomplete ' + ','.join(failures))
    old_api, old_native = inspected['old']
    new_api, new_native = inspected['new']
    native_errors = [label + ':' + abi + ':' + error
                     for label, results in (('old', old_native), ('new', new_native))
                     for abi in ABIS for error in results[abi]['errors']]
    print('HOST_AVIF_AAR_EVIDENCE_SUMMARY', json.dumps(native_errors), flush=True)
    require(not native_errors, 'AVIF native qualification failed ' + ','.join(native_errors))
    require(old_api == new_api, 'AVIF actual classes/API/native descriptors changed')
    with ZipFile(glide) as z:
        require(z.namelist().count('classes.jar') == 1 and z.testzip() is None, 'Glide AAR ZIP')
        jar = folder / 'glide.jar'
        jar.write_bytes(z.read('classes.jar'))
    consumer = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap', '-p', '-c', '-classpath', jar, GLIDE_DECODER],
                                  folder, env, deadline=deadline)
    calls = ('AvifDecoder.getInfo:', 'AvifDecoder.decode:', 'AvifDecoder.isAvifImage:',
             'AvifDecoder$Info.width:', 'AvifDecoder$Info.height:', 'AvifDecoder$Info.depth:')
    require(all('org/aomedia/avif/android/' + call in consumer for call in calls), 'actual Glide AVIF consumer ABI drift')
    native_methods = re.findall(r'\bnative\s+\S+\s+(\w+)\(', new_api[DECODER])
    require(native_methods, 'AVIF actual Java native methods absent')
    expected = sorted({'JNI_OnLoad'} | {'Java_org_aomedia_avif_android_AvifDecoder_' + m for m in native_methods})
    for abi in ABIS:
        a, b = old_native[abi], new_native[abi]
        require(a['exports'] == b['exports'] == expected and a['versions'] == b['versions'] and
                set(b['needed']) <= set(a['needed']) and a['soname'] == b['soname'] == [AVIF_SO],
                'official AVIF JNI/dependency ABI drift ' + abi)
    arm32 = new_native['armeabi-v7a']['elf']
    require(not new_native['arm64-v8a']['elf']['errors'] and arm32['sha256'] ==
            '36872d4f4c7106f4157ff425723ad2b7052cee379207f09e9da853b4cebb1e53' and
            arm32['errors'] == ['PT_LOAD_ALIGN[1]', 'PT_LOAD_ALIGN[2]', 'PT_LOAD_ALIGN[3]', 'PT_LOAD_CONGRUENCE[3]'] and
            [row['align'] for row in arm32['loads']] == ['0x1000'] * 3 and
            all(b['versions'] == {name: ('@@', 'VERS_1.0') for name in expected}
                for b in new_native.values()), 'official AVIF rebuild authorization evidence drift')
    print('PASS_HOST_AVIF_OFFICIAL_JAVA_JNI_BASELINE_REBUILD_REQUIRED', old_sha, new_sha, digest(glide), flush=True)
    rebuilt = rebuild['build'](new, folder / 'rebuild', expected, env, producer, deadline)
    rebuilt_aar = Path(rebuilt['aar'])
    api, native = jar_and_native(rebuilt_aar, folder / 'rebuilt-inspection', audit, producer, env, deadline, readelf)
    require(api == new_api, 'rebuilt AVIF Java/native descriptors drift')
    for abi in ABIS:
        a, b = new_native[abi], native[abi]
        require(not b['errors'] and not b['elf']['errors'] and a['exports'] == b['exports'] and
                a['versions'] == b['versions'] and a['soname'] == b['soname'] and a['needed'] == b['needed'] and
                b['elf']['sha256'] == rebuilt['native_sha256'][abi],
                'rebuilt AVIF ELF/JNI/dependency ABI drift ' + abi)
    print('PASS_HOST_AVIF_ACTUAL_API_JNI_AND_BOTH_ELF', old_sha, new_sha, rebuilt['sha256'], digest(glide), flush=True)
    return rebuilt


def prepare(root, work, env, deadline, producer, command, audit, readelf, gradle_script, rebuild):
    origins = prepared_origins(env)
    target = root / 'app/fingmi-host-native-inputs.gradle'
    require(not target.exists(), 'runtime probe script collision')
    shutil.copyfile(gradle_script, target)
    app = root / 'app/build.gradle'
    with app.open('a', encoding='utf-8') as f:
        f.write("\napply from: 'fingmi-host-native-inputs.gradle'\n")
    producer['run_step']('host-native-original-runtime', command(root, env) + [':app:fingmiInspectHostNativeRuntime'],
                         root, env, work / 'logs', deadline, 120)
    before, original = runtime_inventory(root, env, OLD, audit)
    for path in sorted((root / 'app/libs').glob('*.aar')) + [root / 'libxray/libs/libXray.aar']:
        audit['native_inventory'](path, 'local-AAR:' + path.name)
    # Both real Gradle selections still have to match the early, independent
    # pins. A wrong/missing origin is fatal, not a baseline diagnostic.
    old_sha = verify_origin(original[OLD], OLD, env, origins, deadline, producer)
    producer['run_step']('host-native-avif-candidate', command(root, env) + [':app:fingmiResolveAvifCandidate'],
                         root, env, work / 'logs', deadline, 90)
    rows = json.loads((root / 'fingmi-avif-candidate.json').read_text(encoding='utf-8'))
    require(isinstance(rows, list) and len(rows) == 1, 'candidate artifact selection')
    new = exact_aar(rows[0], NEW, env)
    new_sha = verify_origin(new, NEW, env, origins, deadline, producer)
    require(prepared_origins(env) == origins, 'AVIF early/late origin identity drift')
    candidate = None
    try:
        candidate = qualify(original[OLD], new, original[GLIDE], root / 'avif-qualification', audit, env,
                            deadline, producer, readelf, rebuild, old_sha, new_sha)
    except (RuntimeError, OSError, urllib.error.URLError, subprocess.CalledProcessError, BadZipFile, ET.ParseError) as exc:
        # A full unsigned candidate must never compile/package the rejected
        # baseline after a budget, source rebuild, API/JNI or ELF failure.
        print('HOST_AVIF_NOT_QUALIFIED', str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__,
              'FAIL_CLOSED_NO_BASELINE_NO_EXPORT', flush=True)
        raise
    require(candidate is not None and candidate['origin'] == 'FINGMI_SOURCE_REBUILD_NOT_MAVEN_OFFICIAL'
            and set(candidate['native_sha256']) == set(ABIS), 'actual dual ABI AVIF rebuild required')
    require(prepared_origins(env) == origins, 'AVIF origin bytes changed during qualification')
    if candidate is not None:
        coord = candidate['coordinate']
        version = coord.rsplit(':', 1)[1]
        require(coord == REBUILD_PREFIX + candidate['sha256'], 'rebuilt AVIF coordinate/digest identity')
        repo = Path(candidate['repository'])
        require(repo.is_dir() and repo.resolve() == repo and repo.is_relative_to(root / 'avif-qualification'),
                'rebuilt AVIF repository scope')
        settings = root / 'settings.gradle'
        text = settings.read_text(encoding='utf-8')
        # Exact, local-only module version. Do not modify other repository routes.
        anchor = 'dependencyResolutionManagement {'
        require(text.count(anchor) == 1, 'host settings repository anchor')
        text = text.replace(anchor, anchor + '\n    repositories {\n        exclusiveContent {\n'
                            '            forRepository { maven { url = uri(' + json.dumps(repo.as_uri()) + ') } }\n'
                            "            filter { includeVersion('org.aomedia.avif.android', 'avif', '" + version + "') }\n"
                            '        }\n    }\n', 1)
        settings.write_text(text, encoding='utf-8')
        with app.open('a', encoding='utf-8') as f:
            f.write("\ndependencies { constraints { implementation('" + coord + "') { version { strictly('" +
                    version + "') } } } }\n")
        (root / 'fingmi-host-native-runtime.json').unlink()
        producer['run_step']('host-native-selected-runtime', command(root, env) + [':app:fingmiInspectHostNativeRuntime'],
                             root, env, work / 'logs', deadline, 120)
        after, chosen = runtime_inventory(root, env, coord, audit, candidate)
        def unchanged(rows):
            return {k: v for k, v in rows.items() if not k[1].startswith(OLD.rsplit(':', 1)[0] + ':')}
        require(unchanged(before) == unchanged(after) and digest(chosen[coord]) == candidate['sha256'] and
                digest(Path(candidate['repository_aar'])) == candidate['sha256'], 'actual selected runtime input drift beyond AVIF')
        candidate['aar'] = str(chosen[coord])
        print('PASS_HOST_AVIF_SELECTED_BOTH_RUNTIME_GRAPHS', coord, candidate['sha256'], flush=True)
    result = {'qualified': candidate is not None, 'candidate': candidate}
    (root / RECEIPT).write_text(json.dumps(result, sort_keys=True), encoding='utf-8')
    return result


def verify_packaged_avif(lib, abi, candidate, env, producer, deadline):
    require(candidate and candidate['coordinate'] == REBUILD_PREFIX + candidate['sha256'] and
            candidate['origin'] == 'FINGMI_SOURCE_REBUILD_NOT_MAVEN_OFFICIAL', 'unqualified AVIF package input')
    source = Path(candidate['aar'])
    require(source.is_file() and source.resolve() == source and digest(source) == candidate['sha256'], 'selected AVIF AAR byte drift')
    wanted = candidate['native_sha256'][abi]
    actual = digest(lib)
    if actual != wanted:
        ndk = Path(env['ANDROID_HOME']).resolve() / 'ndk/28.2.13676358'
        require(re.search(r'(?m)^Pkg\.Revision\s*=\s*28\.2\.13676358\s*$',
                          (ndk / 'source.properties').read_text()), 'AVIF strip toolchain drift')
        strip = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip'
        original = lib.parent / 'original-libavif_android.so'
        stripped = lib.parent / 'stripped-libavif_android.so'
        with ZipFile(source) as z:
            original.write_bytes(z.read('jni/' + abi + '/' + AVIF_SO))
        require(digest(original) == wanted, 'AVIF original native bytes drift')
        producer['output']([strip, '--strip-unneeded', '-o', stripped, original], lib.parent, env, 90, deadline=deadline)
        require(digest(stripped) == actual, 'AVIF packaged native byte drift')
    print('PASS_HOST_AVIF_PACKAGED_INPUT', abi, candidate['sha256'], wanted, actual, flush=True)
