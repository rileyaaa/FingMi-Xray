#!/usr/bin/env python3
"""Reconstruct a verified source projection without fetching the AV3A vendor tree.

This is a source/consumer replay and cross-configure gate, NOT the full producer,
JNI/AAR, APK, or license/distribution acceptance. All working files are temporary.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = '46d42ccb2c965b1be48f92eba5d24f2de61be52e'
BASE_TREE = '7de91cb85c35c78b40c9b5a4bcc7f21591844072'
TARGET = '963c8cbbebb0250f747f0019516bda55bc638da9'
TARGET_TREE = '42fda061a52b982df563d00ce72e1489597f4adf'
PROJECTED = '7ea728c5d575ad2aad9524cb67a5fa025233c5ff'
NDK = '30.0.16248370'
PROJECTION_BLOB = 'eae5db4cde416a6ce64abf9151cb7ec69ec608ca'
PRODUCER_PLAN_BLOB = '0e213a0752d417accc8ba8b5fa4feaf4243ef72e'
CONSUMER_PLAN_BLOB = 'f49f6e2a091ff571380ef09ff2e21212a82b7e4b'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def safe_path(path):
    return (bool(path) and '\\' not in path
            and all(p not in ('', '.', '..', '.git') for p in path.split('/'))
            and not re.search(r'avs3a|arcdav3a', path, re.I)
            and not any(ord(c) < 32 or ord(c) == 127 for c in path))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, 'Unexpected source redirect', headers, fp)


def fetch(url, target, maximum, deadline):
    require(time.monotonic() < deadline, 'FFmpeg source acquisition deadline')
    request = urllib.request.Request(url, headers={'User-Agent': 'FingMi-fixed-source-projection'})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
        require(response.geturl() == url, 'FFmpeg source endpoint drift')
        length = response.headers.get('Content-Length')
        require(length is None or (length.isdecimal() and int(length) <= maximum),
                'FFmpeg source download size limit')
        total = 0
        with target.open('xb') as out:
            while True:
                require(time.monotonic() < deadline, 'FFmpeg source acquisition deadline')
                chunk = response.read(min(1024 * 1024, maximum + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                require(total <= maximum, 'FFmpeg source download size limit')
                out.write(chunk)
    require(total > 0, 'FFmpeg empty source download')


def fixed_raw(work, repo, ref, path, size, wanted, deadline):
    require(safe_path(path), 'FFmpeg forbidden source path')
    out = work / ('raw-' + wanted)
    url = 'https://raw.githubusercontent.com/' + repo + '/' + ref + '/' + urllib.parse.quote(path, safe='/')
    fetch(url, out, size, deadline)
    data = out.read_bytes()
    require(len(data) == size and blob(data) == wanted, 'FFmpeg selected source blob drift: ' + path)
    out.unlink()
    return data


def archive_entries(archive, prefix, count, size):
    files = {}
    dirs = set()
    total = 0
    for member in archive:
        name = member.name.rstrip('/')
        if name == prefix:
            require(member.isdir() and name not in dirs, 'FFmpeg source archive root invalid')
            dirs.add(name)
            continue
        require(name.startswith(prefix + '/'), 'FFmpeg source archive root mismatch')
        relative = name[len(prefix) + 1:]
        require(safe_path(relative) and (member.isdir() or member.isfile())
                and name not in dirs and relative not in files, 'FFmpeg source archive entry rejected')
        if member.isdir():
            dirs.add(name)
            continue
        require(member.size >= 0 and len(files) < count, 'FFmpeg source archive file count/size')
        total += member.size
        require(total <= size, 'FFmpeg source archive expanded size limit')
        files[relative] = member
    require(len(files) == count and total == size, 'FFmpeg source archive count/size drift')
    require(all(not any('/'.join(p.split('/')[:i]) in files for i in range(1, len(p.split('/'))))
                for p in files), 'FFmpeg source archive path collision')
    return files


def extract_base(archive_path, root, plan):
    prefix = 'FFmpeg-' + BASE
    root.mkdir()
    with tarfile.open(archive_path, 'r:gz') as archive:
        entries = archive_entries(archive, prefix, plan['base_count'], plan['base_bytes'])
        for path, member in entries.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, dest.open('xb') as out:
                data = source.read(member.size + 1)
                require(len(data) == member.size, 'FFmpeg source archive short read')
                out.write(data)
            dest.chmod(0o755 if member.mode & 0o111 else 0o644)


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0')
    return subprocess.check_output(['git', '-c', 'core.autocrlf=false',
                                    '-c', 'core.filemode=true', '-C', str(root), *args],
                                   env=env, text=True, stderr=subprocess.STDOUT, timeout=120).strip()


def tree_identity(root, expected, count):
    git(root, 'add', '-f', '--', '.')
    require(git(root, 'write-tree') == expected
            and git(root, 'ls-files', '-z').count('\0') == count,
            'FFmpeg Git tree identity/count drift')


def fixed_json(path, wanted):
    data = path.read_bytes()
    require(blob(data) == wanted, 'FFmpeg plan identity drift: ' + path.name)
    return json.loads(data)


def validate_plan(plan):
    rows = plan['delta']
    require(plan['schema'] == 1 and plan['repository'] == 'FongMi/FFmpeg'
            and (plan['base_commit'], plan['base_tree'], plan['base_count'], plan['base_bytes'])
            == (BASE, BASE_TREE, 10953, 93361335)
            and (plan['target_commit'], plan['target_tree'], plan['projected_tree'],
                 plan['projected_count'], plan['projected_bytes']) ==
            (TARGET, TARGET_TREE, PROJECTED, 10987, 93869809)
            and (plan['excluded_count'], plan['excluded_bytes']) == (63, 1416193)
            and len(rows) == plan['delta_count'] == 86
            and len({row['path'] for row in rows}) == 86
            and sum(row['bytes'] for row in rows) == plan['delta_bytes'] == 4491029
            and all(safe_path(row['path']) and row['mode'] in ('100644', '100755')
                    and isinstance(row['bytes'], int) and 0 < row['bytes'] < 2 * 1024 * 1024
                    and re.fullmatch(r'[0-9a-f]{40}', row['blob']) for row in rows),
            'FFmpeg source projection plan drift')


def replay(data, expected, edits, result):
    require(blob(data) == expected, 'FFmpeg port base drift')
    for old, new in edits:
        old, new = old.encode(), new.encode()
        require(old and data.count(old) == 1, 'FFmpeg port anchor drift')
        data = data.replace(old, new, 1)
    require(blob(data) == result, 'FFmpeg port output drift')
    return data


def ports(src, work, deadline):
    producer = fixed_json(src / 'migration/ffmpeg-producer-port.json', PRODUCER_PLAN_BLOB)
    require(producer['source'] == 'FongMi/mpv-android@1bf892e3271e73d8649f2d209027f1fb17515d15'
            and producer['projected_source_tree'] == PROJECTED
            and producer['source_path'] == 'buildscripts/scripts/ffmpeg.sh'
            and producer['base_blob'] == '90e6de21643a374285a90fdde3a1369b32311451',
            'FFmpeg producer recipe identity drift')
    original = fixed_raw(work, 'FongMi/mpv-android', '1bf892e3271e73d8649f2d209027f1fb17515d15',
                         producer['source_path'], 2941, producer['base_blob'], deadline)
    patched = replay(original, producer['base_blob'],
                     [(e['old'], e['replacement']) for e in producer['edits']], producer['result_blob'])
    overlay = src / 'migration/ffmpeg-no-av3a.sh'
    require(patched == overlay.read_bytes(), 'FFmpeg projected producer overlay drift')
    subprocess.run(['bash', '-n', str(overlay)], check=True, timeout=15)
    consumer = fixed_json(src / 'migration/ffmpeg-consumer-port.json', CONSUMER_PLAN_BLOB)
    require(consumer['repository'] == 'FongMi/media'
            and consumer['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and consumer['path'] == 'libraries/decoder_ffmpeg/src/main/jni/CMakeLists.txt'
            and consumer['producer_projected_tree'] == PROJECTED, 'FFmpeg consumer identity drift')
    original = fixed_raw(work, consumer['repository'], consumer['commit'], consumer['path'],
                         consumer['base_bytes'], consumer['base'], deadline)
    patched = replay(original, consumer['base'], consumer['edits'], consumer['result'])
    require(len(patched) == consumer['result_bytes'], 'FFmpeg consumer output size drift')
    negatives = 0
    for mutant in (original + b'\n', original.replace(b'PRIVATE avcodec', b'PRIVATE bogus'),
                   original.replace(b'foreach(ffmpeg_lib', b'foreach(other')):
        try:
            replay(mutant, consumer['base'], consumer['edits'], consumer['result'])
        except RuntimeError:
            negatives += 1
    require(negatives == 3, 'FFmpeg consumer negative replay failure')
    (work / 'CMakeLists.consumer.txt').write_bytes(patched)
    print('PASS_FFMPEG_PRODUCER_CONSUMER_SOURCE_REPLAY', producer['result_blob'],
          consumer['result'], 'negative', negatives, flush=True)


def self_test():
    # These test the archive/path guards only, not a real source or native artifact.
    def sample(name, duplicate=False, symlink=False):
        memory = io.BytesIO()
        with tarfile.open(fileobj=memory, mode='w') as archive:
            item = tarfile.TarInfo(name)
            if symlink:
                item.type = tarfile.SYMTYPE
                item.linkname = '/tmp/escape'
                archive.addfile(item)
            else:
                item.size = 1
                archive.addfile(item, io.BytesIO(b'x'))
                if duplicate:
                    archive.addfile(item, io.BytesIO(b'x'))
        memory.seek(0)
        with tarfile.open(fileobj=memory, mode='r') as archive:
            archive_entries(archive, 'root', 1, 1)
    sample('root/valid.c')
    denied = 0
    for args in [('root/../outside',), ('root/.git/config',), ('root/dependency/avs3a/vendor.c',),
                 ('root/valid.c', True), ('root/valid.c', False, True), ('other/valid.c',)]:
        try:
            sample(*args)
        except RuntimeError:
            denied += 1
    require(denied == 6, 'FFmpeg archive guard negative failure')
    print('PASS_FFMPEG_ARCHIVE_GUARD_SELFTEST', 7, flush=True)


def configure_probe(root, work):
    # A dependency-free cross-configure is deliberately not the production
    # recipe: no make, renderer SDK, JNI, or binary output is adopted.
    ndk = Path(os.environ['ANDROID_HOME']) / 'ndk' / NDK
    require((ndk / 'source.properties').is_file() and
            re.search(r'(?m)^Pkg\.Revision\s*=\s*30\.0\.16248370\s*$', (ndk / 'source.properties').read_text()),
            'FFmpeg exact NDK r30 missing')
    tools = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin'
    env = dict(os.environ)
    for name in ('CC', 'CXX', 'CFLAGS', 'CPPFLAGS', 'CXXFLAGS', 'LDFLAGS', 'PKG_CONFIG_PATH',
                 'PKG_CONFIG_SYSROOT_DIR', 'CPATH', 'LIBRARY_PATH'):
        env.pop(name, None)
    empty = work / 'empty-pkgconfig'
    empty.mkdir()
    env.update(PATH=str(tools) + os.pathsep + env['PATH'], PKG_CONFIG_LIBDIR=str(empty))
    for abi, arch, cpu, triple in (
            ('arm64-v8a', 'aarch64', 'armv8-a', 'aarch64-linux-android24'),
            ('armeabi-v7a', 'arm', 'armv7-a', 'armv7a-linux-androideabi24')):
        out = work / ('configure-' + abi)
        out.mkdir()
        cc, cxx = tools / (triple + '-clang'), tools / (triple + '-clang++')
        require(all(p.is_file() for p in (cc, cxx, tools / 'llvm-ar', tools / 'llvm-nm',
                                        tools / 'llvm-ranlib', tools / 'llvm-strip')),
                'FFmpeg exact cross compiler missing')
        command = ['bash', str(root / 'configure'), '--target-os=android', '--enable-cross-compile',
                   '--arch=' + arch, '--cpu=' + cpu, '--cc=' + str(cc), '--cxx=' + str(cxx),
                   '--ld=' + str(cc), '--as=' + str(cc), '--ar=' + str(tools / 'llvm-ar'),
                   '--nm=' + str(tools / 'llvm-nm'), '--ranlib=' + str(tools / 'llvm-ranlib'),
                   '--strip=' + str(tools / 'llvm-strip'), '--disable-autodetect',
                   '--disable-everything', '--disable-doc', '--disable-programs', '--disable-network',
                   '--enable-static', '--enable-shared', '--enable-pic', '--enable-gpl', '--enable-version3',
                   '--enable-decoder=pcm_s16le', '--disable-libarcdav3a', '--disable-decoder=libarcdav3a',
                   '--extra-ldflags=-Wl,-z,max-page-size=16384']
        run = subprocess.run(command, cwd=out, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, timeout=240)
        if run.returncode:
            print(run.stdout[-8000:], flush=True)
            raise RuntimeError('FFmpeg dependency-free cross-configure failed: ' + abi)
        config = (out / 'config.h').read_text().splitlines()
        components = (out / 'config_components.h').read_text().splitlines()
        require('#define CONFIG_LIBARCDAV3A 0' in config
                and '#define CONFIG_LIBARCDAV3A_DECODER 0' in components
                and '#define CONFIG_PCM_S16LE_DECODER 1' in components,
                'FFmpeg configure AV3A/positive decoder gate failed: ' + abi)
        print('PASS_FFMPEG_NO_AV3A_CROSS_CONFIGURE_ONLY', abi, NDK, flush=True)


def main():
    require(len(sys.argv) == 3, 'usage: prepare-ffmpeg-source.py <candidate> <scratch-parent>')
    src, scratch = (Path(p).resolve() for p in sys.argv[1:])
    plan = fixed_json(src / 'migration/ffmpeg-source-projection.json', PROJECTION_BLOB)
    validate_plan(plan)
    self_test()
    with tempfile.TemporaryDirectory(prefix='fingmi-ffmpeg-projection-', dir=scratch) as tmp:
        work = Path(tmp)
        deadline = time.monotonic() + 360
        ports(src, work, deadline)
        archive = work / 'pre-av3a.tar.gz'
        # This is a deliberate fixed CLEAN ancestor input, not a fallback or an
        # archive of the AV3A-bearing target. The ancestor's full tree was
        # independently reconstructed from its metadata before choosing this URL.
        fetch('https://codeload.github.com/FongMi/FFmpeg/tar.gz/' + BASE,
              archive, 120 * 1024 * 1024, deadline)
        root = work / 'ffmpeg'
        extract_base(archive, root, plan)
        archive.unlink()
        git(root, 'init', '-q', '--template=')
        tree_identity(root, BASE_TREE, plan['base_count'])
        print('PASS_FFMPEG_PRE_AV3A_ANCESTOR_TREE', BASE_TREE, plan['base_count'], flush=True)
        for row in plan['delta']:
            path = root / row['path']
            data = fixed_raw(work, 'FongMi/FFmpeg', TARGET, row['path'], row['bytes'], row['blob'], deadline)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o755 if row['mode'] == '100755' else 0o644)
        tree_identity(root, PROJECTED, plan['projected_count'])
        require(blob((root / 'configure').read_bytes()) == 'ec3bc586e623ac2c4a0bcf05ecfbef374b7e45dc',
                'FFmpeg projected configure drift')
        # A local derived commit is not the upstream target commit. Its exact
        # tree is the source contract for the producer overlay.
        git(root, '-c', 'user.name=FingMi Source Projection', '-c', 'user.email=projection@invalid.example',
            'commit', '--no-gpg-sign', '-q', '-m', 'Verified retained FFmpeg source projection')
        require(git(root, 'rev-parse', 'HEAD^{tree}') == PROJECTED
                and not git(root, 'status', '--porcelain', '--untracked-files=all'),
                'FFmpeg projected checkout drift')
        print('PASS_FFMPEG_NO_AV3A_PROJECTED_TREE', PROJECTED, plan['projected_count'],
              plan['delta_count'], 'excluded', plan['excluded_count'], flush=True)
        configure_probe(root, work)
        print('FFMPEG_SOURCE_AND_CONFIGURE_ONLY_NO_PRODUCER_BINARY_NO_AAR_NO_APK', flush=True)


if __name__ == '__main__':
    main()
