#!/usr/bin/env python3
"""Rebuild a selected, source-only Media3 Java closure; never deploy to app/libs."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from io import BytesIO
from zipfile import ZipFile
import xml.etree.ElementTree as ET

REF = '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
MODULES = ('common', 'database', 'datasource', 'datasource_okhttp', 'ui_danmaku')
GRADLE_SHA = 'b84e04fa845fecba48551f425957641074fcc00a88a84d2aae5808743b35fc85'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def git_blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def source_allowed(path):
    if not path or any(p in ('', '.', '..', '.git') for p in path.split('/')) or '\\' in path:
        return False
    if path == 'gradle/wrapper/gradle-wrapper.jar':
        return True
    if path in ('LICENSE', 'NOTICE', 'gradlew', 'gradle.properties', 'settings.gradle.kts', 'build.gradle.kts'):
        return True
    if not re.search(r'\.(?:java|kt|kts|xml|properties|toml|pro|txt|md|aidl|png|webp|json|proto)$', path):
        return False
    return (path.startswith(('gradle/', 'build-logic/', 'build-logic-settings/'))
            or any(path.startswith(f'libraries/{m}/src/main/')
                   or path in tuple(f'libraries/{m}/{n}' for n in ('build.gradle.kts', 'proguard-rules.txt', 'README.md'))
                   for m in MODULES))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, 'Unexpected source redirect', headers, fp)


def retrieve(root, row):
    path = row['path']
    url = 'https://raw.githubusercontent.com/FongMi/media/' + REF + '/' + urllib.parse.quote(path, safe='/')
    request = urllib.request.Request(url, headers={'User-Agent': 'FingMi-pinned-source-build'})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        require(response.geturl() == url, 'source endpoint drift')
        data = response.read(row['bytes'] + 1)
    require(len(data) == row['bytes'] and git_blob(data) == row['blob'], 'media source blob drift: ' + path)
    dest = root / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        out.write(data)


def patch_exact(path, row):
    data = path.read_bytes()
    require(git_blob(data) == row['base'], 'media port base drift: ' + row['path'])
    for old, new in row['edits']:
        a, b = old.encode(), new.encode()
        require(a and data.count(a) == 1, 'media port anchor drift: ' + row['path'])
        data = data.replace(a, b, 1)
    require(git_blob(data) == row['result'], 'media port output drift: ' + row['path'])
    path.write_bytes(data)
    print('MEDIA_JAVA_PORT', row['path'], row['base'], row['result'], flush=True)


def configure(root, plan, test):
    settings = root / 'settings.gradle.kts'
    data = settings.read_text(encoding='utf-8')
    anchor = '  if (moduleInfo.includeInCompositeBuild || gradle.parent == null) {'
    names = ', '.join('"' + m['name'] + '"' for m in plan['modules'])
    require(data.count(anchor) == 1, 'Media3 settings anchor drift')
    settings.write_text(data.replace(anchor, '  if (gradleName in setOf(' + names
        + ') && (moduleInfo.includeInCompositeBuild || gradle.parent == null)) {', 1), encoding='utf-8')
    for row in plan['modules']:
        path = root / 'libraries' / row['dir'] / 'build.gradle.kts'
        text = path.read_text(encoding='utf-8')
        # The original module production dependencies, plugins, catalog and source
        # stay intact. This isolated source-only closure contains no upstream tests.
        lines = []
        for line in text.splitlines(keepends=True):
            if re.match(r'\s*(?:testImplementation|androidTestImplementation|androidTestRuntimeOnly)\(', line):
                require(line.strip().endswith(')'), 'unexpected multiline test dependency')
                if row['dir'] == 'ui_danmaku' and line.strip() == 'testImplementation(libs.junit)':
                    lines.append(line)
            else:
                lines.append(line)
        if row['dir'] == 'ui_danmaku':
            require(git_blob(text.encode()) == 'c5f06b78b92d8b44b0467a3cd022b1f386ed53a1'
                    and sum(line.strip() == 'testImplementation(libs.junit)' for line in lines) == 1,
                    'fixed Danmaku module/JUnit dependency drift')
            # AGP 9.0 host test variant API, only for this disposable module.
            lines.append("""
val fingmiComponents = extensions.getByType(com.android.build.api.variant.AndroidComponentsExtension::class.java)
fingmiComponents.beforeVariants(fingmiComponents.selector().withBuildType("release")) { builder ->
    val unit = requireNotNull((builder as? com.android.build.api.variant.HasHostTestsBuilder)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE)) {
        "Media3 release unit test builder absent"
    }
    unit.enable = true
    println("MEDIA_RELEASE_UNIT_TEST_BUILDER_ENABLED")
}
fingmiComponents.onVariants(fingmiComponents.selector().withBuildType("release")) { variant ->
    check((variant as? com.android.build.api.variant.HasHostTests)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE) != null) {
        "Media3 release unit test model absent"
    }
    println("MEDIA_RELEASE_UNIT_TEST_MODEL_PRESENT")
}
""")
        path.write_text(''.join(lines), encoding='utf-8')
    wrapper = root / 'gradle/wrapper/gradle-wrapper.properties'
    data = wrapper.read_text(encoding='utf-8')
    require('gradle-9.1.0-all.zip' in data and 'distributionSha256Sum=' not in data, 'media wrapper drift')
    with wrapper.open('a', encoding='utf-8') as out:
        out.write('\ndistributionSha256Sum=' + GRADLE_SHA + '\n')
    with (root / 'gradle.properties').open('a', encoding='utf-8') as out:
        out.write('\nandroid.builder.sdkDownload=false\norg.gradle.java.installations.auto-download=false\n'
                  'org.gradle.java.installations.auto-detect=false\n')
    for row in plan['patches']:
        patch_exact(root / row['path'], row)
    target = root / 'libraries/ui_danmaku/src/test/java/androidx/media3/ui/danmaku/DanmakuTimelineSnapshotTest.java'
    require(git_blob(test.read_bytes()) == plan['test_blob'] and not target.exists(), 'media test drift')
    target.parent.mkdir(parents=True)
    shutil.copyfile(test, target)


def verify_outputs(root, plan):
    seen = set()
    drifts = []
    for row in plan['modules']:
        module = root / 'libraries' / row['dir']
        archives = [p for p in module.rglob(row['name'] + '-release.aar') if 'outputs' in p.parts]
        require(len(archives) == 1, 'missing/ambiguous media AAR: ' + row['name'])
        aar = archives[0]
        actual = sha256(aar)
        print('MEDIA_SOURCE_AAR', row['name'], aar.stat().st_size, actual, flush=True)
        with ZipFile(aar) as z:
            names = z.namelist()
            require(len(names) == len(set(names)) and z.testzip() is None
                    and not any(n.lower().endswith(('.so', '.aar', '.apk', '.a', '.dll')) for n in names)
                    and [n for n in names if n.endswith('.jar')] == ['classes.jar'],
                    'unexpected media AAR payload: ' + row['name'])
            jar_data = z.read('classes.jar')
        with ZipFile(BytesIO(jar_data)) as z:
            names = z.namelist()
            classes = {n for n in names if n.endswith('.class')}
            require(len(names) == len(set(names)) and z.testzip() is None
                    and row['required_class'] in classes and not seen.intersection(classes),
                    'media class closure/duplicate: ' + row['name'])
            seen.update(classes)
        if row['historical_aar_sha256'] and actual != row['historical_aar_sha256']:
            drifts.append(row['name'])
        if row['dir'] == 'ui_danmaku':
            jar = root / 'inspect-danmaku.jar'
            jar.write_bytes(jar_data)
            api = subprocess.check_output(['javap', '-classpath', str(jar), '-public', '-s',
                                            'androidx.media3.ui.danmaku.DanmakuController'], text=True)
            require(re.search(r'getItems\(\);\s*descriptor: \(\)Ljava/util/List;', api),
                    'missing real timeline snapshot API')
    reports = list((root / 'libraries/ui_danmaku').rglob('TEST-androidx.media3.ui.danmaku.DanmakuTimelineSnapshotTest.xml'))
    require(len(reports) == 1, 'no unique real timeline JUnit report')
    report = ET.parse(reports[0]).getroot()
    expected = {'emptyAndWindowOperationsKeepIdentity', 'sortedChunksAndEqualTimesUseActualTimelineOrder',
                'immutableSnapshotSurvivesClear', 'emptyMergeAndUnchangedReplacementKeepIdentity',
                'actualPayloadFieldsAndGradientArePreserved'}
    cases = report.findall('testcase')
    require(int(report.get('tests', '0')) == 5 and all(int(report.get(k, '0')) == 0
            for k in ('failures', 'errors', 'skipped')) and len(cases) == 5
            and {c.get('name') for c in cases} == expected
            and all(c.get('classname') == 'androidx.media3.ui.danmaku.DanmakuTimelineSnapshotTest'
                    and not any(c.find(k) is not None for k in ('failure', 'error', 'skipped')) for c in cases),
            'timeline JUnit failure or testcase identity drift')
    print('PASS_MEDIA_TIMELINE_JUNIT', 5, flush=True)
    require(not drifts, 'historical same-source AAR byte drift (not promoted): ' + ','.join(drifts))
    print('PASS_MEDIA_JAVA_SOURCE_CLOSURE_5_NO_APK_NO_UPLOAD', flush=True)


def main():
    require(len(sys.argv) == 3, 'usage: build-media-java.py <ported-candidate> <scratch-parent>')
    src, scratch = map(lambda p: Path(p).resolve(), sys.argv[1:])
    lock = json.loads((src / 'UPSTREAM.lock.json').read_bytes())
    raw = (src / 'migration/media-java-source.json').read_bytes()
    require(git_blob(raw) == lock['media_java_source']['manifest_blob'], 'media manifest identity drift')
    plan = json.loads(raw)
    rows = plan['files']
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == REF
            and plan['tree'] == 'b7a4d78a2168bd5065034d37a242b7e51785ea4e'
            and tuple(m['dir'] for m in plan['modules']) == MODULES
            and len(rows) == plan['source_count'] == 302
            and len({r['path'] for r in rows}) == len(rows)
            and sum(r['bytes'] for r in rows) == plan['source_bytes'] <= 4 * 1024 * 1024
            and all(source_allowed(r['path']) and r['mode'] in ('100644', '100755')
                    and isinstance(r['bytes'], int) and 0 <= r['bytes'] < 2 * 1024 * 1024
                    and re.fullmatch(r'[0-9a-f]{40}', r['blob']) for r in rows),
            'media source selection drift')
    sdk = Path(os.environ['ANDROID_HOME'])
    android = sdk / 'platforms/android-36'
    require((android / 'android.jar').is_file() and re.search(r'(?m)^AndroidVersion\.ApiLevel\s*=\s*36\s*$',
            (android / 'source.properties').read_text()), 'preinstalled SDK36 missing or wrong')
    print('MEDIA_SDK36_JAR', sha256(android / 'android.jar'), flush=True)
    with tempfile.TemporaryDirectory(prefix='fingmi-media-java-', dir=scratch) as tmp:
        root = Path(tmp)
        deadline = time.monotonic() + 300
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for i in range(0, len(rows), 4):
                require(time.monotonic() < deadline, 'media source acquisition deadline')
                # Do not queue all requests: a rate-limit/error stops later batches.
                for _ in pool.map(lambda row: retrieve(root, row), rows[i:i+4]):
                    pass
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                == {r['path'] for r in rows}, 'media source materialization drift')
        require(git_blob((root / 'LICENSE').read_bytes()) == plan['license_blob'], 'media LICENSE drift')
        print('PASS_MEDIA_SELECTED_SOURCE', len(rows), plan['source_bytes'], flush=True)
        configure(root, plan, src / 'migration/DanmakuTimelineSnapshotTest.java')
        require(not (root / 'app').exists(), 'isolated media build configured app')
        env = dict(os.environ)
        offline = ['--offline'] if env.get('FINGMI_GRADLE_OFFLINE') == '1' else []
        command = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache',
                   '--console=plain', '--max-workers=2', *offline,
                   '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
                   '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
        model = subprocess.run(command + [':lib-ui-danmaku:tasks', '--all'], cwd=root, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, timeout=300)
        # Retain actual configuration failure in the read-only candidate job log.
        if model.returncode:
            print(model.stdout[-12000:], flush=True)
            raise RuntimeError('Media3 Gradle model query failed')
        actual = {m.group(1) for line in model.stdout.splitlines()
                  if (m := re.fullmatch(r'(test(?:Debug|Release)UnitTest)(?:\s+-\s+.*)?', line.strip()))}
        print('MEDIA_UNIT_TEST_TASK_MODEL', ' '.join(sorted(actual)) or 'NONE', flush=True)
        require('MEDIA_RELEASE_UNIT_TEST_BUILDER_ENABLED' in model.stdout.splitlines()
                and 'MEDIA_RELEASE_UNIT_TEST_MODEL_PRESENT' in model.stdout.splitlines()
                and 'testReleaseUnitTest' in actual, 'Media3 release unit test task/model absent')
        subprocess.run(command + [*(':' + row['name'] + ':assembleRelease' for row in plan['modules']),
                       ':lib-ui-danmaku:testReleaseUnitTest', '--tests',
                       'androidx.media3.ui.danmaku.DanmakuTimelineSnapshotTest'],
                       cwd=root, env=env, check=True, timeout=1200)
        verify_outputs(root, plan)


if __name__ == '__main__':
    main()
