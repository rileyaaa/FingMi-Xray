#!/usr/bin/env python3
"""Offline tests of actual installer/ELF guards; no Gradle resolution or Android.

--elf-fixtures additionally compiles bare ARM shared-object fixtures with the
installed Clang/lld and inspects their real ELF headers. No SDK, product SO,
package, native execution, dependency download or substitute host is involved.
"""
from pathlib import Path
import argparse
import contextlib
import hashlib
import io
import os
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / 'migration/build-libraries.py'
POLICY = ROOT / 'migration/gradle-repositories.init.gradle'
checks = 0


def check(value, message):
    global checks
    checks += 1
    if not value:
        raise AssertionError(message)


def rejected(action, why):
    try:
        action()
    except (RuntimeError, FileExistsError) as exc:
        check(why in str(exc), 'wrong rejection: ' + str(exc))
    else:
        raise AssertionError('unexpected acceptance: ' + why)


def plugin_portal_contract(policy):
    # Source-shape regression only: this does not execute Groovy or resolve a
    # plugin. The implicit-portal bug must also be retested by real Gradle.
    before = policy.partition('gradle.beforeSettings { settings ->\n')[2].partition(
        'gradle.settingsEvaluated { settings ->\n')[0]
    after = policy.partition('gradle.settingsEvaluated { settings ->\n')[2].partition(
        'gradle.beforeProject { project ->\n')[0]
    portal = "    settings.pluginManagement.repositories.gradlePluginPortal {\n" \
             "        name = 'FingMiGradlePluginPortal'\n    }\n"
    required = (
        "final String pluginPortal = 'https://plugins.gradle.org/m2/'" in policy,
        policy.count('.gradlePluginPortal') == 1,
        portal in before,
        'addFirstSources(settings.pluginManagement.repositories)' in before,
        before.find('addFirstSources(settings.pluginManagement.repositories)')
            < before.find(portal),
        'requirePluginPortal(settings.pluginManagement.repositories)' in before,
        'requirePluginPortal(settings.pluginManagement.repositories)' in after,
        'values.size() < 3' in policy,
        'normalize(values[2].url) != normalize(new URI(pluginPortal))' in policy,
        'addFirstSources(settings.dependencyResolutionManagement.repositories)' in before,
        'requireFirstSources(settings.dependencyResolutionManagement.repositories)' in after,
        'includeGroup' not in policy and 'includeModule' not in policy
            and 'exclusiveContent' not in policy and 'useModule(' not in policy,
    )
    if not all(required):
        raise RuntimeError('official plugin portal source contract')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--elf-fixtures', action='store_true')
    args = parser.parse_args()
    entry = runpy.run_path(str(ENTRY))
    install = entry['install_repository_policy']
    abi_check, load_check = entry['verify_elf_abi'], entry['verify_elf_16k']
    inventory = entry['verify_node_native_inventory']
    source = ENTRY.read_text()
    policy = POLICY.read_text()
    # Actual source contract, not a Groovy interpreter or Gradle simulation.
    check('gradle.beforeSettings' in policy and 'gradle.settingsEvaluated' in policy,
          'policy hooks missing')
    check(policy.index("repositories.google") < policy.index("repositories.maven"),
          'Google is not first')
    check('addFirstSources(settings.pluginManagement.repositories)' in policy
          and 'addFirstSources(settings.dependencyResolutionManagement.repositories)' in policy,
          'main/plugin repository policy missing')
    check('useMirror(project.repositories)' in policy
          and 'useMirror(project.buildscript.repositories)' in policy,
          'detached/buildSrc repositories missing')
    check('maven-central.storage-download.googleapis.com/maven2/' in policy
          and "normalize(repository.url) == normalize(new URI(central))" in policy,
          'exact approved mirror policy missing')
    check("!(gradle.gradleVersion in ['9.7.1', '9.1.0'])" in policy,
          'fixed wrapper versions missing')
    check(source.index("install_repository_policy(src, home, env, create=(mode == 'recovery'))")
          < source.index("run(dst, 'help', env=dict(env, FINGMI_GRADLE_OFFLINE='1'))"),
          'policy installed after Gradle use')
    check(source.count("verify_elf_16k(loads,") == 3
          and source.count("verify_elf_abi(header, abi,") == 3,
          'both Node and retained Xray must consume actual guards')
    check('runpy.run_path(str(path))' in source, 'fixed dependency helper changed')
    plugin_portal_contract(policy)
    check(True, 'official portal restored before settings plugin resolution')
    # This shared hook also runs for included builds/buildSrc with no explicit
    # pluginManagement. Keep implementations eligible, not just marker POMs.
    portal_line = 'settings.pluginManagement.repositories.gradlePluginPortal'
    for old, new in (
            (portal_line, 'settings.pluginManagement.repositories.maven'),
            (portal_line, 'settings.dependencyResolutionManagement.repositories.gradlePluginPortal'),
            ("https://plugins.gradle.org/m2/", "https://untrusted.invalid/m2/"),
            ('gradle.beforeSettings { settings ->', 'gradle.projectsLoaded { settings ->'),
            ("name = 'FingMiGradlePluginPortal'", "name = 'FingMiGradlePluginPortal'; content { includeGroup('org.gradle.kotlin.kotlin-dsl') }"),
            ('values.size() < 3', 'values.size() < 2'),
    ):
        check(policy.count(old) == 1, 'portal negative anchor drift')
        rejected(lambda o=old, n=new: plugin_portal_contract(policy.replace(o, n, 1)),
                 'official plugin portal source contract')
    portal_guard = '    requirePluginPortal(settings.pluginManagement.repositories)\n'
    check(policy.count(portal_guard) == 2, 'portal must be checked before/after settings')
    for which in (0, 1):
        chunks = policy.split(portal_guard)
        mutated = (chunks[0] + chunks[1] + portal_guard + chunks[2] if which == 0
                   else chunks[0] + portal_guard + chunks[1] + chunks[2])
        rejected(lambda m=mutated: plugin_portal_contract(m), 'official plugin portal source contract')
    print('PASS_PLUGIN_PORTAL_SOURCE_CONTRACT 8 NEGATIVES_NO_GRADLE')
    with tempfile.TemporaryDirectory(prefix='fingmi-repo-guards-') as tmp:
        root = Path(tmp).resolve()
        src = root / 'src'
        (src / 'migration').mkdir(parents=True)
        fixture_policy = src / 'migration' / POLICY.name
        fixture_policy.write_bytes(POLICY.read_bytes())
        home = root / 'full-gradle-home'
        home.mkdir(mode=0o700)
        env = {'GRADLE_USER_HOME': str(home)}
        with contextlib.redirect_stdout(io.StringIO()):
            install(src, home, env, True)
            install(src, home, env, False)
        target = home / 'init.d/fingmi-repositories.init.gradle'
        check(env['FINGMI_REPOSITORY_POLICY_HOME'] == str(home), 'inheritance marker')
        check(target.read_bytes() == POLICY.read_bytes(), 'installed bytes')
        check(target.stat().st_mode & 0o777 == 0o600, 'private policy permissions')
        check(target.parent.stat().st_mode & 0o777 == 0o700, 'private policy directory')
        rejected(lambda: install(src, home, env, True), 'init collision')
        target.write_text('not the reviewed policy')
        rejected(lambda: install(src, home, env, False), 'installed identity drift')
        target.write_bytes(POLICY.read_bytes())
        extra = home / 'init.d/other.gradle'
        extra.write_text('')
        rejected(lambda: install(src, home, env, False), 'installed identity drift')
        extra.unlink()
        saved = root / 'saved-policy'
        target.rename(saved)
        target.symlink_to(saved)
        rejected(lambda: install(src, home, env, False), 'installed identity drift')
        target.unlink()
        os.link(saved, target)
        rejected(lambda: install(src, home, env, False), 'installed identity drift')
        target.unlink()
        saved.rename(target)
        fixture_policy.write_text(policy + '// drift\n')
        rejected(lambda: install(src, home, env, False), 'source drift')
        fixture_policy.write_bytes(POLICY.read_bytes())
        other = root / 'user-gradle'
        other.mkdir()
        rejected(lambda: install(src, other, {}, True), 'home drift')
        check(not (other / 'init.d').exists(), 'unowned home was written')
        alias = root / 'alias'
        alias.symlink_to(home, target_is_directory=True)
        rejected(lambda: install(src, alias, {}, False), 'home drift')
        expected = [f'jni/{abi}/{lib}' for abi in entry['NODE_SHA']
                    for lib in ('libnode.so', 'libnodebridge.so')]
        inventory(expected + ['classes.jar', 'AndroidManifest.xml'])
        check(True, 'exact native inventory accepted')
        for changed in (expected[:-1], expected + ['jni/arm64-v8a/libextra.so'],
                        expected + ['assets/libextra.so'], expected + ['jni/x86/libnode.so']):
            rejected(lambda c=changed: inventory(c), 'missing/extra Node ABI entries')
        # Demonstrate the old filtered guard accepted an extra SO.
        old_names = expected + ['jni/arm64-v8a/libextra.so']
        old_found = {p for p in old_names if p.startswith('jni/') and p.endswith('.so')
                     and p.rsplit('/', 1)[-1] in ('libnode.so', 'libnodebridge.so')}
        check(old_found == set(expected), 'old inventory reproducer changed')
        good = ['LOAD', '0x0000', '0x0000', '0x0000', '0x100', '0x200', 'R', '0x4000']
        load_check([good], 'fixture LOAD')
        check(True, 'valid LOAD accepted')
        for field, value in ((7, '0x1000'), (7, '0x5000'), (7, '0x0'),
                             (2, '0x1000'), (4, '0x300'), (1, '-0x1'), (7, 'broken')):
            bad = good.copy(); bad[field] = value
            rejected(lambda b=bad: load_check([b], 'fixture LOAD'), 'fixture LOAD')
        rejected(lambda: load_check([], 'fixture LOAD'), 'no LOAD')
        rejected(lambda: load_check([['LOAD']], 'fixture LOAD'), 'malformed LOAD')
        bad = good.copy(); bad[1] = '0x4000'; bad[2] = '0x8000'; bad[-1] = '0x10000'
        check(int(bad[-1], 16) >= 16384
              and int(bad[1], 16) % 16384 == int(bad[2], 16) % 16384,
              'old congruence reproducer changed')
        rejected(lambda: load_check([bad], 'fixture LOAD'), 'fixture LOAD')
        for abi, cls, machine in (('arm64-v8a', 'ELF64', 'AArch64'), ('armeabi-v7a', 'ELF32', 'ARM')):
            header = f"  Class: {cls}\n  Data: 2's complement, little endian\n  Type: DYN (Shared object file)\n  Machine: {machine}\n"
            abi_check(header, abi, 'fixture ABI')
            check(True, 'valid ABI accepted')
            for bad in (header.replace('little endian', 'big endian'), header.replace('DYN', 'EXEC'),
                        header.replace(machine, 'X86-64'), header.replace(cls, 'ELF128')):
                rejected(lambda b=bad: abi_check(b, abi, 'fixture ABI'), 'fixture ABI')
        rejected(lambda: abi_check('', 'x86', 'fixture ABI'), 'unknown ABI')
        if args.elf_fixtures:
            clang, readelf = shutil.which('clang'), shutil.which('readelf')
            check(clang is not None and readelf is not None, 'installed Clang/readelf required')
            fixture = root / 'fixture.c'
            fixture.write_text('int fixture_identity(int x) { return x + 1; }\n')
            for abi, triple in (('arm64-v8a', 'aarch64-linux-android24'),
                                ('armeabi-v7a', 'armv7a-linux-androideabi24')):
                for alignment in (16384, 4096):
                    out = root / f'{abi}-{alignment}.so'
                    command = [clang, '--target=' + triple, '-fuse-ld=lld', '-fPIC', '-nostdlib',
                               '-shared', '-Wl,-z,max-page-size=' + str(alignment), str(fixture), '-o', str(out)]
                    subprocess.run(command, check=True, capture_output=True, timeout=30)
                    header = subprocess.check_output([readelf, '-h', str(out)], text=True)
                    program = subprocess.check_output([readelf, '-lW', str(out)], text=True)
                    loads = [line.split() for line in program.splitlines() if line.lstrip().startswith('LOAD ')]
                    abi_check(header, abi, 'actual fixture ABI')
                    if alignment == 16384:
                        load_check(loads, 'actual fixture LOAD')
                        check(True, 'actual ARM 16KiB ELF accepted')
                    else:
                        rejected(lambda: load_check(loads, 'actual fixture LOAD'), 'actual fixture LOAD')
                    print('ELF_FIXTURE', abi, alignment, out.stat().st_size,
                          hashlib.sha256(out.read_bytes()).hexdigest(),
                          'ACCEPT' if alignment == 16384 else 'REJECT')
    print('PASS_REPOSITORY_NATIVE_GUARDS', checks, 'NO_GRADLE_RESOLUTION_NO_PRODUCT_NATIVE')


if __name__ == '__main__':
    main()
