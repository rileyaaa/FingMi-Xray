"""Qualify an actual official AVIF AAR before adding the exact host constraint."""
import hashlib
import json
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from io import BytesIO

OLD = 'org.aomedia.avif.android:avif:1.1.1.14d8e3c4'
NEW = 'org.aomedia.avif.android:avif:1.3.0.841110fd'
GLIDE = 'com.github.bumptech.glide:avif-integration:5.0.9'
SCOPES = ('leanbackReleaseRuntimeClasspath', 'mobileReleaseRuntimeClasspath')
ABIS = ('arm64-v8a', 'armeabi-v7a')
AVIF_SO = 'libavif_android.so'
ORIGIN = 'https://repo.maven.apache.org/maven2/'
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


def artifact_path(row, env):
    coord = row['coordinate']
    require(re.fullmatch(r'[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+', coord), 'coordinate')
    p = Path(row['file'])
    cache = Path(env['GRADLE_USER_HOME']).resolve() / 'caches/modules-2/files-2.1'
    require(p.is_file() and not p.is_symlink() and p.resolve() == p and p.is_relative_to(cache), 'raw module artifact absent')
    return p


def exact_aar(row, coordinate, env):
    require(row['coordinate'] == coordinate, 'AAR coordinate drift')
    p = artifact_path(row, env)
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


def runtime_inventory(root, env, version, audit):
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
            p = artifact_path(row, env)
            k = (scope, row['coordinate'], p.name)
            groups.setdefault(k, []).append((row, p, p.relative_to(cache).as_posix(), digest(p)))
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
            require(exact_aar(row, coord, env) == p and digest(p) == physical[1],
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
    print('PASS_HOST_RUNTIME_IDENTITY_FIXTURES 6 positive/change 5 negative NO_ANDROID_NO_APK', flush=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def central(coordinate, suffix, env, deadline, producer):
    # Independent normal Central origin, not a fallback after rate limiting.
    require(env.get('FINGMI_GRADLE_OFFLINE') != '1', 'official origin unavailable in offline mode')
    group, module, version = coordinate.split(':')
    url = ORIGIN + group.replace('.', '/') + f'/{module}/{version}/{module}-{version}.{suffix}'
    request = urllib.request.Request(url, headers={'User-Agent': 'FingMi-fixed-AVIF-identity'})
    limit = 8 * 1024 * 1024 if suffix == 'aar' else 64 * 1024
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=producer['budget_timeout'](deadline, 20, 'avif-origin')) as response:
            require(response.status == 200 and response.geturl() == url, 'official origin response')
            data = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        print('HOST_AVIF_OFFICIAL_HTTP', coordinate, suffix, exc.code, flush=True)
        if exc.code == 429:
            env['FINGMI_GRADLE_OFFLINE'] = '1'
            print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)
            raise SystemExit(1) from None
        raise RuntimeError('host native inputs: official origin HTTP ' + str(exc.code)) from None
    producer['budget_timeout'](deadline, 20, 'avif-origin', completed=True)
    require(0 < len(data) <= limit, 'official origin size')
    return data


def verify_origin(path, coordinate, env, deadline, producer):
    data = central(coordinate, 'aar', env, deadline, producer)
    sha = hashlib.sha256(data).hexdigest()
    require(digest(path) == sha and path.stat().st_size == len(data), 'official origin AAR bytes differ ' + coordinate)
    pom = central(coordinate, 'pom', env, deadline, producer)
    require((len(data), sha, hashlib.sha256(pom).hexdigest()) == PINNED_AVIF_ORIGIN[coordinate],
            'official AVIF AAR/POM pinned origin drift ' + coordinate)
    xml = ET.fromstring(pom)
    ns = {'p': 'http://maven.apache.org/POM/4.0.0'}
    def value(key):
        return xml.findtext('p:' + key, namespaces=ns)
    require(':'.join((value('groupId') or '', value('artifactId') or '', value('version') or '')) == coordinate and
            value('packaging') == 'aar' and value('url') == 'https://github.com/AOMediaCodec/libavif' and
            xml.findtext('p:licenses/p:license/p:name', namespaces=ns) == 'BSD 2-Clause License' and
            not xml.findall('p:dependencies/p:dependency', ns), 'official AVIF POM identity/license/dependency drift')
    print('PASS_HOST_AVIF_OFFICIAL_ORIGIN', coordinate, len(data), sha,
          hashlib.sha256(pom).hexdigest(), 'BSD-2-Clause', flush=True)
    return sha


JNI_NAME = r'(?:Java_org_aomedia_avif_android_AvifDecoder_[A-Za-z0-9_]+|JNI_OnLoad)'
JNI_DISPLAY = re.compile(r'(' + JNI_NAME + r')(?:(@{1,2})([A-Za-z0-9_.+\-]+))?(?:\s+\(([0-9]+)\))?')
DYN_ROW = re.compile(r'\s*(\d+):\s+([0-9a-fA-F]+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.+)')


def jni_symbol_evidence(symbols, nm_symbols):
    """Accept only defined, externally visible dynamic functions; compare both tools."""
    readelf_rows, nm_rows, errors = [], [], []
    exports, nm_exports = [], []
    for line in symbols.splitlines():
        if not re.search(JNI_NAME, line):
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
    for line in nm_symbols.splitlines():
        if not re.search(JNI_NAME, line):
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
    print('PASS_HOST_AVIF_JNI_SYMBOL_FIXTURES 3 positive 11 negative NO_ANDROID_NO_AAR', flush=True)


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
    return {'elf': result, 'exports': evidence['exports'], 'needed': needed, 'errors': evidence['errors']}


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


def qualify(old, new, glide, folder, audit, env, deadline, producer, readelf):
    folder.mkdir()
    old_sha = verify_origin(old, OLD, env, deadline, producer)
    new_sha = verify_origin(new, NEW, env, deadline, producer)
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
    native_errors.extend('new:' + abi + ':' + error
                         for abi in ABIS for error in new_native[abi]['elf']['errors'])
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
    for abi in ABIS:
        a, b = old_native[abi], new_native[abi]
        require(not b['elf']['errors'], 'candidate AVIF ELF/PT_LOAD ' + abi)
        require(a['exports'] == b['exports'] and set(b['needed']) <= set(a['needed']) and
                all('Java_org_aomedia_avif_android_AvifDecoder_' + method in b['exports'] for method in native_methods),
                'candidate AVIF JNI/dependency ABI drift ' + abi)
    print('PASS_HOST_AVIF_ACTUAL_API_JNI_AND_BOTH_ELF', old_sha, new_sha, digest(glide), flush=True)
    return {'coordinate': NEW, 'sha256': new_sha, 'aar': str(new),
            'native_sha256': {abi: new_native[abi]['elf']['sha256'] for abi in ABIS}}


def prepare(root, work, env, deadline, producer, command, audit, readelf, gradle_script):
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
    candidate = None
    try:
        producer['run_step']('host-native-avif-candidate', command(root, env) + [':app:fingmiResolveAvifCandidate'],
                             root, env, work / 'logs', deadline, 90)
        rows = json.loads((root / 'fingmi-avif-candidate.json').read_text(encoding='utf-8'))
        require(isinstance(rows, list) and len(rows) == 1, 'candidate artifact selection')
        new = exact_aar(rows[0], NEW, env)
        candidate = qualify(original[OLD], new, original[GLIDE], root / 'avif-qualification', audit, env, deadline, producer, readelf)
    except (RuntimeError, OSError, urllib.error.URLError, subprocess.CalledProcessError, BadZipFile, ET.ParseError) as exc:
        # Diagnostic baseline is allowed to finish the four-APK inventory;
        # it can never reach export. HTTP429/SystemExit is not caught.
        print('HOST_AVIF_NOT_QUALIFIED', str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__,
              'BASELINE_DIAGNOSTIC_NO_EXPORT', flush=True)
    if candidate is not None:
        with app.open('a', encoding='utf-8') as f:
            f.write("\ndependencies { constraints { implementation('" + NEW + "') { version { strictly('" +
                    NEW.rsplit(':', 1)[1] + "') } } } }\n")
        (root / 'fingmi-host-native-runtime.json').unlink()
        producer['run_step']('host-native-selected-runtime', command(root, env) + [':app:fingmiInspectHostNativeRuntime'],
                             root, env, work / 'logs', deadline, 120)
        after, chosen = runtime_inventory(root, env, NEW, audit)
        def unchanged(rows):
            return {k: v for k, v in rows.items() if not k[1].startswith(OLD.rsplit(':', 1)[0] + ':')}
        require(unchanged(before) == unchanged(after) and digest(chosen[NEW]) == candidate['sha256'] and
                str(chosen[NEW]) == candidate['aar'], 'actual selected runtime input drift beyond AVIF')
        print('PASS_HOST_AVIF_SELECTED_BOTH_RUNTIME_GRAPHS', candidate['sha256'], flush=True)
    result = {'qualified': candidate is not None, 'candidate': candidate}
    (root / RECEIPT).write_text(json.dumps(result, sort_keys=True), encoding='utf-8')
    return result


def verify_packaged_avif(lib, abi, candidate, env, producer, deadline):
    require(candidate and candidate['coordinate'] == NEW, 'unqualified AVIF package input')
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
