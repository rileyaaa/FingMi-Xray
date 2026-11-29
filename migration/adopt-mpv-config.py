#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Source-backed static MPV config inspector; real AAR adoption remains mandatory."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

BASE = 'migration/mpv-config/'
PACKAGE = 'androidx/media3/mpvplayer/'
TARGET = 'libraries/mpvplayer/src/main/java/' + PACKAGE
SOURCES = {
    'MpvConfigSyntax.java': '55488ce729e6a49a3a5e4166d97fbacda791b4cd',
    'MpvConfigFileInspector.java': '78dc72c5c71934c9e69a396de9d680410bfb23c0',
}
TESTS = {
    'MpvConfigSyntaxTest.java': '065a15c9ea0535b7299acfecd23c8ddb63d2e35b',
    'MpvConfigFileInspectorTest.java': 'd26e3207a0240dd21c768579f99a4726bc649898',
}
ADDED = {PACKAGE + n + '.class' for n in (
    'MpvConfigSyntax', 'MpvConfigSyntax$Entry', 'MpvConfigSyntax$Result',
    'MpvConfigFileInspector', 'MpvConfigFileInspector$Inspection',
    'MpvConfigFileInspector$Located', 'MpvConfigFileInspector$Profile',
    'MpvConfigFileInspector$Traversal',
)}
TEST_CLASSES = {PACKAGE + n[:-5] + '.class' for n in TESTS}
MARKERS = (
    ('MpvConfigSyntaxTest', 'PASS_MPV_CONFIG_LEXICAL_JVM 19 NOT_NATIVE_PROFILE_INCLUDE_OR_HOST_COMPILE'),
    ('MpvConfigFileInspectorTest', 'PASS_MPV_CONFIG_FILE_INSPECTOR_JVM 37 STATIC_ONLY_NOT_NATIVE_OR_HOST_COMPILE'),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV config inspector: ' + why)


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p, 'fixed source missing/linked ' + path)
    raw = p.read_bytes()
    require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid,
            'fixed source identity drift ' + path)
    return p


def source_preflight(src):
    return {name: fixed(src, BASE + name, oid) for name, oid in {**SOURCES, **TESTS}.items()}


def preflight(src):
    source_preflight(src)
    host = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvConfigFile.java',
                 'ac1bb5cfed03ecfadab22671562413997ad5639a').read_text(encoding='utf-8')
    util = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvUtil.java',
                 '23a5812369a20c978b4cd7015af31c0cbb6a16f1').read_text(encoding='utf-8')
    require(all(x in host for x in (
        'new MpvConfigFileInspector(Path.mpv()).readSubtitleFontsDirectory()',
        'new MpvConfigFileInspector(Path.mpv()).getEffectiveOptionNames(content)',
        'configured.contains(option) || configured.contains("no-" + option)',
    )) and 'addConfigDirectory(Path.mpv())' in util and
        'addPreInitStringOption("config-ignore-options", String.join(",", SUBTITLE_LAYOUT_OPTIONS))' in util,
        'fixed TV font/conflict consumer contract drift')
    print('PASS_MPV_CONFIG_FIXED_TV_SOURCE_CONTRACT_NOT_HOST_JAVAC', flush=True)


def test_environment(env):
    result = dict(env, LC_ALL='C.UTF-8')
    for name in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        result.pop(name, None)
    return result


def run_tests(src, scratch, java_home, env, step, jar=None):
    files = source_preflight(src)
    classes = scratch / 'classes'
    classes.mkdir()
    java_home = Path(java_home).resolve()
    javac, java = java_home / 'bin/javac', java_home / 'bin/java'
    require(javac.is_file() and java.is_file(), 'local JDK unavailable')
    clean = test_environment(env)
    command = [javac, '--release', '8', '-encoding', 'UTF-8', '-Xlint:all,-options', '-Werror', '-d', classes]
    expected = ADDED | TEST_CLASSES
    if jar is not None:
        require(jar.is_file() and jar.resolve() == jar, 'actual AAR class jar absent')
        command += ['-classpath', jar]
        expected = TEST_CLASSES
        selected = TESTS
    else:
        selected = {**SOURCES, **TESTS}
    step('mpv-config-jvm-compile', command + [files[name] for name in selected], scratch, clean)
    actual = {p.relative_to(classes).as_posix() for p in classes.rglob('*.class')}
    require(actual == expected, 'local compiler class inventory drift: ' + str(sorted(actual ^ expected)))
    cp = str(classes) if jar is None else str(classes) + os.pathsep + str(jar)
    for test, marker in MARKERS:
        raw = step('mpv-config-' + test, [java, '-ea', '-cp', cp,
                   PACKAGE.replace('/', '.') + test], scratch, clean)
        require(raw.splitlines().count(marker) == 1, 'missing actual test marker ' + test)
    require(source_preflight(src) == files, 'source drift during tests')


def local(src):
    javac = shutil.which('javac')
    require(javac is not None, 'javac absent')
    home = Path(javac).resolve().parent.parent
    def step(label, command, cwd, env):
        p = subprocess.run([str(x) for x in command], cwd=cwd, env=env,
                           text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=60, check=True)
        print(p.stdout, end='', flush=True)
        return p.stdout
    with tempfile.TemporaryDirectory(prefix='mpv-config-local-') as tmp:
        run_tests(src, Path(tmp).resolve(), home, os.environ, step)
    print('PASS_MPV_CONFIG_LOCAL_JDK_NO_GRADLE_NO_NATIVE', flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run prior AAR drift')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    mpv = aars['lib-mpvplayer']
    before = ops['archive'](mpv)
    require(ADDED.isdisjoint(before[1][0]), 'static inspector class collision')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}
    for name, oid in SOURCES.items():
        with (root / TARGET / name).open('xb') as out:
            out.write(fixed(src, BASE + name, oid).read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('mpv-config-real-aar-assemble', command + [':lib-mpvplayer:assembleRelease'],
                         root, env, work / 'logs', deadline, 600)
    outputs = [p for p in (root / 'libraries/mpvplayer').rglob('lib-mpvplayer-release.aar')
               if 'outputs' in p.parts]
    require(outputs == [mpv], 'actual MPV AAR output identity')
    after = ops['archive'](mpv)
    ops['delta'](before[1], after[1], ADDED, set())
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}, 'unrelated AAR drift')
    scratch = work / 'mpv-config-actual-aar-test'
    scratch.mkdir()
    jar = scratch / 'classes.jar'
    jar.write_bytes(after[0])
    with ZipFile(jar) as z:
        require(ADDED <= set(z.namelist()), 'actual inspector classes missing')
    def step(label, cmd, cwd, clean):
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 60)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    shas = {n: sha(p) for n, p in aars.items()}
    run_tests(src, scratch, env['JAVA_HOME'], env, step, jar=jar)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR changed during actual JDK tests')
    for name, oid in SOURCES.items():
        fixed(root, TARGET + name, oid)
    print('PASS_MPV_CONFIG_REAL_AAR_STRICT_DELTA_AND_JDK', len(ADDED), 19, 37,
          'STATIC_ONLY_NOT_NATIVE_OR_HOST_COMPILE', flush=True)
    return {'shas': shas, 'added': ADDED}


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-mpv-config.py --local <candidate-source-root>')
    local(Path(sys.argv[2]).resolve())
