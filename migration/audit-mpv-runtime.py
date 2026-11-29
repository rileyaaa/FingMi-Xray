#!/usr/bin/env python3
"""Inspect official MPV runtime APKs; never install, sign, use or redistribute them."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ASSETS = {
    'arm64-v8a': (18284822, 'a99e5e300473894451eb4891abbe017e44c2042b0e499279927c72f6e7a67040', 'v8.apk'),
    'armeabi-v7a': (15041504, 'd26766d1fe0057c4bcc11c6e3eed4f742d16cb9e9115ddfc322c67858c7d9146', 'v7.apk'),
}
GOLDEN = {
    'arm64-v8a': 'b5ac05193c1e19809fc7ffb3048f7d75aaa2124eace9953d669f4a81a477c21d',
    'armeabi-v7a': 'cacc7a90ce082adf955fc80a444b54f8cc86d5b5c3ac7acb13d1392b59928bda',
}
SPLIT = {'libavcodec.so', 'libavdevice.so', 'libavfilter.so', 'libavformat.so',
         'libavutil.so', 'libswresample.so', 'libswscale.so'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=90)


SIGNER_PROBE = """
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.TreeSet;

class VerifiedApkSigners {
    public static void main(String[] args) throws Exception {
        if (args.length != 1) throw new IllegalArgumentException("APK argument");
        var result = new ApkVerifier.Builder(new File(args[0])).build().verify();
        if (!result.isVerified() || result.getSignerCertificates().isEmpty())
            throw new IllegalStateException("APK signer verification failed");
        var digests = new TreeSet<String>();
        for (var cert : result.getSignerCertificates()) {
            var digest = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(cert.getEncoded()));
            if (!digests.add(digest)) throw new IllegalStateException("Duplicate APK signer certificate");
        }
        for (var digest : digests) System.out.println(digest);
    }
}
"""


def signers(tools, apk, role, abi, probe):
    # Verify the actual APK twice using the same fixed SDK apksig implementation.
    # The CLI output format is diagnostic, never a substitute for verified certs.
    jar = tools / 'lib/apksigner.jar'
    java = Path(os.environ['JAVA_HOME']) / 'bin/java'
    require(jar.is_file() and java.is_file(), 'fixed apksig JAR or JDK absent')
    cli = subprocess.run([str(java), '-jar', str(jar), 'verify', '--verbose',
                          '--print-certs', str(apk)], capture_output=True, text=True, timeout=90)
    legacy = re.findall(r'^Signer #[0-9]+ certificate SHA-256 digest:\s*([0-9a-fA-F]{64})\s*$',
                        cli.stdout, re.M)
    print('MPV_SIGNER_CLI', role, abi, 'exit', cli.returncode,
          'legacy_digest_count', len(legacy), flush=True)
    require(cli.returncode == 0, 'APK CLI signature verification failed')
    verified = subprocess.run([str(java), '--class-path', str(jar), str(probe), str(apk)],
                              capture_output=True, text=True, timeout=90)
    values = verified.stdout.splitlines()
    valid = (bool(values) and len(values) == len(set(values))
             and all(re.fullmatch(r'[0-9a-f]{64}', v) for v in values))
    print('MPV_SIGNER_API', role, abi, 'exit', verified.returncode,
          'verified_digest_count', len(values) if valid else 0, flush=True)
    require(verified.returncode == 0 and valid, 'APK verified signer API proof absent or ambiguous')
    # If the legacy CLI layout is present it must agree, including cardinality.
    require(not legacy or sorted(v.lower() for v in legacy) == sorted(values),
            'APK CLI/API signer proof disagreement')
    return sorted(values)


def verify_elf(path, abi):
    hdr = run('readelf', '-hW', str(path))
    cls, machine = ('ELF64', 'AArch64') if abi == 'arm64-v8a' else ('ELF32', 'ARM')
    require(re.search(r'^\s*Class:\s+' + cls + r'\s*$', hdr, re.M)
            and re.search(r'^\s*Machine:\s+' + machine + r'\s*$', hdr, re.M)
            and re.search(r'^\s*Type:\s+DYN\b', hdr, re.M), 'MPV runtime ELF ABI mismatch')
    deps = set(re.findall(r'Shared library: \[([^\]]+)\]', run('readelf', '-dW', str(path))))
    require('libffmpeg.so' in deps and not deps.intersection(SPLIT)
            and (path.name != 'libplayer.so' or 'libmpv.so' in deps), 'MPV unified FFmpeg contract mismatch')
    loads = [line.split() for line in run('readelf', '-lW', str(path)).splitlines()
             if line.lstrip().startswith('LOAD ')]
    require(loads, 'MPV runtime ELF LOAD absent')
    aligned = all(int(c[-1], 16) >= 16384 and
                  int(c[1], 16) % 16384 == int(c[2], 16) % 16384 for c in loads)
    return sorted(deps), aligned


def inspect(work, tools, abi, size, wanted, golden_name, probe):
    golden = work / golden_name
    require(golden.is_file() and file_sha(golden) == GOLDEN[abi], 'golden host input drift')
    apk = work / ('official-runtime-mpv-' + abi + '.apk')
    require(not apk.exists(), 'MPV audit destination exists')
    url = ('https://github.com/FongMi/Release/releases/download/module/'
           'runtime-mpv-1.1.3-' + abi + '.apk')
    subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                    '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '15',
                    '--max-time', '120', '--max-filesize', str(size), '--output', str(apk), url],
                   check=True)
    require(apk.stat().st_size == size and file_sha(apk) == wanted, 'MPV runtime release asset drift')
    signer = signers(tools, apk, 'official', abi, probe)
    golden_signer = signers(tools, golden, 'golden', abi, probe)
    badging = run(str(tools / 'aapt2'), 'dump', 'badging', str(apk))
    identity = re.search(r"^package: name='([^']+)' versionCode='([0-9]+)' versionName='([^']+)'", badging, re.M)
    require(identity and identity[1] == 'com.fongmi.runtime.mpv'
            and identity[3] == '1.1.3', 'MPV APK manifest identity mismatch')
    expected = {f'lib/{abi}/{lib}' for lib in ('libmpv.so', 'libplayer.so')}
    with ZipFile(apk) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and set(n for n in names if n.endswith('.so')) == expected
                and not any('av3a' in n.lower() for n in names), 'MPV runtime unexpected native payload')
        meta = z.getinfo('assets/runtime.json')
        require(0 < meta.file_size <= 65536, 'MPV runtime metadata size')
        metadata = json.loads(z.read(meta))
        require(metadata['module'] == 'mpv' and metadata['packageName'] == identity[1]
                and metadata['versionCode'] == int(identity[2]) and metadata['versionName'] == identity[3]
                and metadata['abi'] == abi and metadata['compatibilityId'] == 'mpv-jni-ffmpeg-shared-v1'
                and metadata['library'] == f'lib/{abi}/libplayer.so', 'MPV runtime metadata mismatch')
        cpp = metadata['hostLibraries']
        require(set(cpp) == {'libc++_shared.so'} and re.fullmatch(r'[0-9a-f]{64}', cpp['libc++_shared.so']),
                'MPV runtime host C++ digest missing')
        files = metadata['files']
        require(len(files) == 2 and {f['path'] for f in files} == expected, 'MPV runtime file list mismatch')
        observed = {}
        for entry in files:
            name = entry['path']
            info = z.getinfo(name)
            require(0 < info.file_size == entry['size'] <= 128 * 1024 * 1024, 'MPV runtime native size mismatch')
            data = z.read(info)
            require(sha(data) == entry['sha256'], 'MPV runtime native hash mismatch')
            local = work / ('audit-' + abi)
            local.mkdir(exist_ok=True)
            out = local / Path(name).name
            out.write_bytes(data)
            deps, aligned = verify_elf(out, abi)
            observed[out.name] = dict(bytes=info.file_size, sha256=entry['sha256'], needed=deps, elf_16k=aligned)
            out.unlink()
        primary = observed['libplayer.so']
        require(metadata['sha256'] == primary['sha256'] and metadata['size'] == primary['bytes'],
                'MPV runtime primary metadata mismatch')
    with ZipFile(golden) as z:
        entry = f'lib/{abi}/libc++_shared.so'
        require(z.namelist().count(entry) <= 1, 'golden host C++ duplicate')
        golden_cpp = sha(z.read(entry)) if entry in z.namelist() else None
    zipalign = subprocess.run([str(tools / 'zipalign'), '-c', '-P', '16', '4', str(apk)],
                              capture_output=True, timeout=90, check=False)
    result = dict(abi=abi, version=identity[3], version_code=int(identity[2]),
                  official_runtime_sha256=wanted, runtime_signers=signer,
                  golden_host_signers=golden_signer, signer_match=signer == golden_signer,
                  expected_candidate_cpp=cpp['libc++_shared.so'], golden_host_cpp=golden_cpp,
                  golden_cpp_match=golden_cpp == cpp['libc++_shared.so'], apk_zipalign_16k=zipalign.returncode == 0,
                  native=observed, candidate_host_built=False, current_formal_signer_verified=False,
                  installed=False, distribution_approved=False)
    print('MPV_OFFICIAL_RUNTIME_AUDIT', json.dumps(result, sort_keys=True), flush=True)
    if not result['signer_match']:
        print('MPV_OFFICIAL_RUNTIME_GOLDEN_SIGNER_MISMATCH_NO_ADOPTION', abi, flush=True)
    if not result['apk_zipalign_16k'] or not all(row['elf_16k'] for row in observed.values()):
        print('MPV_OFFICIAL_RUNTIME_ALIGNMENT_MISMATCH_NO_ADOPTION', abi, flush=True)


def main():
    require(len(sys.argv) == 2, 'usage: audit-mpv-runtime.py <owned retained-Xray scratch>')
    work = Path(sys.argv[1]).resolve()
    tools = Path(os.environ['ANDROID_HOME']) / 'build-tools/37.0.0'
    require(all((tools / p).is_file() for p in ('apksigner', 'aapt2', 'zipalign'))
            and re.search(r'(?m)^Pkg\.Revision\s*=\s*37\.0\.0\s*$', (tools / 'source.properties').read_text()),
            'fixed Build Tools 37.0.0 absent')
    with tempfile.TemporaryDirectory(prefix='verified-signers-', dir=work) as tmp:
        probe = Path(tmp) / 'VerifiedApkSigners.java'
        probe.write_text(SIGNER_PROBE, encoding='utf-8')
        failures = []
        for abi, (size, wanted, golden) in ASSETS.items():
            try:
                inspect(work, tools, abi, size, wanted, golden, probe)
            except (RuntimeError, subprocess.SubprocessError, OSError, ValueError) as exc:
                # The actual fixed failure is reported; do not expose cert DNs, CLI
                # output or arbitrary exception data. Continue independent ABI audit.
                print('MPV_OFFICIAL_RUNTIME_AUDIT_ABI_FAILED', abi, type(exc).__name__, flush=True)
                failures.append(exc)
        if failures:
            raise failures[0]
    print('MPV_OFFICIAL_RUNTIME_READ_ONLY_AUDIT_NO_INSTALL_NO_ADOPTION', flush=True)


if __name__ == '__main__':
    main()
