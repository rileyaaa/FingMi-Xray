#!/usr/bin/env python3
"""One bounded diagnostic of fixed public POMs and existing normal Gradle cache.
No dependency JAR downloads, alternate repositories, retries, or product builds.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

GOOGLE = 'https://dl.google.com/dl/android/maven2/'
CENTRAL = 'https://repo.maven.apache.org/maven2/'
LIMIT = 128 * 1024
MARKER = 'com.android.library:com.android.library.gradle.plugin:9.5.1'
AGP = 'com.android.tools.build:gradle:9.5.1'
# coordinate, repository, independently known POM digest, JAR digest, JAR size.
# Sources: docs/evidence/dependency-recovery-46293583044.json (3544a0ce...).
ROWS = (
    (MARKER, GOOGLE, None, None, None),
    (AGP, GOOGLE, None, None, None),
    ('org.nanohttpd:nanohttpd:2.3.1', CENTRAL,
     ('sha256', '567769c8e846fa98d24e656ac54f2a992226fa21086979f29b6ea44cdb8d91e3'),
     'de864c47818157141a24c9acb36df0c47d7bf15b7ff48c90610f3eb4e5df0e58', 51211),
    ('org.robolectric:android-all-instrumented:9-robolectric-4913185-2-i7', CENTRAL, None,
     'dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7', 106130412),
    ('org.robolectric:android-all-instrumented:16-robolectric-13921718-i7', CENTRAL, None,
     '16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec', 213431622),
    ('org.apache.commons:commons-compress:1.28.0', CENTRAL,
     ('sha512', '8e146052d06e3018b7336a52fbbe979b73e2cd1d318fe9fdb37e22f5ee39e65992351ce5278dc4da34a59256f797882d16b6dee34684742a8a5bfb4f0998d82f'),
     'e1522945218456f3649a39bc4afd70ce4bd466221519dba7d378f2141a4642ca', None),
)


def emit(label, **data):
    print(label, json.dumps(data, sort_keys=True), flush=True)


def names(coord):
    group, artifact, version = coord.split(':')
    return group, artifact, version, artifact + '-' + version


def pom_check(body, coord, pin):
    if b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
        return 'INVALID_XML'
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return 'INVALID_XML'
    ns = '{http://maven.apache.org/POM/4.0.0}' if root.tag.startswith('{') else ''
    if root.tag != ns + 'project':
        return 'INVALID_POM'
    def value(node, key):
        return node.findtext(ns + key, default='').strip() if node is not None else ''
    parent = root.find(ns + 'parent')
    actual = (value(root, 'groupId') or value(parent, 'groupId'),
              value(root, 'artifactId'),
              value(root, 'version') or value(parent, 'version'))
    if ':'.join(actual) != coord:
        return 'COORDINATE_MISMATCH'
    if coord == MARKER:
        deps = root.findall(ns + 'dependencies/' + ns + 'dependency')
        if AGP not in {':'.join(value(d, k) for k in ('groupId', 'artifactId', 'version')) for d in deps}:
            return 'AGP_MARKER_TARGET_MISMATCH'
    if pin and hashlib.new(pin[0], body).hexdigest() != pin[1]:
        return 'POM_PIN_MISMATCH'
    return 'PIN_MATCH' if pin else 'POM_OBSERVED_NO_INDEPENDENT_PIN'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_pom(row, opener):
    coord, origin, pin, _, _ = row
    group, artifact, version, stem = names(coord)
    url = origin + group.replace('.', '/') + '/' + artifact + '/' + version + '/' + stem + '.pom'
    req = urllib.request.Request(url, headers={'User-Agent': 'FingMi-fixed-dependency-probe/1',
                                               'Accept': 'application/xml,text/xml,*/*',
                                               'Accept-Encoding': 'identity'})
    data = dict(coordinate=coord, url=url)
    try:
        with opener.open(req, timeout=8) as response:
            code = response.status
            if code != 200:
                return dict(data, http=code, result='HTTP_' + str(code))
            body = response.read(LIMIT + 1)
            if len(body) > LIMIT:
                return dict(data, http=code, result='BODY_LIMIT')
            return dict(data, http=code, result=pom_check(body, coord, pin),
                        bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        return dict(data, http=code, result='HTTP_' + str(code))
    except (OSError, urllib.error.URLError, ValueError) as exc:
        reason = getattr(exc, 'reason', exc)
        return dict(data, http=None, result='NETWORK_ERROR', error_type=type(reason).__name__)


def network_rows(rows, getter, report):
    limited = False
    results = []
    for row in rows:
        if limited:
            result = dict(coordinate=row[0], http=None, result='NOT_RUN_AFTER_429')
        else:
            result = getter(row)
            limited = result['http'] == 429
        results.append(result)
        report('DEPENDENCY_POM', **result)
    return results


def file_hash(path, algorithm):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def cache_file(cache, row, ext):
    coord, _, pom_pin, jar_pin, size = row
    group, artifact, version, stem = names(coord)
    parent = cache / group / artifact / version
    files = sorted(parent.glob('*/' + stem + '.' + ext))
    if not files:
        emit('DEPENDENCY_CACHE', coordinate=coord, kind=ext, result='ABSENT')
        return False
    if len(files) > 8:
        emit('DEPENDENCY_CACHE', coordinate=coord, kind=ext, result='TOO_MANY')
        return False
    ok = True
    for path in files:
        if not path.is_file() or path.resolve() != path or not path.is_relative_to(cache):
            emit('DEPENDENCY_CACHE', coordinate=coord, kind=ext, result='UNSAFE_PATH')
            ok = False
            continue
        actual_size = path.stat().st_size
        cap = LIMIT if ext == 'pom' else (size or 128 * 1024 * 1024)
        if not 0 < actual_size <= cap:
            emit('DEPENDENCY_CACHE', coordinate=coord, kind=ext, result='SIZE_MISMATCH_OR_LIMIT',
                 bytes=actual_size)
            ok = False
            continue
        sha256 = file_hash(path, 'sha256')
        sha1 = file_hash(path, 'sha1')
        canonical = path.parent.name == sha1.lstrip('0')
        if ext == 'pom':
            check = pom_check(path.read_bytes(), coord, pom_pin)
        elif jar_pin:
            check = 'PIN_MATCH' if sha256 == jar_pin and (size is None or size == actual_size) else 'JAR_PIN_MISMATCH'
        else:
            check = 'JAR_OBSERVED_NO_INDEPENDENT_PIN'
        valid = canonical and check in ('PIN_MATCH', 'POM_OBSERVED_NO_INDEPENDENT_PIN',
                                        'JAR_OBSERVED_NO_INDEPENDENT_PIN')
        emit('DEPENDENCY_CACHE', coordinate=coord, kind=ext, result=check,
             canonical_sha1=canonical, bytes=actual_size, sha256=sha256, sha1=sha1)
        ok = ok and valid
    return ok


def run_bounded(args, project, env, timeout):
    proc = subprocess.Popen(args, cwd=project, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            start_new_session=True, text=True, errors='replace')
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        return None, ''
    return proc.returncode, out


def gradle_probe(src, home, work):
    # No wrapper bootstrap: --offline does not prevent a wrapper ZIP download.
    # Existing exact wrapper installations and the runner's normal Gradle are
    # diagnostic inputs only, not a replacement or new production toolchain.
    env = dict(os.environ, GRADLE_USER_HOME=str(home))
    java = env.get('JAVA_HOME_21_X64')
    if not java or not (Path(java) / 'bin/java').is_file():
        emit('DEPENDENCY_GRADLE', result='NOT_RUN_JDK21_ABSENT')
        return False
    env['JAVA_HOME'] = java
    env['PATH'] = str(Path(java) / 'bin') + os.pathsep + env['PATH']
    choices = [p for p in home.glob('wrapper/dists/gradle-9.7.1-bin/*/gradle-9.7.1/bin/gradle')
               if (p.parents[2] / 'gradle-9.7.1-bin.zip.ok').is_file()]
    installed = shutil.which('gradle')
    if installed:
        choices.append(Path(installed))
    exact = None
    for candidate in dict.fromkeys(choices):
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        rc, out = run_bounded([str(candidate), '--version'], work, env, 10)
        version = re.search(r'(?m)^Gradle ([0-9][0-9A-Za-z.+-]*)\s*$', out)
        version = version.group(1) if version else None
        emit('DEPENDENCY_GRADLE_VERSION', version=version, exit=rc)
        if rc == 0 and version == '9.7.1':
            exact = candidate
            break
    if exact is None:
        emit('DEPENDENCY_GRADLE', result='NOT_RUN_FIXED_GRADLE_NOT_INSTALLED_NO_BOOTSTRAP')
        return False
    # Exact original repository order and version catalog, no Foojay plugin,
    # app, buildSrc, Android module, or extra graph. Real plugin DSL resolution
    # is offline and may only consume already existing normal cache.
    settings = subprocess.check_output(['git', '-C', str(src), 'show',
                                       'd3a0b84b24cf6628d72a4dbc2be453875b005536:settings.gradle'])
    catalog = (src / 'gradle/libs.versions.toml').read_bytes()
    def blob(data):
        return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    if blob(settings) != '2676642e1bf14dda12ecf06aca1321b0a05a6fa3' or blob(catalog) != 'ffe897ef8fb96cc9e722893100d404fa66b186ce':
        raise RuntimeError('fixed plugin source drift')
    prefix = settings.split(b'\n\nplugins {', 1)[0]
    if prefix != b'pluginManagement {\n    repositories {\n        gradlePluginPortal()\n        mavenCentral()\n        google()\n    }\n}':
        raise RuntimeError('fixed repository order drift')
    (work / 'settings.gradle').write_bytes(prefix + b'\nrootProject.name = "fingmi-dependency-probe"\n')
    (work / 'gradle').mkdir()
    (work / 'gradle/libs.versions.toml').write_bytes(catalog)
    (work / 'build.gradle').write_text('plugins {\n    alias libs.plugins.android.library apply false\n}\n', encoding='utf-8')
    (work / 'gradle.properties').write_text('org.gradle.java.installations.auto-download=false\n', encoding='utf-8')
    rc, out = run_bounded([str(exact), '--offline', '--no-daemon', '--no-configuration-cache',
                           '--console=plain', '-Dorg.gradle.java.home=' + java, 'help'], work, env, 45)
    success = rc == 0 and 'BUILD SUCCESSFUL' in out
    emit('DEPENDENCY_GRADLE', result='OFFLINE_PLUGIN_RESOLVED' if success else
         ('TIMEOUT' if rc is None else 'OFFLINE_PLUGIN_FAILED'), exit=rc,
         marker_failure=MARKER in out or "Plugin [id: 'com.android.library'" in out,
         cache_miss=bool(re.search(r'no cached (?:version|resource)|not available for offline mode', out, re.I)),
         scope='fixed plugin DSL only; full recovery and buildSrc NOT_RUN')
    return success


def selftest():
    calls = []
    def get(row):
        calls.append(row[0])
        return dict(coordinate=row[0], http=429 if len(calls) == 2 else 200, result='TEST')
    results = network_rows(ROWS, get, lambda *a, **kw: None)
    assert calls == [MARKER, AGP] and all(r['result'] == 'NOT_RUN_AFTER_429' for r in results[2:])
    body = b'<project><groupId>g</groupId><artifactId>a</artifactId><version>v</version></project>'
    assert pom_check(body, 'g:a:v', None) == 'POM_OBSERVED_NO_INDEPENDENT_PIN'
    assert pom_check(body, 'g:a:v', ('sha256', hashlib.sha256(body).hexdigest())) == 'PIN_MATCH'
    assert pom_check(body, 'g:a:v', ('sha256', '0' * 64)) == 'POM_PIN_MISMATCH'
    assert pom_check(body, 'g:a:x', None) == 'COORDINATE_MISMATCH'
    assert pom_check(body, MARKER, None) == 'COORDINATE_MISMATCH'
    assert pom_check(b'<!DOCTYPE project><project/>', 'g:a:v', None) == 'INVALID_XML'
    print('DEPENDENCY_PROBE_SELFTEST_PASS', flush=True)


def main():
    if len(sys.argv) != 3:
        raise RuntimeError('usage: probe-fixed-dependencies.py <candidate> <owned-parent>')
    src, parent = (Path(p).resolve() for p in sys.argv[1:])
    selftest()
    home = Path(os.environ.get('GRADLE_USER_HOME', str(Path.home() / '.gradle'))).resolve()
    cache = home / 'caches/modules-2/files-2.1'
    # Inspect existing cache before Gradle can change any metadata.
    cache_results = []
    for row in ROWS:
        cache_results.append(cache_file(cache, row, 'pom'))
        if row[0] != MARKER:
            cache_results.append(cache_file(cache, row, 'jar'))
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    results = network_rows(ROWS, lambda row: request_pom(row, opener), emit)
    with tempfile.TemporaryDirectory(prefix='fingmi-dependency-probe-', dir=parent) as tmp:
        gradle_ok = gradle_probe(src, home, Path(tmp))
    pom_ok = all(r['result'] in ('PIN_MATCH', 'POM_OBSERVED_NO_INDEPENDENT_PIN') for r in results)
    emit('DEPENDENCY_PROBE_TERMINAL', pom_ok=pom_ok, cache_files_ok=all(cache_results),
         offline_plugin_ok=gradle_ok, full_recovery_proven=False,
         full_build='NOT_RUN', sdk_download='NOT_RUN', apk='NOT_RUN')
    return 0 if pom_ok and all(cache_results) and gradle_ok else 1


if __name__ == '__main__':
    sys.exit(main())
