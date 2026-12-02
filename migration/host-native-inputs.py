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


def runtime_inventory(root, env, version, audit):
    data = json.loads((root / 'fingmi-host-native-runtime.json').read_text(encoding='utf-8'))
    require(set(data) == {'rows', 'edges'}, 'actual runtime inventory shape')
    keys = {}
    selected = {}
    for scope in SCOPES:
        edges = [x for x in data['edges'] if x['configuration'] == scope]
        require(edges == [{'configuration': scope, 'from': GLIDE, 'requested': OLD, 'selected': version}],
                'actual Glide AVIF dependency edge drift ' + scope)
        print('HOST_AVIF_ACTUAL_EDGE', scope, GLIDE, OLD, version, flush=True)
        rows = [x for x in data['rows'] if x['configuration'] == scope]
        require(rows, 'runtime artifact inventory absent ' + scope)
        for row in rows:
            p = artifact_path(row, env)
            k = (scope, row['coordinate'], p.name)
            require(k not in keys, 'duplicate runtime artifact')
            keys[k] = p
        selected[scope] = {}
        for coord in (version, GLIDE):
            matches = [row for row in rows if row['coordinate'] == coord]
            require(len(matches) == 1, 'actual AAR selection missing or ambiguous ' + coord)
            selected[scope][coord] = exact_aar(matches[0], coord, env)
        require(sum(row['coordinate'].startswith(OLD.rsplit(':', 1)[0] + ':') for row in rows) == 1,
                'multiple AVIF versions')
    require(set(x['configuration'] for x in data['rows']) == set(SCOPES) and len(data['edges']) == 2,
            'unexpected runtime scope')
    # All external resolved AARs/JARs, not just the first failing provider.
    # Unpack ARM native members only; other ABIs are not in the owned APK split.
    by_file = {}
    for (scope, coord, name), path in keys.items():
        if path.suffix not in ('.aar', '.jar'):
            continue
        with ZipFile(path) as z:
            has_native = any(n.lower().endswith('.so') and ('/arm64-v8a/' in n or '/armeabi-v7a/' in n)
                             for n in z.namelist())
        if has_native:
            if path not in by_file:
                rows, errors = audit['native_inventory'](path, coord)
                by_file[path] = {'rows': rows, 'errors': errors, 'sha256': digest(path)}
            info = by_file[path]
            print('HOST_NATIVE_RUNTIME_PROVIDER', scope, coord, name, info['sha256'], len(info['rows']),
                  json.dumps(info['errors']), flush=True)
    for coord in (version, GLIDE):
        require(selected[SCOPES[0]][coord] == selected[SCOPES[1]][coord], 'flavor AAR identity mismatch ' + coord)
    return keys, selected[SCOPES[0]]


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
        api = {}
        for name in sorted(declared):
            cls = name[:-6].replace('/', '.')
            api[cls] = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap', '-p', '-s', '-classpath', jar, cls],
                                          folder, env, deadline=deadline)
        native = {}
        for abi in ABIS:
            target = folder / (abi + '-' + AVIF_SO)
            target.write_bytes(z.read('jni/' + abi + '/' + AVIF_SO))
            result = audit['elf'](target.read_bytes(), abi)
            symbols = producer['output']([readelf, '--dyn-syms', '--wide', target], folder, env, deadline=deadline)
            exports = {line.split()[-1] for line in symbols.splitlines() if ' UND ' not in line and
                       re.search(r'\b(?:Java_org_aomedia_avif_android_AvifDecoder_\w+|JNI_OnLoad)$', line)}
            dynamic = producer['output']([readelf, '-dW', target], folder, env, deadline=deadline)
            require(re.search(r'\(SONAME\).*\[libavif_android\.so\]', dynamic), 'AVIF SONAME')
            needed = sorted(re.findall(r'\(NEEDED\).*\[([^\]]+)\]', dynamic))
            require(exports and any(s.startswith('Java_') for s in exports), 'AVIF JNI exports absent')
            print('HOST_AVIF_ACTUAL_AAR_ELF', aar.name, abi, json.dumps(result, sort_keys=True), flush=True)
            print('HOST_AVIF_ACTUAL_AAR_JNI', aar.name, abi, json.dumps(sorted(exports)), json.dumps(needed), flush=True)
            native[abi] = {'elf': result, 'exports': sorted(exports), 'needed': needed}
    return api, native


def qualify(old, new, glide, folder, audit, env, deadline, producer, readelf):
    folder.mkdir()
    old_sha = verify_origin(old, OLD, env, deadline, producer)
    new_sha = verify_origin(new, NEW, env, deadline, producer)
    old_api, old_native = jar_and_native(old, folder / 'old', audit, producer, env, deadline, readelf)
    new_api, new_native = jar_and_native(new, folder / 'new', audit, producer, env, deadline, readelf)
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
