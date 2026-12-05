#!/usr/bin/env python3
"""Same-author fontconfig source port, real source/AAR tests and native consumption.

No libass JNI/dual-track/renderer claim. This focused lane never resolves
Robolectric, installs system packages, builds FFmpeg/MPV, or creates an APK.
Only the observed occupied package directory has a pinned metadata rule;
all original class and payload checks remain mandatory. Actual Linux libass
consumes installed or verified official runner-only library bytes.
"""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

MEDIA = 'migration/build-media-java.py'
MEDIA_BLOB = 'acd1a17a7bf85c05d530950366e7ba16ffef3e54'
MANIFEST = 'migration/native-media-source.json'
MANIFEST_BLOB = '81a7f4e07dfae4d373e865c1dcf7d20d51d76385'
OPS = 'migration/adopt-audio-source-port.py'
OPS_BLOB = 'c822938157278258e33a7e84fde16676d9083d5b'
PORT = 'migration/libass-font/LibassFontConfig.java'
PORT_BLOB = 'a845c8e88f5096360e3a231a79f422e2dadc50b3'
TEST = 'migration/libass-font/LibassFontConfigContract.java'
TEST_BLOB = 'bc9feabc4171116f185b46ec00bb024a499a3f1b'
CONSUMPTION = 'migration/libass-font/verify-consumption.py'
CONSUMPTION_BLOB = '10fc43a6e1bd23155628445716e61f69abc69bf5'
RUNNER_LIBASS = 'migration/libass-font/prepare-runner-libass.py'
RUNNER_LIBASS_BLOB = '187c55932440bdbb50c3ff0a3f9656dacdd05f4d'
HARNESS = 'migration/libass-font/LibassNativeFontContract.c'
HARNESS_BLOB = '67b0b94f6a898e85ad96980bf5c26c00757b7b89'
LICENSE = 'd645695673349e3947e8e5ae42332d0ac3164cd7'
REF = '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
OLD = 'libraries/mpvplayer/src/main/java/androidx/media3/mpvplayer/options/MpvAndroidFontConfig.java'
OLD_BLOB = '2b2ab5e722bff6ce70915a9b948531538ada1dd8'
OLD_BYTES = 3087
HOST = {
    'app/src/main/java/com/fongmi/android/tv/player/subtitle/AndroidFontConfig.java':
        '8f682233617540e428c48fa4263a8ef409a145e4',
    'app/src/main/java/com/fongmi/android/tv/player/subtitle/ExternalFont.java':
        '6d91178353fbf391290c7820992e401fa03d39e7',
    'app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java':
        '1361170eb1591ddccdca79251fd6cd6d0b17da9c',
    'catvod/src/main/java/com/github/catvod/utils/Path.java':
        '3af3d32987f60a3dd3bff1fe5c82a9bde2f5d149',
}
TARGET = 'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/libass/LibassFontConfig.java'
CLASS = 'androidx/media3/exoplayer/libass/LibassFontConfig.class'
CLASS_NAME = 'androidx.media3.exoplayer.libass.LibassFontConfig'
FONT_FILES = (
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    '/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
)

def require(ok, why):
    if not ok:
        raise RuntimeError('libass font configuration: ' + why)

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def fixed(root, name, oid):
    path = root / name
    require(path.is_file() and path.resolve() == path, 'missing/linked input ' + name)
    data = path.read_bytes()
    require(blob(data) == oid, 'fixed input drift ' + name)
    return data

def helper(src, name, oid):
    fixed(src, name, oid)
    return runpy.run_path(str(src / name))

def preflight(src):
    fixed(src, PORT, PORT_BLOB)
    fixed(src, TEST, TEST_BLOB)
    fixed(src, CONSUMPTION, CONSUMPTION_BLOB)
    fixed(src, RUNNER_LIBASS, RUNNER_LIBASS_BLOB)
    fixed(src, HARNESS, HARNESS_BLOB)
    fixed(src, MEDIA, MEDIA_BLOB)
    fixed(src, MANIFEST, MANIFEST_BLOB)
    fixed(src, OPS, OPS_BLOB)
    helper(src, CONSUMPTION, CONSUMPTION_BLOB)['delta_selftest'](
        helper(src, OPS, OPS_BLOB)['delta'])
    fixed(src, 'LICENSE.md', 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7')
    paths = list(HOST)
    host, external, session, path = (fixed(src, n, HOST[n]).decode('utf-8') for n in paths)
    require(all(s in host for s in (
        'LibassFontConfig.write(temporary, Path.mpvCache(), ExternalFont.getDirectories(null))',
        'Path.move(temporary, output)', 'Path.clear(temporary)',
        'catch (IOException | SecurityException e)')),
        'actual host temporary publication contract')
    require(all(s in external for s in (
        'directories.add(getDirectory())', 'addDirectory(directories, getMpvDirectory())',
        'if (additionalDirectory != null) addDirectory(directories, additionalDirectory)')),
        'actual host font directory order')
    require('AndroidFontConfig.prepare()' in session and '.setFontConfig(fontConfigPath)' in session
            and 'Os.rename(source.getAbsolutePath(), target.getAbsolutePath())' in path,
            'actual host libass configuration / rename path')
    manifest = json.loads(fixed(src, 'migration/recovery-port.json',
        '84313f28efc294ef2661c9d1bd0f146e10babc33'))
    rows = [x for x in manifest['host_rows'] if x['path'] == paths[2]]
    require(len(rows) == 1 and rows[0]['base'] == 'dfde10b51a6605c6656126847b9c582a032e8c82'
            and rows[0]['result'] == HOST[paths[2]], 'fixed ported session identity')
    require(not any(x['path'] in (paths[0], paths[1], paths[3]) for x in
                    [*manifest.get('rows', []), *manifest['host_rows']]),
            'unexpected font host/path projection')
    print('PASS_LIBASS_FONT_FIXED_HOST_PREFLIGHT', flush=True)

def provenance(root, work, media):
    require(fixed(root, 'LICENSE', LICENSE) and media['REF'] == REF,
            'fixed Media3 Apache license/source identity')
    if (root / OLD).exists():
        original = fixed(root, OLD, OLD_BLOB)
    else:
        reference = work / 'font-reference'
        reference.mkdir()
        media['retrieve'](reference, {'path': OLD, 'blob': OLD_BLOB, 'bytes': OLD_BYTES})
        original = fixed(reference, OLD, OLD_BLOB)
    require(len(original) == OLD_BYTES and all(x.encode() in original for x in
            ('/system/fonts/', '/product/fonts/', 'Noto Serif', 'Roboto', 'Noto Sans',
             'Droid Sans Mono', 'Apache License')), 'historical fontconfig source contract')
    print('PASS_LIBASS_FONT_SAME_AUTHOR_APACHE_SOURCE', REF, OLD_BLOB, LICENSE, flush=True)

def command(env):
    cmd = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache',
           '--console=plain', '--max-workers=2', '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
           '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        cmd.append('--offline')
    return cmd

def run_step(label, cmd, cwd, env, logs, deadline, timeout=180):
    remaining = int(deadline - time.monotonic())
    require(remaining > 0, 'deadline before ' + label)
    path = logs / (label + '.log')
    with path.open('xb') as out:
        proc = subprocess.Popen([str(x) for x in cmd], cwd=cwd, env=env,
                                stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = proc.wait(timeout=min(timeout, remaining))
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            code = 124
    require(path.stat().st_size < 8 * 1024 * 1024, 'log cap ' + label)
    raw = path.read_text(encoding='utf-8', errors='replace')
    if code:
        print(raw[-12000:], flush=True)
        rate = re.search(r"Could not (?:GET|HEAD) 'https://repo\.maven\.apache\.org/maven2/[^'\r\n]+'\. Received status code 429(?: from server: Too Many Requests)?", raw)
        if rate and cmd[:2] == ['bash', 'gradlew']:
            env['FINGMI_GRADLE_OFFLINE'] = '1'
            print(rate.group(), flush=True)
            print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)
    else:
        print(raw[-2000:], flush=True)
    require(code == 0, label + ' exit ' + str(code))

def installed_owner(path, allowed):
    require(path.is_file() and path.resolve() == path, 'unavailable runner file ' + path.name)
    env = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8'}
    raw = subprocess.check_output(['/usr/bin/dpkg-query', '-S', str(path)],
                                  env=env, text=True, timeout=15).strip()
    owner, sep, target = raw.partition(': ')
    require(sep and target == str(path) and owner.split(':')[0] in allowed,
            'unreviewed runner package owner ' + path.name)
    version = subprocess.check_output(['/usr/bin/dpkg-query', '-W', '-f=' + chr(36) + '{Version}', owner],
                                      env=env, text=True, timeout=15).strip()
    require(re.fullmatch(r'[A-Za-z0-9.+:~_-]+', version), 'runner package version shape')
    print('LIBASS_FONT_RUNNER_INPUT', path.name, owner, version, path.stat().st_size, sha(path), flush=True)

def fc_output(program, config, folder, args):
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(folder), 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
           'XDG_CACHE_HOME': str(folder / 'xdg-cache'), 'FONTCONFIG_FILE': str(config),
           'FONTCONFIG_PATH': str(folder)}
    p = subprocess.run([str(program), *args], env=env, cwd=folder, text=True,
                       encoding='utf-8', stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    require(p.returncode == 0 and len(p.stdout) < 1024 * 1024,
            'actual Fontconfig command failed ' + program.name)
    require('Fontconfig error:' not in p.stderr, 'actual Fontconfig parse error')
    return p.stdout.splitlines()

def verify_config(src, work, jar, env, deadline, step, label):
    folder = work / ('libass-font-' + label)
    folder.mkdir()
    font = next((Path(p) for p in FONT_FILES if Path(p).is_file()), None)
    require(font is not None, 'no reviewed preinstalled runner font; no installation attempted')
    installed_owner(font, {'fonts-dejavu-core', 'fonts-liberation', 'fonts-liberation2'})
    fc_list = Path('/usr/bin/fc-list')
    installed_owner(fc_list, {'fontconfig'})
    fixtures = []
    for dirname in ('fonts & <custom> 中文', 'mpv fonts', 'excluded fonts'):
        directory = folder / dirname
        directory.mkdir()
        dest = directory / font.name
        shutil.copyfile(font, dest)
        require(sha(dest) == sha(font), 'font fixture copy drift')
        fixtures.append(dest)
    test = folder / Path(TEST).name
    test.write_bytes(fixed(src, TEST, TEST_BLOB))
    classes = folder / 'classes'
    classes.mkdir()
    step('libass-font-' + label + '-javac',
         ['javac', '--release', '21', '-cp', jar, '-d', classes, test],
         folder, env, work / 'logs', deadline, 60)
    step('libass-font-' + label + '-jvm',
         ['java', '-cp', str(classes) + os.pathsep + str(jar),
          'androidx.media3.exoplayer.libass.LibassFontConfigContract', folder, jar],
         folder, env, work / 'logs', deadline, 60)
    report = (work / 'logs' / ('libass-font-' + label + '-jvm.log')).read_text().splitlines()
    require(report == ['PASS_LIBASS_FONT_CONFIG_JVM 24'], 'actual Java contract result drift')
    api = subprocess.check_output(['javap', '-classpath', str(jar), '-public', '-s', CLASS_NAME],
                                  text=True, cwd=folder, env=env, timeout=30)
    require('(Ljava/io/File;Ljava/io/File;Ljava/util/List;)V' in api
            and 'static void write(' in api, 'actual TV public descriptor')
    selected = fc_output(fc_list, folder / 'fonts.conf', folder, ['-f', '%{file}\n'])
    omitted = fc_output(fc_list, folder / 'empty.conf', folder, ['-f', '%{file}\n'])
    expected = {str(p) for p in fixtures[:2]}
    require(expected <= set(selected) and str(fixtures[2]) not in selected
            and not set(map(str, fixtures)).intersection(omitted),
            'actual Fontconfig custom directory discovery/negative control')
    print('PASS_LIBASS_FONT_ACTUAL_CONFIG_CONSUMPTION', label, 24, 2,
          'NATIVE_HOST_FONTCONFIG_NOT_ANDROID_LIBASS_RENDERING', flush=True)
    return folder, font, fixtures[0], fixtures[1]

def adopt(src, root, work, aars, env, deadline, media, producer, native_state=None):
    preflight(src)
    provenance(root, work, media)
    ops = helper(src, OPS, OPS_BLOB)
    exo = aars['lib-exoplayer']
    before = ops['archive'](exo)
    consumption = helper(src, CONSUMPTION, CONSUMPTION_BLOB)
    baseline_snapshot = consumption['snapshot'](root, exo)
    require(CLASS not in before[1][0], 'font class already supplied by another producer')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    target = root / TARGET
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as out:
        out.write(fixed(src, PORT, PORT_BLOB))
    step = producer['run_step']
    step('libass-font-real-exoplayer-assemble', command(env) + [':lib-exoplayer:assembleRelease'],
         root, env, work / 'logs', deadline, 600)
    outputs = [p for p in (root / 'libraries/exoplayer').rglob('lib-exoplayer-release.aar')
               if 'outputs' in p.parts]
    require(outputs == [exo], 'actual exoplayer AAR path drift')
    after = ops['archive'](exo)
    candidate_snapshot = consumption['snapshot'](root, exo)
    consumption['report'](baseline_snapshot, candidate_snapshot)
    # Permit only the exact occupied directory observed in 46266621810;
    # no archive rewriting and no change to the shared byte-delta checker.
    require(before[0] == baseline_snapshot['jar'] and
            after[0] == candidate_snapshot['jar'], 'same classes.jar evidence identity')
    consumption['strict_package_delta'](baseline_snapshot, candidate_snapshot,
                                         before[1], after[1], ops['delta'])
    require(candidate_snapshot['inner'][CLASS]['bytes'] == 4096 and
            after[1][0][CLASS] == 'f016a29064ff1c5fa0c66fef9926df073595a167d60887289c6e0088ed26b894',
            'previously observed font class bytes drift')
    if set(aars) == {'lib-common', 'lib-exoplayer'}:
        require(sha(exo) == '8f5e49c6a0dd5bdf0dcc9c0c41dd9ea04d0aa9ca862547ba1e4a4929407c41a2'
                and hashlib.sha256(after[0]).hexdigest() ==
                    '7b04cc78372e6c81f220e48bbdba58fcbe8e2729e4613f165307f0a339f4ff05',
                '46266621810 exact candidate AAR/classes.jar drift')
        print('PASS_LIBASS_FONT_46266621810_EXACT_CANDIDATE_REPLAY', flush=True)
    print('PASS_LIBASS_FONT_OCCUPIED_PACKAGE_DIRECTORY_EXACT',
          'androidx/media3/exoplayer/libass/', 0, flush=True)
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'},
            'unrelated AAR drift')
    shas = {n: sha(p) for n, p in aars.items()}
    jar = work / 'libass-font-actual-aar.jar'
    jar.write_bytes(after[0])
    fixture = verify_config(src, work, jar, env, deadline, step, 'aar')
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR changed during Java contract')
    print('PASS_LIBASS_FONT_REAL_AAR_STRICT_DELTA', exo.stat().st_size, shas['lib-exoplayer'],
          1, len(others), after[1][0][CLASS], 'NO_ANDROID_RENDERER_OR_DEVICE', flush=True)
    if native_state is None:
        try:
            native_state = consumption['prepare'](src, work, env, deadline, step, media, installed_owner)
        except Exception:
            print('LIBASS_NATIVE_CONSUMER_AAR_NOT_RUN_TRUSTED_INPUT_UNAVAILABLE', flush=True)
            raise
    if not native_state:
        print('LIBASS_NATIVE_CONSUMER_AAR_NOT_RUN_PRIOR_NATIVE_GATE_FAILED', flush=True)
        raise RuntimeError('independent native consumer gate failed')
    consumption['verify'](native_state, work, fixture, deadline, step, 'aar')
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR changed during native contract')
    return {'shas': shas, 'added': {CLASS}}

def main(src, scratch, env):
    preflight(src)
    media = helper(src, MEDIA, MEDIA_BLOB)
    plan = json.loads(fixed(src, MANIFEST, MANIFEST_BLOB))
    excluded = ('decoder_ffmpeg', 'mpvplayer')
    rows = [r for r in plan['files'] if not r['path'].startswith(
        tuple('libraries/' + n + '/' for n in excluded))]
    modules = [m for m in plan['modules'] if m['dir'] not in excluded]
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == REF
            and plan['tree'] == 'b7a4d78a2168bd5065034d37a242b7e51785ea4e'
            and plan['license_blob'] == LICENSE
            and len(rows) == len({r['path'] for r in rows}) == 1159
            and sum(r['bytes'] for r in rows) == 11719892 and len(modules) == 9
            and all('/jni/' not in r['path'] and '/jniLibs/' not in r['path']
                    and not r['path'].endswith(('.so', '.a', '.aar', '.apk', '.dll')) for r in rows),
            'fixed Java-only source closure')
    with tempfile.TemporaryDirectory(prefix='fingmi-libass-font-', dir=scratch) as tmp:
        work = Path(tmp)
        root = work / 'media'
        root.mkdir()
        (work / 'logs').mkdir()
        deadline = time.monotonic() + 1500
        # Execute actual source first, without Gradle dependency resolution.
        # This cannot satisfy the later real AAR or Android renderer gate.
        standalone = work / 'source'
        standalone.mkdir()
        compiled = standalone / 'classes'
        compiled.mkdir()
        source = standalone / Path(PORT).name
        source.write_bytes(fixed(src, PORT, PORT_BLOB))
        run_step('libass-font-source-build', ['javac', '--release', '8', '-d', compiled, source],
                 standalone, env, work / 'logs', deadline, 60)
        source_jar = standalone / 'font.jar'
        run_step('libass-font-source-jar', ['jar', '--create', '--file', source_jar, '-C', compiled, '.'],
                 standalone, env, work / 'logs', deadline, 60)
        fixture = verify_config(src, work, source_jar, env, deadline, run_step, 'source')
        print('PASS_LIBASS_FONT_SOURCE_CONTRACT_ONLY_REAL_AAR_STILL_REQUIRED', flush=True)
        consumption = helper(src, CONSUMPTION, CONSUMPTION_BLOB)
        native_state = {}
        native_failed = False
        try:
            native_state = consumption['prepare'](src, work, env, deadline, run_step,
                                                  media, installed_owner)
        except Exception:
            traceback.print_exc()
            native_failed = True
            native_state = {}
            print('LIBASS_NATIVE_CONSUMER_SOURCE_NOT_RUN_TRUSTED_INPUT_UNAVAILABLE', flush=True)
        else:
            try:
                consumption['verify'](native_state, work, fixture, deadline, run_step, 'source')
            except Exception:
                traceback.print_exc()
                native_failed = True
                native_state = {}
                print('LIBASS_NATIVE_CONSUMER_SOURCE_FAILED_CONTINUE_INDEPENDENT_AAR', flush=True)

        acquisition = min(deadline, time.monotonic() + 360)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for i in range(0, len(rows), 8):
                require(time.monotonic() < acquisition, 'fixed source acquisition deadline')
                list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+8]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                == {r['path'] for r in rows}, 'exact source materialization')
        fixed(root, 'LICENSE', LICENSE)
        media['configure'](root, dict(plan, files=rows, modules=modules),
                           src / 'migration/DanmakuTimelineSnapshotTest.java')
        run_step('libass-font-baseline-aar', command(env) +
                 [':lib-common:assembleRelease', ':lib-exoplayer:assembleRelease'],
                 root, env, work / 'logs', deadline, 600)
        aars = {}
        for name in ('lib-common', 'lib-exoplayer'):
            files = [p for p in (root / 'libraries' / name.removeprefix('lib-')).rglob(name + '-release.aar')
                     if 'outputs' in p.parts]
            require(len(files) == 1, 'actual baseline AAR ' + name)
            aars[name] = files[0]
            print('LIBASS_FONT_BASELINE_AAR', name, files[0].stat().st_size, sha(files[0]), flush=True)
        expected = {
            'lib-common': 'f835fd9dca0dd562e56430dc0861b468888dbb85301cff314753f1dcdd1fc186',
            'lib-exoplayer': '6527da13a137bb02beda0b06fd913d44a2ec48faea69e301ebf2edef5183e388',
        }
        require(all(sha(aars[n]) == v for n, v in expected.items()),
                '46265563136 baseline bytes not reproduced; no same-input claim')
        print('PASS_LIBASS_FONT_46265563136_EXACT_BASELINE_REPLAY', flush=True)
        adopt(src, root, work, aars, env, deadline, media, {'run_step': run_step}, native_state)
        require(not native_failed, 'independent native consumer gate failed')
    print('PASS_SCOPED_LIBASS_FONT_ONLY_NO_ROBOLECTRIC_NATIVE_REBUILD_HOST_APK_OR_DEVICE', flush=True)

if __name__ == '__main__':
    require(len(sys.argv) == 3, 'usage: adopt-libass-font.py <candidate> <scratch-parent>')
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), dict(os.environ))
