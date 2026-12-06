#!/usr/bin/env python3
"""Rebuild the author's full native producer graph from pinned, licensed source.

Only runner-local libraries and AAR candidates. Never use official APK binaries,
old native caches, signing, uploads or an AV3A-bearing FFmpeg target archive.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback

DEPENDENCIES_BLOB = 'cecb71386b1f7a8cc3d64fed99771ce805c3736a'
LIBICONV_TRANSPORT_BLOB = 'bc45d6776cad061993b9567145bb3de5e09c3e60'
SOURCE_TRANSPORT = runpy.run_path(str(Path(__file__).with_name('native-source-transport.py')))
SourceCommandFailure = SOURCE_TRANSPORT['SourceCommandFailure']
ABIS = (('arm64-v8a', 'arm64'), ('armeabi-v7a', 'armv7l'))
SPLIT = {'lib' + x + '.so' for x in
         ('avcodec', 'avdevice', 'avfilter', 'avformat', 'avutil', 'swresample', 'swscale')}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def digest(path, algorithm='sha256'):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def libiconv_transport():
    path = Path(__file__).resolve().with_name('libiconv-transport.py')
    require(path.is_file() and not path.is_symlink() and path.resolve() == path and
            blob(path.read_bytes()) == LIBICONV_TRANSPORT_BLOB, 'fixed libiconv transport identity drift')
    return runpy.run_path(str(path))


def clean_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')
           and k not in ('GH_TOKEN', 'GITHUB_TOKEN', 'ANDROID_SIGNING_KEY',
                         'ANDROID_SIGNING_ALIAS', 'LIBPLACEBO_DESTDIR',
                         'CC', 'CXX', 'CFLAGS', 'CXXFLAGS', 'CPPFLAGS', 'LDFLAGS',
                         'CPATH', 'LIBRARY_PATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH',
                         'PKG_CONFIG_PATH', 'PKG_CONFIG_LIBDIR', 'PKG_CONFIG_SYSROOT_DIR')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0', GIT_ASKPASS='/bin/false',
               LC_ALL='C.UTF-8', cores=str(min(4, os.cpu_count() or 2)))
    return env


def budget_timeout(deadline, timeout, label, *, completed=False):
    if deadline is None:
        return timeout
    remaining = deadline - time.monotonic()
    require(remaining > 0, ('native step failed: ' + label + '-deadline-after-check') if completed
            else 'native build deadline before ' + label)
    return min(timeout, remaining)


def output(command, cwd, env, timeout=120, *, deadline=None):
    result = subprocess.check_output([str(x) for x in command], cwd=cwd, env=env,
                                     stderr=subprocess.STDOUT, text=True,
                                     timeout=budget_timeout(deadline, timeout, 'apk-verification')).strip()
    budget_timeout(deadline, timeout, 'apk-verification', completed=True)
    return result


def redacted_step_argv(command):
    """Bounded, fail-closed argv disclosure. No paths, arbitrary values or env."""
    safe = {'bash', 'gradlew', 'python3', 'python', 'java', 'javac', 'cmake',
            'ninja', 'make', 'git', 'clang', 'clang++', 'llvm-readelf',
            '--daemon', '--no-daemon', '--offline', '--stop',
            '--no-configuration-cache', '--console=plain', '--max-workers=2',
            '--continue', '--no-build-cache', '--rerun-tasks', '-c', '-o',
            '-shared', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror',
            '-fPIC', '-fvisibility=hidden', '-hW', '-lW', '-dW',
            '-p', '-s', '-classpath', '--release', '-d',
            'assembleRelease', 'assembleArm64Release', 'assembleArm32Release'}
    modules = ('app', 'lib-common', 'lib-exoplayer', 'lib-extractor', 'lib-ui',
               'lib-mpvplayer', 'lib-decoder-ffmpeg', 'lib-datasource',
               'lib-exoplayer-hls', 'lib-exoplayer-dash', 'lib-exoplayer-rtsp',
               'lib-exoplayer-smoothstreaming', 'lib-session', 'lib-effect',
               'lib-decoder', 'lib-container', 'lib-database')
    tasks = ('assembleRelease', 'testReleaseUnitTest', 'compileReleaseJavaWithJavac',
             'compileLeanbackReleaseJavaWithJavac', 'compileMobileReleaseJavaWithJavac',
             'assembleLeanbackRelease', 'assembleMobileRelease',
             'bundleLibCompileToJarRelease', 'bundleReleaseAar')
    safe.update(':' + module + ':' + task for module in modules for task in tasks)
    out = []
    for index, value in enumerate(command[:64]):
        arg = str(value)
        # Only exact fixed tokens are emitted; absolute paths, URLs, -D values,
        # shell bodies, secrets and even unrecognized switches are redacted.
        if arg in safe:
            out.append(arg)
        elif index == 0 and Path(arg).name in {'java', 'javac', 'python3', 'python',
                                                'cmake', 'ninja', 'llvm-readelf'}:
            out.append('<tool>/' + Path(arg).name)
        else:
            out.append('<redacted>')
    return out


def step_receipt(label, argv, remaining, effective, started, rc, status):
    # Trusted step labels have a fixed internal grammar; reject arbitrary text.
    safe_label = label if re.fullmatch(r'[a-z0-9][a-z0-9-]{0,95}', label) else '<redacted-label>'
    print('NATIVE_STEP_RECEIPT', json.dumps({
        'step': safe_label, 'argv': redacted_step_argv(argv),
        'argc': len(argv), 'omitted': max(0, len(argv) - 64),
        'remaining_s': remaining, 'timeout_s': effective,
        'elapsed_s': round(time.monotonic() - started, 3),
        'exit': rc, 'status': status,
    }, sort_keys=True, separators=(',', ':')), flush=True)


def run_step(label, command, cwd, env, logs, deadline, timeout=900, *, minimum_timeout=0):
    started = time.monotonic()
    remaining = int(deadline - started)
    if remaining <= 0:
        step_receipt(label, command, remaining, 0, started, None, 'NOT_STARTED_DEADLINE')
        raise RuntimeError('native build deadline before ' + label)
    effective = min(timeout, remaining)
    require(type(minimum_timeout) is int and 0 <= minimum_timeout <= timeout,
            'invalid native step minimum timeout')
    if effective < minimum_timeout:
        print('NATIVE_STEP_ADMISSION_REJECTED', label, 'available_s', effective,
              'minimum_s', minimum_timeout, flush=True)
        step_receipt(label, command, remaining, 0, started, None, 'NOT_STARTED_INSUFFICIENT_BUDGET')
        raise RuntimeError('native build deadline before ' + label)
    status = 'EXITED'
    log = logs / (label + '.log')
    print('NATIVE_STEP_BUDGET', label, remaining, effective, flush=True)
    print('NATIVE_STEP_BEGIN', label, flush=True)
    try:
        with log.open('xb') as stream:
            result = subprocess.Popen([str(x) for x in command], cwd=cwd, env=env,
                                      stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                rc = result.wait(timeout=effective)
            except subprocess.TimeoutExpired:
                os.killpg(result.pid, signal.SIGKILL)
                result.wait()
                rc = 124
                status = 'TIMEOUT'
    except OSError:
        step_receipt(label, command, remaining, effective, started, None, 'LAUNCH_FAILED')
        raise
    step_receipt(label, command, remaining, effective, started, rc, status)
    with log.open('rb') as stream:
        stream.seek(max(0, log.stat().st_size - (16000 if rc else 2400)))
        tail = stream.read().decode('utf-8', errors='replace')
    if tail:
        print(tail, flush=True)
    print('NATIVE_STEP_EXIT', label, rc, round(time.monotonic() - started, 1), flush=True)
    # Keep the same-run Gradle offline guard after a genuine Central rate
    # limit; inspect the actual failing log, not unrelated native stdout.
    if (rc or env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1') and log.stat().st_size < 8 * 1024 * 1024 and command[:2] == ['bash', 'gradlew']:
        raw = log.read_text(encoding='utf-8', errors='replace')
        rate = re.search(r"Could not (?:GET|HEAD) 'https://repo\.maven\.apache\.org/maven2/[^'\r\n]+'\. Received status code 429(?: from server: Too Many Requests)?", raw)
        if not rate and env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1':
            rate = re.search(r'Received status code 429\b|HTTP (?:status )?429\b', raw, re.I)
        if rate:
            env['FINGMI_GRADLE_OFFLINE'] = '1'
            print(rate.group(), flush=True)
            print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)
            if env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1':
                print('FULL_RECOVERY_NETWORK_STOP_REMAINING_ONLINE_GATES_NOT_RUN', flush=True)
                raise SystemExit(1)
    require(rc == 0, 'native step failed: ' + label)


def safe(path):
    return (bool(path) and '\\' not in path and
            all(p not in ('', '.', '..', '.git') for p in path.split('/')) and
            not re.search(r'arcdav3a|avs3a', path, re.I) and
            not any(ord(c) < 32 or ord(c) == 127 for c in path))


def git(root, env, *args, timeout=180):
    stage = {'init': 'GIT_INIT', 'remote': 'GIT_REMOTE',
             'fetch': 'GIT_FETCH', 'rev-parse': 'GIT_IDENTITY',
             'ls-tree': 'GIT_TREE', 'checkout': 'GIT_CHECKOUT'}[args[0]]
    try:
        return output(['git', '-c', 'credential.helper=', '-c', 'http.followRedirects=false',
                       '-c', 'core.hooksPath=/dev/null', '-c', 'protocol.file.allow=never',
                       '-c', 'core.autocrlf=false', '-c', 'fetch.recurseSubmodules=false',
                       '-c', 'submodule.recurse=false', '-C', root, *args], root, env, timeout)
    except subprocess.CalledProcessError as exc:
        raise SourceCommandFailure(stage, 'COMMAND_EXIT', exc.returncode) from None
    except subprocess.TimeoutExpired:
        raise SourceCommandFailure(stage, 'TIMEOUT') from None
    except OSError:
        raise SourceCommandFailure(stage, 'LAUNCH_FAILED') from None


def copy_licenses(root, row, dest, label):
    require(row['licenses'], 'source license list absent: ' + label)
    for item in row['licenses']:
        path = item['path']
        require(safe(path), 'unsafe license path')
        source = root / path
        require(source.is_file() and not source.is_symlink() and source.resolve() == source
                and 0 < source.stat().st_size <= 2 * 1024 * 1024,
                'source license absent: ' + label + '/' + path)
        if item.get('blob'):
            require(blob(source.read_bytes()) == item['blob'], 'source license blob drift: ' + label)
        target = dest / label / path
        target.parent.mkdir(parents=True, exist_ok=True)
        require(not target.exists(), 'duplicate source license')
        shutil.copyfile(source, target)
        print('NATIVE_SOURCE_LICENSE', label, path, digest(source), flush=True)


def clone_fixed(row, root, env, notices, label):
    require(re.fullmatch(r'[\w.-]+/[\w.-]+', row['repository']) and
            re.fullmatch(r'[0-9a-f]{40}', row['commit']) and
            re.fullmatch(r'[0-9a-f]{40}', row['tree']), 'invalid fixed Git source')
    root.mkdir(parents=True, exist_ok=True)
    require(not any(root.iterdir()), 'Git source destination not empty')
    git(root, env, 'init', '-q', '--template=')
    git(root, env, 'remote', 'add', 'origin', 'https://github.com/' + row['repository'] + '.git')
    git(root, env, 'fetch', '-q', '--depth=1', '--no-tags', '--no-recurse-submodules',
        'origin', row['commit'], timeout=240)
    require(git(root, env, 'rev-parse', 'FETCH_HEAD') == row['commit'] and
            git(root, env, 'rev-parse', 'FETCH_HEAD^{tree}') == row['tree'],
            'fixed Git source identity drift: ' + label)
    links = {}
    for entry in git(root, env, 'ls-tree', '-r', '-z', 'FETCH_HEAD').split('\0'):
        if not entry:
            continue
        meta, path = entry.split('\t', 1)
        require(safe(path), 'forbidden Git source path: ' + label)
        mode, kind, oid = meta.split()
        if kind == 'commit':
            require(mode == '160000', 'unexpected Git link mode')
            links[path] = oid
    subs = row.get('submodules', [])
    require(links == {s['path']: s['commit'] for s in subs}, 'Git submodule scope drift: ' + label)
    git(root, env, 'checkout', '-q', '--detach', 'FETCH_HEAD')
    require(git(root, env, 'rev-parse', 'HEAD^{tree}') == row['tree'],
            'Git checkout tree drift: ' + label)
    copy_licenses(root, row, notices, label)
    for sub in subs:
        if sub.get('omitted'):
            require(not any((root / sub['path']).iterdir()) if (root / sub['path']).exists() else True,
                    'omitted Git submodule unexpectedly populated')
            print('NATIVE_SOURCE_SUBMODULE_OMITTED', label, sub['path'], flush=True)
            continue
        try:
            clone_fixed(sub, root / sub['path'], env, notices, label + '/' + sub['path'])
        except SourceCommandFailure as exc:
            print('NATIVE_NESTED_SOURCE_COMMAND_FAILURE', label + '/' + sub['path'],
                  exc.detail, flush=True)
            raise
    print('PASS_NATIVE_GIT_SOURCE', label, row['commit'], row['tree'], flush=True)



def fixed_archive_file(root, row):
    path = row['path']
    require(safe(path) and re.fullmatch(r'[0-9a-f]{40}', row['blob']) and
            0 <= row['bytes'] <= 8 * 1024 * 1024, 'invalid embedded source manifest')
    file = root / path
    require(file.is_file() and not file.is_symlink() and file.resolve() == file and
            file.stat().st_size == row['bytes'], 'embedded source missing/size drift: ' + path)
    require(blob(file.read_bytes()) == row['blob'], 'embedded source blob drift: ' + path)


def verify_embedded(root, row, notices):
    for anchor in row.get('anchors', []):
        fixed_archive_file(root, anchor)
    if 'allowed_subproject_dirs' in row:
        subprojects = root / 'subprojects'
        if subprojects.exists():
            require(subprojects.is_dir() and subprojects.resolve() == subprojects,
                    'unexpected Meson subproject root')
            actual = {p.name for p in subprojects.iterdir() if p.is_dir()}
            require(actual <= set(row['allowed_subproject_dirs']),
                    'unexpected materialized Meson subproject: ' + row['name'])
    for sub in row.get('embedded', []):
        path = sub['path']
        require(safe(path) and re.fullmatch(r'[0-9a-f]{40}', sub['commit']) and
                re.fullmatch(r'[0-9a-f]{40}', sub['tree']), 'embedded source identity invalid')
        child = root / path
        require(child.is_dir() and child.resolve() == child, 'embedded source missing: ' + path)
        by_path = {f['path']: f for f in sub['files']}
        require(len(by_path) == len(sub['files']) and set(sub['optional']) <= set(by_path),
                'embedded source manifest duplicates/optional drift')
        if sub['exact_inventory']:
            # The libbluray release already carries its recursive gitlink source.
            # Only three VCS metadata files may be absent from the tarball.
            # No alternate same-version tag, network fallback, or path guessing.
            actual = set()
            for file in child.rglob('*'):
                require(not file.is_symlink(), 'embedded source symlink')
                if file.is_file():
                    actual.add(file.relative_to(child).as_posix())
                else:
                    require(file.is_dir(), 'unexpected embedded source entry')
            require(set(by_path) - set(sub['optional']) <= actual <= set(by_path),
                    'embedded source inventory drift: ' + sub['name'])
        else:
            actual = set(by_path)
        for name in sorted(actual):
            fixed_archive_file(child, by_path[name])
        if sub['name'] == 'libudfread':
            meson = (child / 'meson.build').read_text(encoding='utf-8')
            require("project('libudfread', 'c'," in meson and "version: '1.2.0'" in meson and
                    "subproject_dir: 'contrib'" in (root / 'meson.build').read_text(encoding='utf-8'),
                    'libbluray/libudfread fixed Meson project contract drift')
        copy_licenses(child, sub, notices, row['name'] + '/' + sub['name'])
        print('PASS_NATIVE_EMBEDDED_SOURCE', row['name'], sub['name'], path, sub['commit'],
              sub['tree'], 'checked=' + str(len(actual)),
              'exact_inventory=' + str(sub['exact_inventory']), flush=True)


def preflight_group(names, deps, seed, env, notices, downloads, *, deadline=None):
    # Collect independent source/notice failures for the entire known graph.
    # Each failed dependency remains rejected; later stages require the exact
    # successful subset and do not substitute source or binaries.
    failed = {}
    for name in names:
        try:
            acquire(deps[name], seed / name, env, notices, downloads, deadline=deadline)
        except Exception as exc:
            detail = '-'
            if isinstance(exc, SourceCommandFailure):
                reason = 'SOURCE_TIMEOUT' if exc.reason == 'TIMEOUT' else 'SOURCE_COMMAND_FAILED'
                detail = exc.detail
            elif isinstance(exc, subprocess.CalledProcessError):
                reason = 'SOURCE_COMMAND_FAILED'
                detail = 'stage=SOURCE_OTHER_COMMAND exit=' + str(exc.returncode)
            elif isinstance(exc, subprocess.TimeoutExpired):
                reason = 'SOURCE_TIMEOUT'
                detail = 'stage=SOURCE_OTHER_COMMAND reason=TIMEOUT'
            elif isinstance(exc, RuntimeError):
                message = str(exc)
                if message.startswith(('source license ', 'duplicate source license')):
                    reason = 'LICENSE_EVIDENCE_REJECTED'
                elif message.startswith(('embedded source ', 'libbluray/libudfread', 'unexpected materialized')):
                    reason = 'NESTED_SOURCE_REJECTED'
                else:
                    reason = 'SOURCE_IDENTITY_REJECTED'
                # Only the existing bounded, fixed-manifest validation details.
                if len(message) <= 240 and re.fullmatch(r'[A-Za-z0-9 _./:+-]+', message):
                    detail = message
            else:
                reason = 'SOURCE_IO_OR_FORMAT_FAILED'
            failed[name] = (reason, detail)
            print('NATIVE_PREFLIGHT_DETAIL', name, reason, detail, flush=True)
            print('NATIVE_PREFLIGHT_EXIT', name, reason, 1, flush=True)
        else:
            print('NATIVE_PREFLIGHT_EXIT', name, 'PASS', 0, flush=True)
    print('NATIVE_PREFLIGHT_BATCH', len(names), len(failed),
          ','.join(failed) if failed else 'none', flush=True)
    return failed


def report_preflight_failures(failed, selected):
    # Repeat only redacted structured details at the real rejection boundary,
    # even if the independent FFmpeg lane produced thousands of log lines.
    for name in selected:
        if name in failed:
            reason, detail = failed[name]
            print('NATIVE_PREFLIGHT_TERMINAL_DETAIL', name, reason, detail, flush=True)


def archive_fixed(row, root, env, notices, downloads, *, deadline=None):
    require(row['url'].startswith('https://') and row['hash_algorithm'] in ('sha256', 'sha512')
            and re.fullmatch(r'[0-9a-f]{64}' if row['hash_algorithm'] == 'sha256' else r'[0-9a-f]{128}',
                             row['hash']), 'invalid pinned source archive')
    archive = downloads / (row['name'] + '.tar')
    require(not archive.exists() and not root.exists(), 'archive destination already exists')
    limit = row.get('bytes', 128 * 1024 * 1024)
    if row['name'] == 'libiconv':
        status, redirects = libiconv_transport()['fetch'](row, archive, env, SOURCE_TRANSPORT, deadline)
    else:
        status, redirects = SOURCE_TRANSPORT['download_archive'](row['url'], archive, limit, env)
    print('NATIVE_ARCHIVE_HTTP_RESULT', row['name'], status, redirects, flush=True)
    require(archive.stat().st_size <= limit and
            ('bytes' not in row or archive.stat().st_size == row['bytes']) and
            digest(archive, row['hash_algorithm']) == row['hash'],
            'source archive size/hash drift: ' + row['name'])
    temp = downloads / (row['name'] + '-unpack')
    temp.mkdir()
    with tarfile.open(archive, 'r:*') as package:
        members = package.getmembers()
        names = [m.name.rstrip('/') for m in members]
        require(0 < len(names) <= 100000 and len(names) == len(set(names)) and
                len({n.split('/')[0] for n in names}) == 1 and
                all(safe(n) for n in names) and
                sum(m.size for m in members if m.isfile()) <= 768 * 1024 * 1024,
                'unsafe source archive layout: ' + row['name'])
        require(all(m.isfile() or m.isdir() or m.issym() or m.islnk() for m in members),
                'unexpected source archive entry: ' + row['name'])
        package.extractall(temp, members=members, filter='data')
    top = temp / names[0].split('/')[0]
    require(top.is_dir() and not top.is_symlink(), 'invalid source archive root')
    top.rename(root)
    temp.rmdir()
    copy_licenses(root, row, notices, row['name'])
    verify_embedded(root, row, notices)
    print('PASS_NATIVE_ARCHIVE_SOURCE', row['name'], archive.stat().st_size,
          row['hash_algorithm'], row['hash'], flush=True)
    archive.unlink()


def acquire(row, root, env, notices, downloads, *, deadline=None):
    if row['kind'] == 'git':
        clone_fixed(row, root, env, notices, row['name'])
    elif row['kind'] == 'archive':
        archive_fixed(row, root, env, notices, downloads, deadline=deadline)
    else:
        raise RuntimeError('unknown native input kind')


def read_plan(src):
    raw = (src / 'migration/native-media-dependencies.json').read_bytes()
    require(blob(raw) == DEPENDENCIES_BLOB, 'native dependency manifest drift')
    plan = json.loads(raw)
    p = plan['producer']
    require(plan['schema'] == 1 and p['repository'] == 'FongMi/mpv-android' and
            p['commit'] == '1bf892e3271e73d8649f2d209027f1fb17515d15' and
            p['ffmpeg_source_tree'] == '7ea728c5d575ad2aad9524cb67a5fa025233c5ff' and
            p['recipe_count'] == len(p['recipes']) == 71 and
            len({r['path'] for r in p['recipes']}) == 71 and
            len(plan['dependencies']) == len({d['name'] for d in plan['dependencies']}) == 25 and
            set(d['name'] for d in plan['dependencies']) ==
            (set(plan['ffmpeg_order']) | set(plan['mpv_order'])) - {'ffmpeg', 'shaderc'},
            'native dependency graph identity drift')
    return plan


def recipe_sources(src, plan, prepare, root, work):
    p = plan['producer']
    deadline = time.monotonic() + 360
    for row in p['recipes']:
        path = row['path']
        require(safe(path) and row['mode'] in ('100644', '100755') and
                0 < row['bytes'] <= 100000 and
                re.fullmatch(r'[0-9a-f]{40}', row['blob']) and
                (path == 'LICENSE' or path.startswith(('buildscripts/', 'app/src/main/jni/'))),
                'native recipe source scope')
        data = prepare['fixed_raw'](work, p['repository'], p['commit'],
                                    path, row['bytes'], row['blob'], deadline)
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755 if row['mode'] == '100755' else 0o644)
    overlay = (src / 'migration/ffmpeg-no-av3a.sh').read_bytes()
    require(blob(overlay) == p['overlay_blob'], 'native FFmpeg overlay drift')
    target = root / 'buildscripts/scripts/ffmpeg.sh'
    require(blob(target.read_bytes()) == '90e6de21643a374285a90fdde3a1369b32311451',
            'native FFmpeg recipe base drift')
    target.write_bytes(overlay)
    print('PASS_NATIVE_PRODUCER_RECIPE_SOURCE', p['recipe_count'], p['commit'], flush=True)
    helper = src / 'migration/mpv-load-identity/project.py'
    require(helper.is_file() and not helper.is_symlink() and
            blob(helper.read_bytes()) == '6df733f3cbcd0ec372a3763cd8fbb47eb0faf625',
            'MPV lifecycle projection helper identity drift')
    runpy.run_path(str(helper))['apply'](root, 'producer')
    helper = src / 'migration/mpv-load-owner/project.py'
    require(helper.is_file() and not helper.is_symlink() and
            blob(helper.read_bytes()) == 'e1537447a4de7b9fa6126229d7ad96ed844c4ae7',
            'MPV owner projection helper identity drift')
    runpy.run_path(str(helper))['apply'](root, 'native')


def verify_elf(path, abi, env, readelf, require_unified=False, *, deadline=None):
    require(path.is_file() and 0 < path.stat().st_size <= 128 * 1024 * 1024,
            'native ELF absent/oversized: ' + path.name)
    cls, machine = ('ELF64', 'AArch64') if abi == 'arm64-v8a' else ('ELF32', 'ARM')
    header = output([readelf, '-hW', path], path.parent, env, deadline=deadline)
    require(re.search(r'(?m)^\s*Class:\s+' + cls + r'\s*$', header) and
            re.search(r'(?m)^\s*Machine:\s+' + machine + r'\s*$', header) and
            re.search(r'(?m)^\s*Type:\s+DYN\b', header), 'native ELF ABI mismatch: ' + path.name)
    dynamic = output([readelf, '-dW', path], path.parent, env, deadline=deadline)
    needed = set(re.findall(r'\(NEEDED\).*\[([^\]]+)\]', dynamic))
    require(not needed.intersection(SPLIT) and
            re.search(r'\(SONAME\).*\[' + re.escape(path.name) + r'\]', dynamic) and
            (not require_unified or 'libffmpeg.so' in needed) and
            not any(re.search(r'arcdav3a|avs3a', x, re.I) for x in needed),
            'native ELF unified dependency/SONAME mismatch: ' + path.name)
    segments = [l.split() for l in output([readelf, '-lW', path], path.parent, env, deadline=deadline).splitlines()
                if l.lstrip().startswith('LOAD ')]
    aligned = bool(segments) and all(int(l[-1], 16) >= 16384 and
                                    int(l[1], 16) % 16384 == int(l[2], 16) % 16384 for l in segments)
    print('NATIVE_ELF', abi, path.name, path.stat().st_size, digest(path),
          'ELF_16K=' + str(aligned), 'NEEDED=' + ','.join(sorted(needed)), flush=True)
    require(aligned, 'native ELF project 16 KiB gate: ' + abi + '/' + path.name)
    return needed


def copy_dep(seed, name, dst):
    require(not dst.exists(), 'native dependency target already exists')
    shutil.copytree(seed / name, dst, symlinks=True)


def prepare_abi(seed, root, sdk, ndk, names, env):
    shutil.copytree(seed / 'recipe', root, symlinks=True)
    scripts = root / 'buildscripts'
    (scripts / 'deps').mkdir()
    (scripts / 'sdk').mkdir()
    (scripts / 'sdk/android-ndk-r30').symlink_to(ndk, target_is_directory=True)
    (scripts / 'sdk/android-sdk-linux').symlink_to(sdk, target_is_directory=True)
    for name in names:
        copy_dep(seed / 'deps', name, scripts / 'deps' / name)
    return scripts


def verify_core(scripts, abi, arch, env, readelf):
    prefix = scripts / 'prefix' / arch
    build = scripts / 'deps/ffmpeg' / ('_build_' + arch)
    config = (build / 'config.h').read_text().splitlines()
    components = (build / 'config_components.h').read_text().splitlines()
    require(all('#define CONFIG_' + name + ' 1' in config for name in
                ('MBEDTLS', 'LIBDAV1D', 'LIBXML2', 'LIBARIBCAPTION', 'LIBUAVS3D')) and
            '#define CONFIG_LIBARCDAV3A 0' in config and
            '#define CONFIG_LIBARCDAV3A_DECODER 0' in components and
            all('#define CONFIG_' + name + ' 1' in components
                for name in ('TTML_DEMUXER', 'TTML_DECODER', 'LIBUAVS3D_DECODER')),
            'full FFmpeg native feature/configuration gate: ' + abi)
    require(not any((prefix / 'lib' / name).exists() for name in SPLIT) and
            not re.search(r'arcdav3a|avs3a', (build / 'ffmpeg-shared.libs').read_text(), re.I),
            'forbidden FFmpeg split/AV3A build inputs')
    library = prefix / 'lib/libffmpeg.so'
    verify_elf(library, abi, env, readelf)
    exports = output([readelf, '--dyn-syms', '--wide', library], prefix, env)
    for symbol in ('av_dovi_rpu_parser_alloc', 'av_dovi_rpu_parser_parse',
                   'av_dovi_rpu_parser_flush', 'av_dovi_rpu_parser_free',
                   'avcodec_version', 'avformat_version'):
        require(re.search(r'\b' + symbol + r'@@LIB[A-Z]+_[0-9]+\b', exports),
                'unified FFmpeg versioned API missing: ' + symbol)
    print('PASS_FFMPEG_NO_AV3A_NATIVE_PRODUCER', abi, library.stat().st_size,
          digest(library), digest(build / 'config.h'), digest(build / 'config_components.h'),
          flush=True)
    return prefix


def patches(scripts, env, logs, deadline, arch):
    deps = scripts / 'deps'
    run_step(arch + '-bluray-patch',
             ['bash', scripts / 'include/patch-libbluray.sh', deps / 'libbluray'],
             scripts, env, logs, deadline, 60)
    sequence = [
        ('libdvdread', 'libdvdread-7.0.1-iso9660.patch'),
        *[('libdvdnav', 'libdvdnav-7.0.0-' + x + '.patch') for x in
          ('go-up-hop', 'pgc-cell-duration', 'menu-availability', 'vm-copy-failure',
           'time-search-floor', 'menu-audio-count', 'title-chapter-duration',
           'preserve-stream-callbacks', 'active-logical-stream', 'title-scope',
           'stream-attributes', 'block-replay')],
        ('libass', 'libass-font-size-em.patch')]
    for i, (name, filename) in enumerate(sequence):
        patch = scripts / 'patches' / filename
        # The fixed author's download-deps.sh accepts the exact patch already
        # present only if its reverse dry-run succeeds. Preserve that rule,
        # and the author's precise ordering, without fuzzy patch application.
        cmd = ['patch', '--batch', '--fuzz=0', '-d', deps / name, '-p1', '-i', patch]
        def matches(direction):
            result = subprocess.run([str(x) for x in cmd + [direction, '--dry-run']],
                                    cwd=scripts, env=env, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=60)
            return result.returncode == 0
        if matches('--forward'):
            run_step(arch + '-patch-' + str(i), cmd + ['--forward'],
                     scripts, env, logs, deadline, 60)
            require(matches('--reverse'), 'native patch postcondition failed: ' + filename)
            print('NATIVE_PATCH_APPLIED', arch, filename, flush=True)
        elif matches('--reverse'):
            print('NATIVE_PATCH_ALREADY_APPLIED', arch, filename, flush=True)
        else:
            raise RuntimeError('native exact patch rejected: ' + filename)



# AOSP ndk-r30 release manifest 7ffdb791... (default.xml 4ebd61ba...)
# pins these projects via the ndk-r30 tag. NDK checkbuild.py at c0a0a3e6...
# (blob 2b5a9f34...) installs selected shaderc sources, not their LICENSE
# files, and merges the declared TOOLCHAIN notices into NOTICE.toolchain.
SHADERC_RELEASE = {
    'manifest_repository': 'aosp-mirror-neo/platform_manifest',
    'manifest_commit': '7ffdb791d72810a49e610459736c68a09fc94789',
    'manifest_blob': '4ebd61baab1e3352cd3bbb924ab24357f6d13407',
    'packaging_repository': 'aosp-mirror-neo/platform_ndk',
    'packaging_commit': 'c0a0a3e6712eeb645090766058cda091da0fdf70',
    'packaging_blob': '2b5a9f34fac002991fdad374372af3227f4fba3f',
    'ndk': '30.0.16248370',
    'source_root': 'sources/third_party/shaderc',
    'notice': 'NOTICE.toolchain',
}
# AOSP mirrors are read at exact commits, never at a moving branch/tag.
SHADERC_PROJECTS = {
    'shaderc': '8045a61b8c6b79c9fdaa86f36653a824880bab4d',
    'glslang': '2222fa5818324771ceb99fd8802e54a50a2fb1a4',
    'spirv-tools': '12f5c853ee9e06ba6565006d8d36ee261a140d91',
    'spirv-headers': '907059dfed550925a45217e1ed9a7bc42ff8d770',
}
# Actual installed source locations from LibShaderc.install. Anchor each
# component, including the exact wrapper already pinned by the producer patch.
SHADERC_ANCHORS = (
    ('shaderc', 'Android.mk', '147d95934979125fd53329c6d2a44fdccbfa5152', 2601),
    ('shaderc', 'CHANGES', '0af12576533d0d6b69067e4bbfc998a7a6bde604', 12851),
    ('shaderc', 'libshaderc_util/src/spirv_tools_wrapper.cc', '63bff6ac76e9c4d686016949ed56afc4a46cf1ca', 5779),
    ('glslang', 'Android.mk', '40cddb75848221294d2d7f80d68d80549dc2a390', 6637),
    ('glslang', 'CHANGES.md', '292147c3c9a911d6e937e198cfce7cd407ea8a0a', 3614),
    ('glslang', 'glslang/Public/ShaderLang.h', '78dd323a2e4a79247460ab2ee15875daaa580264', 43649),
    ('spirv-tools', 'Android.mk', '80c61b08010c0c9012429a49a976635d001d5748', 15030),
    ('spirv-tools', 'CHANGES', '56a2d52f880f280ad10343a58a42ea8253c838c8', 73206),
    ('spirv-tools', 'include/spirv-tools/libspirv.h', 'b549efbadad42535c103df2ff1cc0851affecf1a', 41781),
    ('spirv-headers', 'include/spirv/unified1/spirv.h', 'af4f06b7748dd937e079ac849f275db174acfb8f', 132740),
)
# These four full texts are exactly the notices declared by LibShaderc and
# ShaderTools. The SPIRV-Tools repository's own LICENSE is also retained and
# must be wholly contained in the declared shaderc third_party notice.
SHADERC_LICENSES = (
    ('shaderc', 'LICENSE', '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64', 11357),
    ('shaderc', 'third_party/LICENSE.spirv-tools', '12204d241476e9482e4d22619d277b543980e948', 11650),
    ('glslang', 'LICENSE.txt', '054e68a4614e3ee255f13730319b8c7a1fe10182', 54705),
    ('spirv-tools', 'LICENSE', 'd645695673349e3947e8e5ae42332d0ac3164cd7', 11358),
    ('spirv-headers', 'LICENSE', '47974f8ce39c18b2809be2131cdd6f8a699c5a5a', 1309),
)
SHADERC_PREFIX = {
    'shaderc': '',
    'glslang': 'third_party/glslang',
    'spirv-tools': 'third_party/spirv-tools',
    'spirv-headers': 'third_party/spirv-tools/external/spirv-headers',
}


def ndk_evidence_bytes(root, relative, maximum):
    require(safe(relative), 'unsafe NDK evidence path')
    path = root / relative
    require(path.is_file() and not path.is_symlink() and path.resolve() == path
            and 0 < path.stat().st_size <= maximum,
            'NDK shaderc evidence missing/invalid: ' + relative)
    with path.open('rb') as stream:
        data = stream.read(maximum + 1)
    require(0 < len(data) <= maximum, 'NDK shaderc evidence size invalid: ' + relative)
    return data


def ndk_notice_text(data):
    # The fixed AOSP packager uses text-mode UTF-8 input/output. Only
    # universal newline normalization is allowed; no token/keyword matching.
    return data.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')


def verify_ndk_notice(notice, licenses):
    text = ndk_notice_text(notice)
    for key, data in licenses.items():
        body = ndk_notice_text(data)
        require(bool(body) and body in text,
                'NDK shaderc exact license absent from NOTICE.toolchain: ' + key)


def verify_shaderc_licenses(ndk, notices, prepare, downloads, deadline):
    # Exact NDK version is checked by build_producer before this function.
    # Check the actual installed component anchors before using upstream
    # notices. This is a release-source identity cross-check, not a full
    # corresponding-source audit or redistribution authorization.
    shaderc = ndk / SHADERC_RELEASE['source_root']
    require(shaderc.is_dir() and shaderc.resolve() == shaderc,
            'fixed NDK shaderc sources missing')
    notice = ndk_evidence_bytes(ndk, SHADERC_RELEASE['notice'], 16 * 1024 * 1024)
    anchor_rows = []
    for component, path, wanted, size in SHADERC_ANCHORS:
        local = (Path(SHADERC_PREFIX[component]) / path).as_posix()
        data = ndk_evidence_bytes(shaderc, local, size)
        require(len(data) == size and blob(data) == wanted,
                'NDK shaderc release source anchor drift: ' + local)
        sha = hashlib.sha256(data).hexdigest()
        if path == 'libshaderc_util/src/spirv_tools_wrapper.cc':
            require(sha == 'f6478d8d386226589f7bfb68f624681835dd4c1ce33fbce2654bb5c3a2bde5e2',
                    'NDK shaderc producer patch source SHA drift')
        anchor_rows.append({'component': component, 'path': local,
                            'blob': wanted, 'bytes': size, 'sha256': sha})
        print('NDK_SHADERC_SOURCE_ANCHOR', component, local, wanted, sha, flush=True)
    licenses = {}
    license_rows = []
    for component, path, wanted, size in SHADERC_LICENSES:
        repository = 'aosp-mirror-neo/platform_external_shaderc_' + component
        commit = SHADERC_PROJECTS[component]
        key = component + '/' + path
        require(key not in licenses, 'duplicate fixed shaderc license')
        data = prepare['fixed_raw'](downloads, repository, commit, path, size, wanted,
                                    min(deadline, time.monotonic() + 90))
        require(len(data) == size and blob(data) == wanted,
                'NDK shaderc upstream license identity drift: ' + key)
        licenses[key] = data
        license_rows.append({'repository': repository, 'commit': commit, 'path': path,
                             'component': component, 'blob': wanted, 'bytes': size,
                             'sha256': hashlib.sha256(data).hexdigest()})
    require(ndk_notice_text(licenses['spirv-tools/LICENSE']) in
            ndk_notice_text(licenses['shaderc/third_party/LICENSE.spirv-tools']),
            'NDK shaderc SPIRV-Tools license attribution drift')
    declared = {k: v for k, v in licenses.items() if k != 'spirv-tools/LICENSE'}
    # Exercise the same full-text verifier with the upstream packager's
    # sorted, deduplicated notice model and independent omission controls.
    sample = '\n'.join(sorted({ndk_notice_text(v) for v in declared.values()})).encode('utf-8')
    verify_ndk_notice(sample, licenses)
    rejected = 0
    for omitted in ('glslang/LICENSE.txt', 'spirv-headers/LICENSE',
                    'shaderc/third_party/LICENSE.spirv-tools'):
        incomplete = '\n'.join(sorted({ndk_notice_text(v) for k, v in declared.items()
                                        if k != omitted})).encode('utf-8')
        try:
            verify_ndk_notice(incomplete, licenses)
        except RuntimeError:
            rejected += 1
    require(rejected == 3, 'NDK shaderc notice negative control failure')
    print('PASS_NDK_SHADERC_NOTICE_SELFTEST', 4, flush=True)
    # No fallback to a generic Apache string, unrelated component or current
    # upstream license. The actual installed package must contain all texts.
    verify_ndk_notice(notice, licenses)
    dest = notices / 'ndk-shaderc'
    dest.mkdir()
    for row in license_rows:
        key = row['component'] + '/' + row['path']
        data = licenses[key]
        target = dest / key
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(data)
        print('NATIVE_SOURCE_LICENSE', 'ndk-shaderc', key, row['sha256'], flush=True)
    # Retain any additional local notices if present, without allowing them
    # to substitute for the pinned upstream or package notice evidence.
    local_notices = sorted(p for p in shaderc.rglob('*') if p.is_file() and
                           re.match(r'(?i)^(LICENSE|COPYING|NOTICE)(?:[._-].*)?$', p.name))
    require(len(local_notices) <= 128, 'NDK shaderc local notice count limit')
    for path in local_notices:
        rel = path.relative_to(shaderc).as_posix()
        data = ndk_evidence_bytes(shaderc, rel, 2 * 1024 * 1024)
        target = dest / 'installed-local' / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(data)
        print('NATIVE_SOURCE_LICENSE', 'ndk-shaderc', 'installed-local/' + rel,
              hashlib.sha256(data).hexdigest(), flush=True)
    # Preserve the complete component license texts plus identity of the
    # package notice (not the entire unrelated compiler/toolchain notice).
    receipt = {'release': SHADERC_RELEASE, 'projects': SHADERC_PROJECTS,
               'source_anchors': anchor_rows, 'licenses': license_rows,
               'package_notice': {'path': SHADERC_RELEASE['notice'], 'bytes': len(notice),
                                  'sha256': hashlib.sha256(notice).hexdigest(),
                                  'declared_full_texts_matched': len(declared),
                                  'canonical_spirv_tools_text_matched': True},
               'local_notice_count': len(local_notices),
               'distribution_approved': False,
               'scope': 'fixed release anchors and exact package license texts; not full source audit'}
    (dest / 'source-license-evidence.json').write_text(
        json.dumps(receipt, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    print('PASS_NDK_SHADERC_PACKAGE_NOTICE', SHADERC_RELEASE['ndk'], len(notice),
          hashlib.sha256(notice).hexdigest(), 'anchors=' + str(len(anchor_rows)),
          'declared=' + str(len(declared)), 'licenses=' + str(len(licenses)),
          'local=' + str(len(local_notices)), flush=True)


def build_producer(src, work, plan, deadline):
    env = clean_env()
    sdk = Path(os.environ['ANDROID_HOME']).resolve()
    ndk = sdk / 'ndk' / plan['toolchain']['ndk']
    cmake = sdk / 'cmake' / plan['toolchain']['cmake']
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*30\.0\.16248370\s*$',
                      (ndk / 'source.properties').read_text()) and
            re.search(r'(?m)^Pkg\.Revision\s*=\s*3\.31\.5\s*$',
                      (cmake / 'source.properties').read_text()), 'fixed NDK/CMake absent')
    toolbin = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin'
    readelf = toolbin / 'llvm-readelf'
    require(readelf.is_file() and (ndk / 'ndk-build').is_file(), 'fixed native toolchain incomplete')
    logs = work / 'logs'
    notices = work / 'notices'
    seed = work / 'seed'
    for folder in (logs, notices, seed / 'deps', seed / 'recipe', work / 'downloads', work / 'projection'):
        folder.mkdir(parents=True)
    # Both real native producers passed on the preceding run. Reject an
    # unqualified shared runtime before spending another full media build.
    runtime = runpy.run_path(str(src / 'migration/prepare-cxx-runtime.py'))
    runtime['selftest']()
    node_sha = runpy.run_path(str(src / 'migration/build-libraries.py'))['NODE_SHA']
    prepared_runtime = {}
    early_failures = []
    producer = globals()
    for abi, _ in ABIS:
        try:
            prepared_runtime[abi] = runtime['prepare_runtime'](
                ndk, abi, work, notices, env, producer, deadline, src, node_sha[abi])
        except Exception as exc:
            traceback.print_exc()
            reason = ('PUBLIC_DYNAMIC_ABI_MISMATCH' if isinstance(exc, runtime['AbiMismatch'])
                      else 'REFERENCE_OR_LINK_GATE_REJECTED')
            early_failures.append((abi, reason))
    if early_failures:
        for abi, reason in early_failures:
            print('CXX_RUNTIME_TERMINAL_DETAIL', abi, 'EARLY_RELINK', reason, flush=True)
        raise RuntimeError('native C++ runtime early gate rejected; paired AAR prohibited: ' +
                           ','.join(abi for abi, _ in early_failures))
    print('PASS_DUAL_ABI_CXX_RUNTIME_EARLY_LINK_NO_MEDIA_NO_APK', flush=True)
    prepare = runpy.run_path(str(src / 'migration/prepare-ffmpeg-source.py'))
    projected = prepare['materialize'](src, work / 'projection')
    projected.rename(seed / 'deps/ffmpeg')
    copy_licenses(seed / 'deps/ffmpeg', {'licenses': [
        {'path': 'LICENSE.md', 'blob': '0e75dd3030844784ae339fb51300bd1a3b1e6207'},
        {'path': 'COPYING.GPLv3', 'blob': '94a9ed024d3859793618152ea559a168bbcbb5e2'}]}, notices, 'ffmpeg')
    recipe_sources(src, plan, prepare, seed / 'recipe', work / 'downloads')
    copy_licenses(seed / 'recipe', {'licenses': [{'path': 'LICENSE',
                  'blob': '81d2ff31ab3e434d6f67fa5ac1e15e345f175db6'}]}, notices, 'mpv-android')
    copy_licenses(src, {'licenses': [{'path': 'LICENSE.md',
                  'blob': 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'}]}, notices, 'fingmi-mpv-lifecycle')
    meson = work / 'meson'
    acquire(plan['toolchain']['meson'], meson, env, notices, work / 'downloads')
    bin_dir = work / 'bin'
    bin_dir.mkdir()
    wrapper = bin_dir / 'meson'
    wrapper.write_text('#!/bin/sh\nexec python3 "' + str(meson / 'meson.py') + '" "$@"\n')
    wrapper.chmod(0o755)
    env['PATH'] = str(bin_dir) + os.pathsep + str(cmake / 'bin') + os.pathsep + env['PATH']
    require(output(['meson', '--version'], work, env) == '1.12.1', 'fixed Meson version drift')
    packages = {'make': 'make', 'ninja': 'ninja-build', 'pkg-config': 'pkg-config', 'patch': 'patch',
                'autoconf': 'autoconf', 'automake': 'automake', 'libtoolize': 'libtool',
                'gperf': 'gperf', 'nasm': 'nasm'}
    missing = sorted({pkg for tool, pkg in packages.items() if not shutil.which(tool, path=env['PATH'])})
    if missing:
        print('NATIVE_RUNNER_MISSING_BUILD_TOOLS', ','.join(missing), flush=True)
        run_step('runner-build-tools-update', ['sudo', 'apt-get', 'update'], work, env, logs, deadline, 180)
        run_step('runner-build-tools-install', ['sudo', 'apt-get', 'install', '-y', '--no-install-recommends', *missing],
                 work, env, logs, deadline, 180)
    for tool in packages:
        require(shutil.which(tool, path=env['PATH']), 'required native build tool missing: ' + tool)
    for tool in ('meson', 'cmake', 'ninja', 'make', 'pkg-config'):
        print('NATIVE_BUILD_TOOL', tool, output([tool, '--version'], work, env).splitlines()[0], flush=True)
    verify_shaderc_licenses(ndk, notices, prepare, work / 'downloads', deadline)
    deps = {d['name']: d for d in plan['dependencies']}
    core = plan['ffmpeg_order'][:-1]
    # Inspect all known independent sources before spending time on builds.
    # Keep the already-proven FFmpeg lane independent of a rejected MPV source.
    ordered = [*core, *(n for n in plan['mpv_order'] if n != 'shaderc')]
    require(len(ordered) == len(set(ordered)) == 25, 'native preflight scope drift')
    failed = preflight_group(ordered, deps, seed / 'deps', env, notices, work / 'downloads', deadline=deadline)
    core_failures = sorted(set(core).intersection(failed))
    if core_failures:
        report_preflight_failures(failed, core_failures)
    require(not core_failures, 'FFmpeg source preflight rejected')
    # Preserve independent dual-ABI full FFmpeg results before the larger MPV graph.
    states = {}
    for abi, arch in ABIS:
        scripts = prepare_abi(seed, work / arch, sdk, ndk, [*core, 'ffmpeg'], env)
        run_step(arch + '-ffmpeg', ['bash', scripts / 'buildall.sh', '--arch', arch, 'ffmpeg'],
                 scripts, env, logs, deadline, 1100)
        prefix = verify_core(scripts, abi, arch, env, readelf)
        states[abi] = (scripts, arch, prefix)
    print('PASS_DUAL_ABI_UNIFIED_FFMPEG_PRODUCER', flush=True)
    # The old Media3 FFmpeg JNI requires only the unified core and real
    # libplacebo/shaderc, not the disc/player graph or the motion archive.
    # Build the actual shared renderer inputs early; never describe this
    # subset as the complete MPV renderer export.
    renderer_names = ('shaderc', 'libplacebo')
    if 'libplacebo' in failed:
        report_preflight_failures(failed, ('libplacebo',))
    require('libplacebo' not in failed, 'renderer source preflight rejected')
    (seed / 'deps/shaderc').mkdir()
    renderer_failed = []
    for abi, (scripts, arch, prefix) in states.items():
        try:
            for name in renderer_names:
                copy_dep(seed / 'deps', name, scripts / 'deps' / name)
                run_step(arch + '-' + name, ['bash', scripts / 'buildall.sh', '--arch', arch, '-n', name],
                         scripts, env, logs, deadline, 800)
        except Exception:
            renderer_failed.append(abi)
            traceback.print_exc()
            print('NATIVE_RENDERER_INPUT_EXIT', abi, 1, flush=True)
        else:
            print('NATIVE_RENDERER_INPUT_EXIT', abi, 0, flush=True)
    require(not renderer_failed, 'renderer input compilation failed: ' + ','.join(renderer_failed))
    consumer = runpy.run_path(str(src / 'migration/build-native-consumers.py'))
    if failed:
        # Preserve the existing independent ordinary JNI evidence on a blocked
        # MPV input; it can never become the final paired AAR consumer.
        consumer['build_early_ffmpeg_jni'](src, work, states, notices, readelf, env, deadline)
        report_preflight_failures(failed, failed)
        print('MPV_SOURCE_PREFLIGHT_REJECTED', ','.join(failed), flush=True)
        raise RuntimeError('MPV dependency preflight rejected: ' + ','.join(failed))
    native_out = work / 'native'
    native_out.mkdir()
    runtime_failures = []
    runtime_inputs = {}
    gpu_project = src / 'migration/mpv-gpu-output/project.py'
    require(gpu_project.is_file() and gpu_project.resolve() == gpu_project
            and blob(gpu_project.read_bytes()) == '60a9a7ef894c2f65dd86eadf8255d18a1fe9fbca',
            'fixed MPV GPU output projection helper drift')
    gpu = runpy.run_path(str(gpu_project))
    gpu['preflight']()
    for abi, (scripts, arch, prefix) in states.items():
        remaining_names = [n for n in plan['mpv_order'] if n not in renderer_names]
        for name in remaining_names:
            copy_dep(seed / 'deps', name, scripts / 'deps' / name)
        patches(scripts, env, logs, deadline, arch)
        gpu_command = gpu['project_native'](scripts / 'deps/mpv')
        run_step(arch + '-mpv-gpu-output-source-contract',
                 [sys.executable, src / 'migration/mpv-gpu-output/native-contract.py', gpu_command],
                 scripts, env, logs, deadline, 180)
        gpu_log = (logs / (arch + '-mpv-gpu-output-source-contract.log')).read_text(encoding='utf-8')
        require(gpu_log.splitlines().count('PASS_GPU_NATIVE_SOURCE_CONTRACT checks=26') == 1
                and sum(line.startswith('PASS_GPU_NATIVE_NEGATIVE ') for line in gpu_log.splitlines()) == 2,
                'MPV GPU output source contract markers')
        require(blob(gpu_command.read_bytes()) == '7574bb1d3ab846940caee80f768d47027299ca84',
                'MPV entry-bound GPU command input drift before owned frame adoption')
        frame_helper = src / 'migration/adopt-mpv-owned-frame.py'
        require(frame_helper.is_file() and frame_helper.resolve() == frame_helper
                and blob(frame_helper.read_bytes()) == '359797ad39f423d6d2cc2869a87aaa9c849c6c4c',
                'fixed MPV owned frame projection helper drift')
        owned_frame = runpy.run_path(str(frame_helper))
        frame_core_root = scripts / 'deps/mpv'
        frame_core_sources = owned_frame['apply'](src, frame_core_root, 'core')
        if abi == 'arm64-v8a':
            run_step('mpv-owned-frame-core-contract',
                     [sys.executable, src / 'migration/mpv-owned-frame/local-contract.py', 'core', frame_core_root],
                     scripts, env, logs, deadline, 180)
            owned_frame['verify_markers']((logs / 'mpv-owned-frame-core-contract.log').read_text(encoding='utf-8'), 'core')
        require(all(p.read_bytes() == data for p, data in frame_core_sources.items()),
                'MPV owned frame core drift before geometry adoption')
        geometry_helper = src / 'migration/adopt-mpv-owned-geometry.py'
        require(geometry_helper.is_file() and geometry_helper.resolve() == geometry_helper
                and blob(geometry_helper.read_bytes()) == 'da8795e518c9c36dbbc9bc7670d67518f984926e',
                'fixed MPV owned geometry projection helper drift')
        geometry = runpy.run_path(str(geometry_helper))
        geometry_core_sources = geometry['apply'](src, frame_core_root, 'core')
        if abi == 'arm64-v8a':
            run_step('mpv-owned-geometry-core-contract',
                     [sys.executable, src / 'migration/mpv-owned-geometry/local-contract.py', 'core', frame_core_root],
                     scripts, env, logs, deadline, 180)
            geometry['verify_markers']((logs / 'mpv-owned-geometry-core-contract.log').read_text(encoding='utf-8'), 'core')
        require(all(p.read_bytes() == data for p, data in geometry_core_sources.items()),
                'MPV owned geometry input drift before menu state')
        menu_helper = src / 'migration/adopt-mpv-disc-menu-state.py'
        require(menu_helper.is_file() and menu_helper.resolve() == menu_helper
                and blob(menu_helper.read_bytes()) == '11e8bd91f00aa7fa5a4cc614c0ec3dc752c64584',
                'fixed MPV menu state projection helper drift')
        menu_sources = runpy.run_path(str(menu_helper))['apply_native'](src, frame_core_root)
        expected_core_sources = dict(geometry_core_sources)
        expected_core_sources.update(menu_sources)
        for name in remaining_names:
            run_step(arch + '-' + name, ['bash', scripts / 'buildall.sh', '--arch', arch, '-n', name],
                     scripts, env, logs, deadline, 800)
        library = prefix / 'lib/libmpv.so'
        verify_elf(library, abi, env, readelf, True)
        require(all(p.read_bytes() == data for p, data in expected_core_sources.items()),
                'MPV owned geometry and menu state core input drift')
        core_binary = library.read_bytes()
        require(all(name + b'\0' in core_binary for name in (
            b'android-startup-scripts', b'android-startup-scripts-json', b'startup_receipt')),
                'MPV actual startup ownership protocol absent: ' + abi)
        print('PASS_MPV_STARTUP_NATIVE_BUILT_CORE', abi, digest(library),
              'NOT_DEVICE_EXECUTION', flush=True)
        require(b'android-set-dovi-output-for-entry\0' in core_binary and
                b'dovi_update_receipt\0' in core_binary,
                'MPV owned Dolby Vision command/receipt absent from actual built core')
        print('PASS_MPV_DOVI_NATIVE_BUILT', abi, digest(library),
              'NOT_DEVICE_OUTPUT_EXECUTION', flush=True)
        require(b'disc-menu-owner-state\0' in core_binary,
                'MPV owned menu property absent from actual built core')
        require(b'discnav-for-entry\0' in core_binary,
                'MPV owned menu command absent from actual built core')
        require(all(name + b'\0' in core_binary for name in
                    (b'android-motion-owner-state', b'android-set-motion-for-entry')),
                'MPV owner-bound Motion command/property missing from actual built core')
        print('PASS_MOTION_NATIVE_BUILT', abi, digest(library),
              'NOT_DEVICE_RENDERER_EXECUTION', flush=True)
        print('PASS_DISC_MENU_COMMAND_NATIVE_BUILT', abi, digest(library),
              'NOT_DEVICE_COMMAND_EXECUTION', flush=True)
        print('PASS_DISC_MENU_OWNER_NATIVE_BUILT_PROPERTY', abi, digest(library),
              'NOT_DEVICE_NAVIGATION', flush=True)
        require(b'android-set-gpu-output-for-entry\0' in core_binary,
                'MPV entry-bound GPU command missing from actual built core')
        require(all(name + b'\0' in core_binary for name in
                    (b'android-surface-frame-for-owner', b'android-surface-frame-cancel-owned',
                     b'android-video-surface-frame-owned')),
                'MPV owned frame registrations missing from actual built core')
        print('PASS_MPV_OWNED_FRAME_NATIVE_BUILT_CORE', abi, digest(library),
              'NOT_DEVICE_SUBMISSION', flush=True)
        print('PASS_MPV_GPU_OUTPUT_NATIVE_BUILT_COMMAND', abi, digest(library),
              'NOT_DEVICE_COMMAND_EXECUTION', flush=True)
        require(b'android-surface-frame-for-geometry\0' in core_binary,
                'MPV owned geometry command absent from actual built core')
        print('PASS_MPV_OWNED_GEOMETRY_NATIVE_BUILT_CORE', abi, digest(library),
              'NOT_DEVICE_RENDERING', flush=True)
        # Actual author JNI sources, no mpv-android Gradle/signing branch.
        root = scripts.parent
        attachment_helper = src / 'migration/adopt-mpv-surface-attachment.py'
        require(attachment_helper.is_file() and attachment_helper.resolve() == attachment_helper
                and blob(attachment_helper.read_bytes()) == '25d475c92a41e4c71dbc5a3e51a2e990a65363fa',
                'fixed MPV Surface attachment projection helper drift')
        attachment = runpy.run_path(str(attachment_helper))
        attachment_sources = attachment['apply_native'](src, root)
        # The local C++ fixture is host-only and identical for both ABIs.
        if abi == 'arm64-v8a':
            clean = dict(env, LC_ALL='C.UTF-8')
            for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
                clean.pop(key, None)
            clean['PATH'] = str(Path(env['JAVA_HOME']) / 'bin') + os.pathsep + clean['PATH']
            run_step('mpv-surface-attachment-native-contract',
                     [sys.executable, src / 'migration/mpv-surface-attachment/local-contract.py', 'native', root],
                     root, clean, logs, deadline, 180)
            attachment['verify_markers']((logs / 'mpv-surface-attachment-native-contract.log').read_text(encoding='utf-8'), 'native')
        require(all(p.read_bytes() == data for p, data in attachment_sources.items()),
                'MPV Surface attachment native input drift before owned frame adoption')
        frame_native_sources = owned_frame['apply'](src, root, 'native')
        if abi == 'arm64-v8a':
            run_step('mpv-owned-frame-native-contract',
                     [sys.executable, src / 'migration/mpv-owned-frame/local-contract.py', 'native', root],
                     root, clean, logs, deadline, 180)
            owned_frame['verify_markers']((logs / 'mpv-owned-frame-native-contract.log').read_text(encoding='utf-8'), 'native')
        require(all(p.read_bytes() == data for p, data in frame_native_sources.items()),
                'MPV owned frame native drift before geometry adoption')
        geometry_native_sources = geometry['apply'](src, root, 'native')
        if abi == 'arm64-v8a':
            run_step('mpv-owned-geometry-native-contract',
                     [sys.executable, src / 'migration/mpv-owned-geometry/local-contract.py', 'native', root],
                     root, clean, logs, deadline, 180)
            geometry['verify_markers']((logs / 'mpv-owned-geometry-native-contract.log').read_text(encoding='utf-8'), 'native')
        geometry_native_sources.update(
            runpy.run_path(str(menu_helper))['startup_io_project'](src)['project_native'](src, root, 'jni'))
        native_env = dict(env, ANDROID_NDK_ROOT=str(ndk),
                          PREFIX32=str(prefix) if arch == 'armv7l' else '',
                          PREFIX64=str(prefix) if arch == 'arm64' else '', PREFIX_X86='', PREFIX_X64='')
        out = root / 'native-out'
        run_step(arch + '-player-jni',
                 [ndk / 'ndk-build', '-C', root / 'app/src/main', '-j' + env['cores'],
                  'APP_PLATFORM=android-24', 'APP_LDFLAGS=-Wl,-z,max-page-size=16384',
                  'NDK_LIBS_OUT=' + str(out), 'NDK_OUT=' + str(root / 'native-obj')],
                 root, native_env, logs, deadline, 300)
        require({p.name for p in (out / abi).glob('*.so')} ==
                {'libffmpeg.so', 'libmpv.so', 'libplayer.so', 'libc++_shared.so'},
                'author native player package shape drift')
        require(all(p.read_bytes() == data for p, data in geometry_native_sources.items()),
                'MPV owned geometry native input drift')
        require(b'media3http\0' in (out / abi / 'libplayer.so').read_bytes(),
                'MPV actual ordinary stream registration absent: ' + abi)
        print('PASS_MPV_ORDINARY_STREAM_NATIVE_BUILT', abi, digest(out / abi / 'libplayer.so'),
              'NOT_DEVICE_EXECUTION', flush=True)
        attachment_symbols = output([readelf, '--dyn-syms', '--wide', out / abi / 'libplayer.so'], root, env)
        require(re.search(r'\bJava_is_xyz_mpv_MPVLib_enqueueVideoSurface\b', attachment_symbols),
                'actual MPV attachment JNI symbol absent: ' + abi)
        require(re.search(r'\bJava_is_xyz_mpv_MPVLib_enqueueVideoFrame\b', attachment_symbols),
                'actual MPV owned frame JNI symbol absent: ' + abi)
        require(re.search(r'\bJava_is_xyz_mpv_MPVLib_enqueueVideoGeometryFrame\b', attachment_symbols),
                'actual MPV owned geometry JNI symbol absent: ' + abi)
        print('PASS_MPV_OWNED_GEOMETRY_NATIVE_BUILT_SYMBOL', abi,
              digest(out / abi / 'libplayer.so'), 'NOT_DEVICE_EXECUTION', flush=True)
        print('PASS_MPV_OWNED_FRAME_NATIVE_BUILT_SYMBOL', abi,
              digest(out / abi / 'libplayer.so'), 'NOT_DEVICE_EXECUTION', flush=True)
        print('PASS_MPV_SURFACE_ATTACHMENT_NATIVE_BUILT_SYMBOL', abi,
              digest(out / abi / 'libplayer.so'), 'NOT_DEVICE_EXECUTION', flush=True)
        actual = output([sys.executable, scripts / 'include/ffmpeg-shared.py', 'verify-package',
                         out / abi, '--readelf', readelf], root, env)
        print(actual, flush=True)
        dest = native_out / abi
        dest.mkdir()
        # Keep the one unified FFmpeg core and MPV bytes from this prefix.
        for name in ('libffmpeg.so', 'libmpv.so'):
            shutil.copyfile(prefix / 'lib' / name, dest / name)
        shutil.copyfile(out / abi / 'libplayer.so', dest / 'libplayer.so')
        for path in sorted(dest.glob('*.so')):
            needed = verify_elf(path, abi, env, readelf, path.name in ('libmpv.so', 'libplayer.so'))
            if path.name == 'libplayer.so':
                require('libmpv.so' in needed, 'libplayer does not depend on actual libmpv')
        print('PASS_MPV_NATIVE_PLAYER_WITHOUT_RUNTIME', abi, flush=True)
        runtime_inputs[abi] = out / abi / 'libc++_shared.so'
    # Use the actual upstream renderer export and its motion provenance checks.
    export_root = work / 'export'
    shutil.copytree(seed / 'recipe', export_root, symlinks=True)
    scripts = export_root / 'buildscripts'
    (scripts / 'sdk').mkdir()
    (scripts / 'sdk/android-ndk-r30').symlink_to(ndk, target_is_directory=True)
    (scripts / 'prefix').mkdir()
    (scripts / 'deps').mkdir()
    (scripts / 'deps/mpv').symlink_to(seed / 'deps/mpv', target_is_directory=True)
    for _, arch, prefix in states.values():
        (scripts / 'prefix' / arch).symlink_to(prefix, target_is_directory=True)
    run_step('renderer-export', ['bash', scripts / 'export-renderer-sdk.sh'],
             export_root, dict(env, LIBPLACEBO_GIT_COMMIT='dc98e2fceb82233b3bb75e9c6249e581c57f3f2d'),
             logs, deadline, 120)
    renderer = export_root / 'build/renderer-sdk'
    require((renderer / 'provenance.properties').is_file() and (renderer / 'files.sha256').is_file(),
            'renderer SDK export absent')
    print('PASS_DUAL_ABI_NATIVE_MPV_RENDERER_PRODUCER', digest(renderer / 'files.sha256'), flush=True)
    # Mandatory same-run SDK provenance and actual consumer, before binding
    # the single shared C++ runtime. A historical or independent probe is not
    # a final Motion JNI.
    helper = src / 'migration/motion-sdk/motion-sdk-contract.py'
    require(helper.is_file() and not helper.is_symlink() and
            blob(helper.read_bytes()) == '1340e10ab1c29c4e903e4eec3bdda54c861f477b',
            'motion SDK helper identity drift')
    motion_sdk = runpy.run_path(str(helper))
    motion_sdk['verify_export'](seed / 'deps/mpv', renderer, states)
    copy_licenses(seed / 'deps/mpv', {'licenses': [{'path': 'LICENSE.LGPL',
                  'blob': 'd35234e4098a1401c1b730aeede8d091d458815e'}]}, notices, 'exo-mpv-motion')
    for abi in states:
        motion_sdk['verify_archive'](renderer / abi / 'lib/libmpv-motion.a', abi, readelf, env=env)
    early_jni = consumer['build_early_ffmpeg_jni'](
        src, work, states, notices, readelf, env, deadline, renderer=renderer)
    require(early_jni is not None, 'final Motion FFmpeg JNI failed; no paired AAR allowed')
    for abi in states:
        dest = native_out / abi
        try:
            require(early_jni is not None, 'final Motion FFmpeg JNI missing for C++ ABI check')
            jni = early_jni / 'libraries/decoder_ffmpeg/src/main/jniLibs' / abi / 'libffmpegJNI.so'
            chosen = runtime['bind_runtime'](ndk, abi, runtime_inputs[abi],
                                             prepared_runtime[abi], work,
                                             [*sorted(dest.glob('*.so')), jni],
                                             env, producer, deadline)
            shutil.copyfile(chosen, dest / 'libc++_shared.so')
            require(digest(chosen) == digest(dest / 'libc++_shared.so'), 'runtime copy drift')
            verify_elf(dest / 'libc++_shared.so', abi, env, readelf)
        except Exception:
            (dest / 'libc++_shared.so').unlink(missing_ok=True)
            runtime_failures.append(abi)
            traceback.print_exc()
            print('CXX_RUNTIME_REJECTED', abi, 'ACTUAL_CONSUMER_OR_IDENTITY_GATE', flush=True)
        else:
            print('PASS_MPV_NATIVE_PLAYER_PAIR', abi, flush=True)
    for abi in runtime_failures:
        print('CXX_RUNTIME_TERMINAL_DETAIL', abi, 'ACTUAL_CONSUMER_OR_IDENTITY_GATE',
              'REJECTED', flush=True)
    require(not runtime_failures, 'native C++ runtime gate rejected; paired AAR prohibited: ' + ','.join(runtime_failures))
    require(early_jni is not None, 'final Motion FFmpeg JNI failed; no paired AAR allowed')
    return states, native_out, renderer, notices, readelf, env, early_jni


def manifest_identity_contract(src, font, plan):
    # Both real consumers read the same staged manifest. Negative cases use
    # owned temporary copies, never modify the candidate or loosen either pin.
    relative = Path('migration/native-media-dependencies.json')
    raw = (src / relative).read_bytes()
    require(font['native_lock'](src) == read_plan(src) == plan,
            'candidate manifest consumer disagreement')
    old = raw
    for field in (b'fallback_url', b'bytes', b'sha256', b'sha256_proof'):
        rows = json.loads(raw)['dependencies']
        iconv = next(row for row in rows if row['name'] == 'libiconv')
        line = ('      ' + json.dumps(field.decode()) + ': ' +
                json.dumps(iconv[field.decode()]) + ',\n').encode()
        require(old.count(line) == 1, 'libiconv prior manifest reconstruction')
        old = old.replace(line, b'', 1)
    require(blob(old) == '785f1fd46ac29203dba8fea21c98cfa45d2ccc9d',
            'manifest approved delta drift')
    # The byte-exact predecessor proves only the four approved additions.
    # Other valid JSON with identical dependency counts must still be rejected.
    bad_hash = json.loads(raw)
    next(row for row in bad_hash['dependencies'] if row['name'] == 'libiconv')['hash'] = '0' * 128
    bad_recipe = json.loads(raw)
    bad_recipe['producer']['recipes'][0]['blob'] = '0' * 40
    bad_mirror = json.loads(raw)
    next(row for row in bad_mirror['dependencies'] if row['name'] == 'libiconv')['fallback_url'] += '.other'
    mutations = [('prior', old), *[(label, (json.dumps(value, indent=2) + '\n').encode())
                 for label, value in (('hash', bad_hash), ('recipe', bad_recipe), ('mirror', bad_mirror))]]
    with tempfile.TemporaryDirectory(prefix='native-manifest-identity-') as tmp:
        root = Path(tmp).resolve()
        target = root / relative
        target.parent.mkdir()
        for label, value in mutations:
            require(value != raw and blob(value) != DEPENDENCIES_BLOB, 'empty manifest mutation')
            target.write_bytes(value)
            for check, expected in ((read_plan, 'native dependency manifest drift'),
                                    (font['native_lock'], 'MPV font and script data: identity ' + str(target))):
                try:
                    check(root)
                except RuntimeError as exc:
                    require(str(exc) == expected, 'wrong manifest rejection ' + label)
                else:
                    raise RuntimeError('manifest identity accepted unauthorized ' + label)
            print('PASS_NATIVE_MANIFEST_REJECTED', label, 'BOTH_CONSUMERS', flush=True)
    print('PASS_NATIVE_MANIFEST_IDENTITY_CONTRACT 1 positive 4 negative BOTH_CONSUMERS',
          DEPENDENCIES_BLOB, flush=True)


def main():
    require(len(sys.argv) in (3, 5) and
            (len(sys.argv) == 3 or sys.argv[3] in ('--full-candidate', '--host-javac')),
            'usage: build-native-producer.py <candidate> <scratch-parent> [--full-candidate|--host-javac <retained-aar|none>]')
    src, scratch = (Path(p).resolve() for p in sys.argv[1:3])
    full = len(sys.argv) == 5
    host_javac = full and sys.argv[3] == '--host-javac'
    retained = None if not full or sys.argv[4] == 'none' else Path(sys.argv[4]).resolve()
    if retained is not None:
        require(retained.is_file() and retained.is_relative_to(scratch) and
                retained.name == 'libXray.aar', 'full candidate retained AAR path drift')
    require(not host_javac or retained is not None, 'scoped host compile requires retained Xray input')
    plan = read_plan(src)
    if full:
        full_script = src / 'migration/build-full-candidate.py'
        require(blob(full_script.read_bytes()) == 'ba8906282b7c0fb1250094d0986b9c6449373952',
                'full candidate script identity drift')
        full_entry = runpy.run_path(str(full_script))
        font = full_entry['mpv_disc_menu_state'](src)['font_script_data_project'](src)
        manifest_identity_contract(src, font, plan)
        full_entry['preflight'](src)
        if not host_javac and os.environ.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1':
            origins = runpy.run_path(str(full_entry['fixed'](
                src, 'migration/host-native-inputs.py', full_entry['HOST_NATIVE_INPUTS'])))
            origins['prepared_origins'](clean_env())
            print('PASS_HOST_AVIF_ORIGIN_RECEIPT_RECHECK_BEFORE_NATIVE', flush=True)
    SOURCE_TRANSPORT['selftest']()
    libiconv_transport()['selftest'](SOURCE_TRANSPORT)
    deadline = time.monotonic() + 2820
    host_deadline = None
    cap = os.environ.get('FINGMI_FULL_NATIVE_DEADLINE')
    if cap is not None:
        require(full and not host_javac and os.environ.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1',
                'full native admission context drift')
        limit = float(cap)
        require(math.isfinite(limit) and limit > time.monotonic(), 'full native admission deadline expired')
        budget = runpy.run_path(str(full_entry['fixed'](
            src, 'migration/host-javac-scope.py', full_entry['HOST_JAVAC_POLICY'])))
        deadline = min(time.monotonic() + budget['NATIVE_LIMIT_SECONDS'], limit)
        budget['require_phase_window']('full-native-admission', deadline, time.monotonic(),
                                       budget['FULL_RESERVE_SECONDS'] + 1)
        print('FULL_NATIVE_EFFECTIVE_SECONDS', round(deadline - time.monotonic(), 1), flush=True)
        # Keep the exact same absolute host deadline from native admission
        # through every earlier producer/consumer operation. The continuation
        # also uses this cutoff; it must not subtract the reserve twice.
        host_deadline = deadline
        deadline = host_deadline - budget['FULL_RESERVE_SECONDS']
        print('FULL_NATIVE_PREHOST_BUDGET_SECONDS', max(0, int(deadline - time.monotonic())),
              'HOST_RESERVE', budget['FULL_RESERVE_SECONDS'], flush=True)
    with tempfile.TemporaryDirectory(prefix='fingmi-native-media-', dir=scratch) as tmp:
        work = Path(tmp)
        consumer = runpy.run_path(str(src / 'migration/build-native-consumers.py'))
        # Check real staged host identity and compile fixed build logic before
        # repeating the costly media graph. Actual pair/payload checks later
        # still consume only this scratch lifetime's newly built AARs.
        print('NATIVE_PHASE_BUDGET', 'host-contract', max(0, int(deadline-time.monotonic())), flush=True)
        consumer['prepare_host_contract'](src, work, clean_env(), deadline, globals())
        print('NATIVE_PHASE_BUDGET', 'producer', max(0, int(deadline-time.monotonic())), flush=True)
        states, native, renderer, notices, readelf, env, early_jni = build_producer(src, work, plan, deadline)
        # Same scratch lifetime and exact producer outputs: no artifact transport,
        # pre-existing AAR or unrelated old renderer binaries.
        print('NATIVE_PHASE_BUDGET', 'consumers', max(0, int(deadline-time.monotonic())), flush=True)
        consumer['build_consumers'](src, work, states, native, renderer, notices, readelf, env,
                                    deadline, early_jni, full=full, retained=retained,
                                    host_javac=host_javac, host_deadline=host_deadline)
    print('PASS_HOST_JAVAC_SCOPE_NO_APK_FULL_VALIDATION_REQUIRED' if host_javac else
          'PASS_FULL_CANDIDATE_UNSIGNED_VALIDATION' if full else
          'PASS_NATIVE_MEDIA_PRODUCER_CONSUMER_NO_APK_NO_UPLOAD', flush=True)


if __name__ == '__main__':
    main()
