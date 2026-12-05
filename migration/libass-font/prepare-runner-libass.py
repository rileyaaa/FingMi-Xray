#!/usr/bin/env python3
"""Trusted runner-local libass for the Linux consumer test only.

Prefer dpkg-owned installed bytes. Otherwise use the same signed Ubuntu Noble
archive boundary as the existing Mesa probe, pin the selected package versions
and signed-index SHA256 before downloading, and extract into owned scratch.
No system installation, third-party source, Android AAR input or native rebuild.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import runpy
import subprocess
import tempfile

EGL_HELPER = 'migration/media-effects/prepare-runner-egl.py'
EGL_BLOB = 'd59c085d890ce7585a8e4f86125fdb40728eb8b8'
KEY = Path('/usr/share/keyrings/ubuntu-archive-keyring.gpg')
LIB = Path('/usr/lib/x86_64-linux-gnu')
PACKAGES = {'libass9', 'libfontconfig1', 'libfreetype6', 'libfribidi0',
            'libharfbuzz0b', 'libunibreak5', 'libunibreak6'}
VERSION = r'[A-Za-z0-9.+:~_-]+'
CLEAN = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8'}
MAX_DEB = 32 * 1024 * 1024

def require(ok, why):
    if not ok:
        raise RuntimeError('runner libass: ' + why)

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def emit(label, row):
    print(label, json.dumps(row, sort_keys=True, ensure_ascii=True), flush=True)

def command(argv, timeout, cwd=None):
    return subprocess.check_output([str(x) for x in argv], cwd=cwd, env=CLEAN,
                                   text=True, timeout=timeout)

def run(argv, timeout, cwd=None):
    subprocess.run([str(x) for x in argv], cwd=cwd, env=CLEAN, check=True, timeout=timeout)

def installed(package):
    result = subprocess.run(['/usr/bin/dpkg-query', '-W', '-f=' + chr(36) + '{db:Status-Status}',
                             package + ':amd64'], env=CLEAN, capture_output=True,
                            text=True, timeout=15)
    if result.returncode:
        require(result.returncode == 1, 'dpkg status query failure')
        return False
    return result.stdout == 'installed'

def parse_control(raw):
    rows = []
    row = {}
    for line in raw.splitlines():
        if not line:
            if row:
                rows.append(row)
                row = {}
        elif line[0].isspace():
            continue
        else:
            key, sep, value = line.partition(':')
            require(sep and key not in row, 'ambiguous package control record')
            row[key] = value.strip()
    if row:
        rows.append(row)
    return rows

def select_library(directory):
    files = [p for p in directory.glob('libass.so.9.*')
             if re.fullmatch(r'libass\.so\.9\.[0-9]+\.[0-9]+', p.name)
             and p.is_file() and p.resolve() == p]
    require(len(files) == 1, 'unique libass9 payload absent')
    library = files[0]
    link = directory / 'libass.so.9'
    require(link.is_symlink() and link.resolve(strict=True) == library,
            'libass SONAME link differs from payload')
    return library

def signed_metadata(cache, package, version):
    require(package in PACKAGES and re.fullmatch(VERSION, version), 'unexpected solver input')
    records = parse_control(command(cache + ['show', package + ':amd64=' + version], 25))
    matches = [x for x in records if x.get('Package') == package
               and x.get('Architecture') == 'amd64' and x.get('Version') == version
               and re.fullmatch(r'[0-9a-f]{64}', x.get('SHA256', ''))
               and re.fullmatch(r'[0-9]+', x.get('Size', ''))
               and re.fullmatch(r'pool/(?:main|universe)/[A-Za-z0-9+./_~%-]+\.deb',
                                x.get('Filename', ''))
               and '..' not in x['Filename'].split('/')]
    identities = {(x['SHA256'], int(x['Size']), x['Filename']) for x in matches}
    require(len(identities) == 1, 'signed index identity absent/ambiguous ' + package)
    sha, size, filename = identities.pop()
    require(0 < size <= MAX_DEB, 'package size bound')
    return {'package': package, 'version': version, 'architecture': 'amd64',
            'sha256': sha, 'bytes': size, 'filename': filename}

def provision(work, record, update_signed_indexes):
    require(os.environ.get('GITHUB_ACTIONS') == 'true' and
            os.environ.get('RUNNER_OS') == 'Linux' and
            os.environ.get('GITHUB_REPOSITORY') == 'rileyaaa/FingMi-Xray' and
            os.environ.get('GITHUB_REF') == 'refs/heads/FingMi-Xray_5.9.0-adapted',
            'official package acquisition only on disposable candidate runner')
    record(KEY, {'ubuntu-keyring'})
    dest = work / 'libass-host-packages'
    dest.mkdir()
    extracted = {}
    libdirs = []
    with tempfile.TemporaryDirectory(prefix='fingmi-libass-apt-',
                                     dir=os.environ['RUNNER_TEMP']) as temp:
        owned = Path(temp)
        owned.chmod(0o755)
        for name in ('lists', 'archives', 'downloads'):
            (owned / name).mkdir(mode=0o755)
        sources = owned / 'ubuntu.list'
        sources.write_text(
            'deb [arch=amd64 signed-by=' + str(KEY) + '] https://archive.ubuntu.com/ubuntu/ noble main universe\n'
            'deb [arch=amd64 signed-by=' + str(KEY) + '] https://archive.ubuntu.com/ubuntu/ noble-updates main universe\n'
            'deb [arch=amd64 signed-by=' + str(KEY) + '] https://security.ubuntu.com/ubuntu/ noble-security main universe\n',
            encoding='ascii')
        sources.chmod(0o644)
        options = [
            '-o', 'Dir::Etc::sourcelist=' + str(sources), '-o', 'Dir::Etc::sourceparts=-',
            '-o', 'Dir::State::lists=' + str(owned / 'lists'),
            '-o', 'Dir::Cache::archives=' + str(owned / 'archives'),
            '-o', 'Dir::Cache::pkgcache=', '-o', 'Dir::Cache::srcpkgcache=',
            '-o', 'APT::Get::AllowUnauthenticated=false',
            '-o', 'Acquire::AllowInsecureRepositories=false',
            '-o', 'Acquire::AllowDowngradeToInsecureRepositories=false',
            '-o', 'Acquire::AllowWeakRepositories=false', '-o', 'APT::Update::Error-Mode=any',
            '-o', 'Acquire::Check-Valid-Until=true', '-o', 'Acquire::Check-Date=true',
            '-o', 'Acquire::https::Verify-Peer=true', '-o', 'Acquire::https::Verify-Host=true',
            '-o', 'Acquire::Retries=0', '-o', 'Acquire::https::Timeout=25',
        ]
        apt = ['/usr/bin/apt-get', *options]
        cache = ['/usr/bin/apt-cache', *options]
        print('LIBASS_OFFICIAL_UBUNTU_SIGNED_INDEX noble amd64', flush=True)
        try:
            update_signed_indexes(['/usr/bin/sudo', '-n', *apt], owned / 'lists', CLEAN)
            releases = sorted((owned / 'lists').glob('*_InRelease'))
            require({p.name for p in releases} == {
                'archive.ubuntu.com_ubuntu_dists_noble_InRelease',
                'archive.ubuntu.com_ubuntu_dists_noble-updates_InRelease',
                'security.ubuntu.com_ubuntu_dists_noble-security_InRelease',
            } and all(p.is_file() and not p.is_symlink() for p in releases),
                'unexpected or incomplete signed archive index')
            for release in releases:
                emit('LIBASS_OFFICIAL_SIGNED_RELEASE', {'name': release.name,
                     'sha256': digest(release), 'bytes': release.stat().st_size})
            policy = command(cache + ['policy', 'libass9:amd64'], 25)
            versions = re.findall(r'(?m)^\s*Candidate:\s*(\S+)\s*$', policy)
            require(len(versions) == 1 and re.fullmatch(VERSION, versions[0])
                    and versions[0] != '(none)', 'signed libass candidate absent')
            target = 'libass9:amd64=' + versions[0]
            # Read-only dependency plan. Never alter installed package state.
            # Any upgrade/removal or unexpected missing dependency fails closed.
            simulation = command(apt + ['-s', '--no-install-recommends', '--no-remove',
                                         '--no-upgrade', 'install', target], 45)
            plan = {}
            for line in simulation.splitlines():
                require(not line.startswith(('Remv ', 'Purg ')), 'solver requested removal')
                if not line.startswith('Inst '):
                    continue
                match = re.fullmatch(r'Inst ([a-z0-9+.-]+)(?::amd64)? \((\S+) .+ \[amd64\]\)', line)
                require(match is not None, 'solver requested upgrade or unreviewed architecture')
                name, version = match.groups()
                require(name in PACKAGES and name not in plan and not installed(name),
                        'unexpected or already-installed solver package ' + name)
                plan[name] = signed_metadata(cache, name, version)
            require('libass9' in plan and plan['libass9']['version'] == versions[0]
                    and len(plan) <= len(PACKAGES), 'incomplete exact package plan')
            for row in plan.values():
                emit('LIBASS_OFFICIAL_PACKAGE_PIN_BEFORE_DOWNLOAD', row)
            pins = [name + ':amd64=' + row['version'] for name, row in sorted(plan.items())]
            # The package identities are now frozen for this run. apt download
            # also checks signed-index hashes; independently rehash every DEB.
            download = owned / 'downloads'
            run(apt + ['download', *pins], 120, cwd=download)
            files = list(download.iterdir())
            require(len(files) == len(plan)
                    and all(p.is_file() and not p.is_symlink() and p.suffix == '.deb' for p in files),
                    'unexpected downloaded package closure')
            seen = set()
            for path in sorted(files):
                control = parse_control(command(['/usr/bin/dpkg-deb', '-f', path], 20))
                require(len(control) == 1, 'downloaded package control identity')
                info = control[0]
                name = info.get('Package')
                require(name in plan and name not in seen, 'unreviewed downloaded package')
                row = plan[name]
                require(info.get('Version') == row['version'] and
                        info.get('Architecture') == row['architecture'] and
                        path.stat().st_size == row['bytes'] and digest(path) == row['sha256'],
                        'downloaded package hash/identity mismatch ' + name)
                seen.add(name)
                emit('LIBASS_OFFICIAL_PACKAGE_VERIFIED', row)
                package_root = dest / name
                package_root.mkdir()
                run(['/usr/bin/dpkg-deb', '-x', path, package_root], 30)
                for relative in ('usr/lib/x86_64-linux-gnu', 'lib/x86_64-linux-gnu'):
                    directory = package_root / relative
                    if not directory.is_dir():
                        continue
                    require(directory.resolve() == directory, 'linked extracted library directory')
                    libdirs.append(directory)
                    for member in directory.iterdir():
                        if member.is_symlink():
                            require(member.resolve(strict=True).is_relative_to(package_root),
                                    'extracted library link escapes package')
                        elif member.is_file() and '.so' in member.name:
                            extracted[member] = (name, digest(member))
            require(seen == set(plan), 'verified package closure incomplete')
        finally:
            # Only APT's owned scratch directories are touched by sudo.
            run(['/usr/bin/sudo', '-n', '/usr/bin/chown', '-hR',
                 str(os.getuid()) + ':' + str(os.getgid()),
                 owned / 'lists', owned / 'archives'], 30)
    require(not installed('libass9'), 'unexpected system installation')
    primary = dest / 'libass9'
    choices = [d for d in libdirs if d.is_relative_to(primary)]
    require(len(choices) == 1, 'ambiguous extracted libass library directory')
    library = select_library(choices[0])
    require(library in extracted and extracted[library] == ('libass9', digest(library)),
            'extracted libass member identity')
    emit('LIBASS_OFFICIAL_EXTRACTED_LIBRARY', {
        'package': 'libass9', 'name': library.name, 'sha256': digest(library),
        'bytes': library.stat().st_size, 'system_install': False})
    return library, libdirs, extracted

def prepare(src, work):
    path = src / EGL_HELPER
    require(path.is_file() and path.resolve() == path and blob(path.read_bytes()) == EGL_BLOB,
            'fixed official runner package provenance helper drift')
    egl = runpy.run_path(str(path))
    record = egl['record']
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines()
                   if '=' in line)
    require(release.get('ID', '').strip('"') == 'ubuntu' and
            release.get('VERSION_CODENAME', '').strip('"') == 'noble' and
            platform.machine() == 'x86_64', 'expected Ubuntu Noble x64 runner')
    if installed('libass9'):
        library = select_library(LIB)
        require(record(library, {'libass9'}) == library, 'installed libass identity')
        dirs, extracted = [], {}
        print('LIBASS_TRUSTED_INSTALLED_PACKAGE', flush=True)
    else:
        library, dirs, extracted = provision(work, record, egl['update_signed_indexes'])
    cc = Path('/usr/bin/cc').resolve(strict=True)
    require(cc.is_file() and cc.parent == Path('/usr/bin'), 'runner C compiler absent')
    record(cc, {'gcc-12', 'gcc-13', 'gcc-14', 'gcc-15',
                'gcc-12-x86-64-linux-gnu', 'gcc-13-x86-64-linux-gnu',
                'gcc-14-x86-64-linux-gnu', 'gcc-15-x86-64-linux-gnu'})
    return {'library': library, 'cc': cc, 'dirs': dirs, 'extracted': extracted,
            'record': record}

def verify_linkage(executable, state, env):
    # ldd is applied only to the just-compiled fixture linked to the verified
    # installed/official package, not an arbitrary downloaded executable.
    raw = subprocess.check_output(['/usr/bin/ldd', str(executable)], env=env,
                                  text=True, timeout=25)
    require('not found' not in raw, 'missing host library dependency')
    seen = set()
    owners = {'libass.so': {'libass9'}, 'libfontconfig.so': {'libfontconfig1'},
              'libfreetype.so': {'libfreetype6'}, 'libfribidi.so': {'libfribidi0'},
              'libharfbuzz.so': {'libharfbuzz0b'},
              'libunibreak.so': {'libunibreak5', 'libunibreak6'}}
    for name, path in re.findall(r'(?m)^\s*(lib\S+)\s+=>\s+(\S+)\s+\(', raw):
        allowed = next((v for k, v in owners.items() if name.startswith(k + '.')), None)
        if allowed is None:
            continue
        real = Path(path).resolve(strict=True)
        require(real.is_file(), 'unavailable mapped dependency')
        if real in state['extracted']:
            owner, expected = state['extracted'][real]
            require(owner in allowed and digest(real) == expected, 'extracted dependency drift')
            emit('LIBASS_LINKED_OFFICIAL_MEMBER', {'name': name, 'package': owner, 'sha256': expected})
        else:
            state['record'](real, allowed)
        if name == 'libass.so.9':
            require(real == state['library'], 'wrong linked libass')
        seen.add(name)
    require('libass.so.9' in seen and any(n.startswith('libfontconfig.so.') for n in seen),
            'actual libass/fontconfig linkage absent')
    print('PASS_LIBASS_HOST_LINKED_PACKAGE_PROVENANCE', len(seen), flush=True)
