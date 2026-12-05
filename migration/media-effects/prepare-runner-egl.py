#!/usr/bin/env python3
"""Runner-only Mesa provision and actual loaded-library provenance.

Use the trusted hosted Ubuntu image or its signed official Ubuntu archive.
No third-party repositories, no Maven access, no library copied into Android
AAR/APK. Package installation is limited to this disposable CI runner.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import runpy
import subprocess
import sys
import tempfile

PACKAGES=('libegl1','libgles2','libegl-mesa0','libgl1-mesa-dri')
LIB=Path('/usr/lib/x86_64-linux-gnu')
FILES={'egl':LIB/'libEGL.so.1','gles':LIB/'libGLESv2.so.2',
       'mesa':LIB/'libEGL_mesa.so.0','driver':LIB/'dri/swrast_dri.so',
       'vendor':Path('/usr/share/glvnd/egl_vendor.d/50_mesa.json')}
KEY=Path('/usr/share/keyrings/ubuntu-archive-keyring.gpg')
TOOLS={'dpkg-query':'/usr/bin/dpkg-query','apt-get':'/usr/bin/apt-get','sudo':'/usr/bin/sudo'}

def require(ok,why):
    if not ok:
        raise RuntimeError('runner Mesa: '+why)

def query(*args):
    return subprocess.check_output([TOOLS['dpkg-query'],*args],text=True,timeout=20).strip()

def installed(package):
    p=subprocess.run([TOOLS['dpkg-query'],'-W','-f=${db:Status-Status}',package+':amd64'],
                     capture_output=True,text=True,timeout=20)
    return p.returncode==0 and p.stdout=='installed'

def digest(path,algorithm):
    with path.open('rb') as f:
        return hashlib.file_digest(f,algorithm).hexdigest()

def record(path,allowed=None):
    real=Path(path).resolve(strict=True)
    require(real.is_file() and real.is_relative_to('/usr'),'not an installed system file: '+str(real))
    # Noble is usr-merged; dpkg may still record an old /lib member.
    # Accept the alias only when it resolves to these exact file bytes.
    member_path=real
    try:
        rows=query('-S',str(member_path)).splitlines()
    except subprocess.CalledProcessError:
        require(real.is_relative_to('/usr/lib'),'unowned system file '+str(real))
        member_path=Path('/lib')/real.relative_to('/usr/lib')
        require(member_path.resolve(strict=True)==real,'merged-usr alias mismatch')
        rows=query('-S',str(member_path)).splitlines()
    require(len(rows)==1 and rows[0].endswith(': '+str(member_path)),
            'ambiguous package owner '+str(real))
    owner=rows[0].removesuffix(': '+str(member_path))
    require(re.fullmatch(r'[a-z0-9][a-z0-9+.-]*(?::amd64)?',owner) and
            (allowed is None or owner.split(':')[0] in allowed),'unexpected package owner '+owner)
    status,version,arch=query('-W','-f=${db:Status-Status} ${Version} ${Architecture}',owner).split()
    require(status=='installed' and arch in ('amd64','all'),'package not installed '+owner)
    db=Path('/var/lib/dpkg/info')/(owner+'.md5sums')
    if not db.is_file() and ':' not in owner:
        db=Path('/var/lib/dpkg/info')/(owner+':'+arch+'.md5sums')
    require(db.is_file() and not db.is_symlink(),'missing installed package manifest '+owner)
    member=str(member_path).lstrip('/')
    checks=[line.split(None,1)[0] for line in db.read_text().splitlines()
            if len(line.split(None,1))==2 and line.split(None,1)[1]==member]
    require(len(checks)==1 and digest(real,'md5')==checks[0],
            'installed file differs from dpkg manifest '+str(real))
    print('SDR_EGL_SYSTEM_PACKAGE_FILE',json.dumps({'path':str(real),'package':owner,'version':version,
          'architecture':arch,'bytes':real.stat().st_size,'sha256':digest(real,'sha256')},
          sort_keys=True),flush=True)
    return real

def run(command,timeout,env=None):
    subprocess.run(command,check=True,timeout=timeout,env=env)

def update_signed_indexes(args, lists, env=None):
    helper = Path(__file__).resolve().parent.parent / 'runner-apt-update.py'
    require(helper.is_file() and helper.resolve() == helper, 'signed update helper path')
    data = helper.read_bytes()
    require(hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
            == 'f6061e8466f2b42e80c2c399073fab099c3870d8', 'signed update helper identity')
    runpy.run_path(str(helper))['update_signed_indexes'](args, lists, env)


def prepare():
    release=dict(line.split('=',1) for line in Path('/etc/os-release').read_text().splitlines()
                 if '=' in line)
    require(release.get('ID','').strip('"')=='ubuntu' and
            release.get('VERSION_CODENAME','').strip('"')=='noble' and
            platform.machine()=='x86_64','expected Ubuntu Noble x64')
    missing=[name for name in PACKAGES if not installed(name)]
    missing_files=[name for name,path in FILES.items() if not path.is_file()]
    if missing or missing_files:
        require(os.environ.get('GITHUB_ACTIONS')=='true' and
                os.environ.get('RUNNER_OS')=='Linux' and
                os.environ.get('GITHUB_REPOSITORY')=='rileyaaa/FingMi-Xray' and
                os.environ.get('GITHUB_REF')=='refs/heads/FingMi-Xray_5.9.0-adapted',
                'package provisioning is restricted to this disposable runner')
        require(missing,'installed packages have missing files; do not repair unknown drift')
        record(KEY,{'ubuntu-keyring'})
        print('SDR_EGL_PROVISION_OFFICIAL_UBUNTU',','.join(missing),
              'signed noble/noble-updates/noble-security; no third-party sources',flush=True)
        with tempfile.TemporaryDirectory(prefix='fingmi-mesa-apt-',dir=os.environ['RUNNER_TEMP']) as temp:
            owned=Path(temp)
            for path in (owned/'lists',owned/'archives'):
                path.mkdir()
                path.chmod(0o755)
            sources=owned/'ubuntu.list'
            sources.write_text(
                'deb [arch=amd64 signed-by='+str(KEY)+'] https://archive.ubuntu.com/ubuntu/ noble main universe\n'
                'deb [arch=amd64 signed-by='+str(KEY)+'] https://archive.ubuntu.com/ubuntu/ noble-updates main universe\n'
                'deb [arch=amd64 signed-by='+str(KEY)+'] https://security.ubuntu.com/ubuntu/ noble-security main universe\n',
                encoding='ascii')
            # The parent owns this temporary directory; apt uses its normal
            # unprivileged _apt sandbox for downloads. Permit traversal/read
            # of only the public source list, not the surrounding work tree.
            owned.chmod(0o755)
            sources.chmod(0o644)
            args=[TOOLS['sudo'],'-n',TOOLS['apt-get'],
                  '-o','Dir::Etc::sourcelist='+str(sources),'-o','Dir::Etc::sourceparts=-',
                  '-o','Dir::State::lists='+str(owned/'lists'),
                  '-o','Dir::Cache::archives='+str(owned/'archives'),
                  '-o','APT::Get::AllowUnauthenticated=false',
                  '-o','Acquire::AllowInsecureRepositories=false',
                  '-o','Acquire::AllowDowngradeToInsecureRepositories=false',
                  '-o','Dir::Cache::pkgcache=','-o','Dir::Cache::srcpkgcache=',
                  '-o','Acquire::AllowWeakRepositories=false',
                  '-o','APT::Update::Error-Mode=any',
                  '-o','Acquire::Check-Valid-Until=true','-o','Acquire::Check-Date=true',
                  '-o','Acquire::https::Verify-Peer=true','-o','Acquire::https::Verify-Host=true',
                  '-o','Acquire::Retries=0','-o','Acquire::https::Timeout=25']
            # apt verifies signed Release and package hashes. Never bypass
            # signatures, run broad upgrades, remove packages, or use a mirror
            # selected from input. The package solver chooses matching Noble versions.
            try:
                update_signed_indexes(args, owned/'lists')
                run(args+['-s','--no-install-recommends','--no-remove','install',*PACKAGES],45)
                run(args+['-y','--no-install-recommends','--no-remove','install',*PACKAGES],180)
            finally:
                # APT creates root/_apt-owned subdirectories in this unique
                # scratch path. Return ownership for normal scoped teardown.
                run([TOOLS['sudo'],'-n','/usr/bin/chown','-hR',
                     str(os.getuid())+':'+str(os.getgid()),
                     str(owned/'lists'),str(owned/'archives')],30)
        require(all(installed(name) for name in PACKAGES),'Mesa package installation incomplete')
        print('PASS_SDR_EGL_OFFICIAL_UBUNTU_PACKAGE_PROVISION',flush=True)
    else:
        print('SDR_EGL_USE_EXISTING_TRUSTED_RUNNER_PACKAGES',flush=True)
    egl=record(FILES['egl'],{'libegl1'})
    gles=record(FILES['gles'],{'libgles2'})
    mesa=record(FILES['mesa'],{'libegl-mesa0'})
    driver=record(FILES['driver'])
    vendor=record(FILES['vendor'],{'libegl-mesa0'})
    data=json.loads(vendor.read_text())
    require(data.get('ICD',{}).get('library_path') in ('libEGL_mesa.so.0',str(FILES['mesa']),str(mesa)),
            'unexpected Mesa vendor manifest')
    env=dict(os.environ)
    for name in ('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT','LIBGL_DRIVERS_PATH','LIBGL_ALWAYS_SOFTWARE',
                 'MESA_LOADER_DRIVER_OVERRIDE','GALLIUM_DRIVER','EGL_PLATFORM',
                 '__EGL_VENDOR_LIBRARY_DIRS','__EGL_VENDOR_LIBRARY_FILENAMES',
                 'DRI_PRIME','MESA_GL_VERSION_OVERRIDE','MESA_GLES_VERSION_OVERRIDE'):
        env.pop(name,None)
    env.update(FINGMI_EGL_LIB=str(egl),FINGMI_GLES_LIB=str(gles),
               FINGMI_MESA_LIB=str(mesa),FINGMI_MESA_DRIVER=str(driver),
               LIBGL_DRIVERS_PATH=str(LIB/'dri'),LIBGL_ALWAYS_SOFTWARE='1',
               EGL_PLATFORM='surfaceless',__EGL_VENDOR_LIBRARY_FILENAMES=str(vendor))
    return env

def record_loaded():
    # This runs in the actual pixel-test process after eglMakeCurrent.
    mapped=set()
    for line in Path('/proc/self/maps').read_text().splitlines():
        fields=line.split(None,5)
        if len(fields)!=6 or not fields[5].startswith('/'):
            continue
        p=Path(fields[5])
        if re.match(r'(?:libEGL|libGLESv2|libGLdispatch|libglapi|libgallium|libgbm|libLLVM|(?:kms_)?swrast_dri)',p.name):
            require(p.is_file(),'deleted/unowned mapped GL library')
            mapped.add(p.resolve())
    expected={Path(os.environ[x]) for x in ('FINGMI_EGL_LIB','FINGMI_GLES_LIB','FINGMI_MESA_LIB')}
    require(expected<=mapped,'actual EGL/GLES/Mesa provider mapping absent')
    driver=Path(os.environ['FINGMI_MESA_DRIVER'])
    require(driver in mapped or any(p.name.startswith('libgallium') for p in mapped),
            'actual Mesa software driver mapping absent')
    for path in sorted(mapped):
        record(path)
    print('PASS_SDR_EGL_ACTUAL_LOADED_PACKAGE_PROVENANCE',len(mapped),flush=True)

if __name__=='__main__':
    require(len(sys.argv)==4,'usage: prepare-runner-egl.py shader-script effect-aar history')
    env=prepare()
    run([sys.executable,*sys.argv[1:]],120,env=env)
