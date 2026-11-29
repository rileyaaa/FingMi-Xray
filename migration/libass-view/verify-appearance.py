#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fixed host appearance publication and actual pure-Java identity/lifecycle contract."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

BASE = 'migration/libass-view/'
PLAN = '2c7781222b1499fe2031c098eeb98aa9e1214520'
PRIOR = 'bc27c866a1fc647919619d1a216cdfa0bf3bfd77'
HOST = 'app/src/main/java/com/fongmi/android/tv/'
SOURCES = {
    BASE + 'SubtitleAppearance.java': '0345b020970076fc6ed1118387c2ef9b9f35f377',
    BASE + 'SubtitleAppearanceContract.java': 'd420a9b87f36af09dc5debfe0b401eeec02ca830',
    BASE + 'SubtitleViewEpoch.java': 'f8a2fee11ffef320bc9cdd48574552ab3452806f',
    'migration/host-ui/SubtitleFontFile.java': '493dd04ae5d2b51feae60c75489b5173f33213aa',
}
PROBE = '5b86e28748e89904e95eb0ecb19772698d0a4356'
MARKER = 'PASS_LIBASS_APPEARANCE_CONTRACT 43'
CLASS = 'androidx.media3.ui.libass.SubtitleAppearanceContract'
MUTANTS = (
    ('drop_unresolved_request', 'boolean selected = requested || family != null || face != null;',
     'boolean selected = family != null || face != null;', 5),
    ('family_only', '&& Objects.equals(face, other.face) && Objects.equals(family, other.family);',
     '&& Objects.equals(family, other.family);', 15),
    ('reuse_equal_request', 'return this == submitted;', 'return sameFontRequest(submitted);', 19),
    ('ignore_forced_style', 'available, canvas, forcedStyle, fontState != NO_FONT',
     'available, canvas, false, fontState != NO_FONT', 32),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('libass appearance: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed source ' + path)
    return p


def sources(src):
    return {Path(p).name: fixed(src, p, oid) for p, oid in SOURCES.items()}


def host_writes(src, root, route):
    sources(src)
    fixed(src, BASE + 'system-font-style-probe.py', PROBE)
    prior = json.loads(fixed(src, BASE + 'view-port.json', PRIOR).read_bytes())
    plan = json.loads(fixed(src, BASE + 'appearance-port.json', PLAN).read_bytes())
    require(plan['schema'] == 1 and plan['tv'] == 'd3a0b84b24cf6628d72a4dbc2be453875b005536'
            and plan['prior_view_plan'] == PRIOR and len(plan['host']) == 2
            and {r['path'] for r in plan['host']} == {
                HOST + 'player/exo/ExoSubtitleController.java', HOST + 'setting/SubtitleSetting.java'},
            'exact host scope')
    font = fixed(root, HOST + 'player/subtitle/ExternalFont.java',
                 '6d91178353fbf391290c7820992e401fa03d39e7').read_text(encoding='utf-8')
    require(all(s in font for s in ('new Typeface.Builder(file).setTtcIndex(faceIndex).build()',
            'new SubtitleFontFile(file(), faceIndex)', 'long revision', 'MAX_FILE_BYTES = 32L * 1024 * 1024')),
            'fixed font resolver contract')
    writes = route['project'](root, prior['host'])
    for row in plan['host']:
        p = root / row['path']
        raw = writes[p] if p in writes else fixed(root, row['path'], row['base']).read_bytes()
        require(blob(raw) == row['base'], 'post-view base ' + row['path'])
        text = raw.decode('utf-8')
        for old, new in row['edits']:
            require(old and text.count(old) == 1, 'host appearance anchor ' + row['path'])
            text = text.replace(old, new, 1)
        output = text.encode('utf-8')
        require(blob(output) == row['result'], 'host appearance result ' + row['path'])
        if p.name == 'SubtitleSetting.java':
            # The pre-existing non-Exo consumer is not changed.
            old = raw.decode('utf-8')
            original = old[old.index('    public static void applyStyle('):old.index('    public static void resetAdjust() {')]
            require(original in text, 'legacy ordinary style path changed')
        writes[p] = output
    return writes


def command(home, dest):
    return [Path(home) / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
            '-Xlint:all,-options', '-Werror', '-d', dest]


def clean_env(env):
    result = dict(env, LC_ALL='C.UTF-8')
    for key in ('CLASSPATH', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'):
        result.pop(key, None)
    return result


def run_local(src, scratch, java_home, env, step, jars=()):
    files = sources(src)
    classes = scratch / 'appearance-classes'
    classes.mkdir()
    clean = clean_env(env)
    cmd = command(java_home, classes)
    if jars:
        cmd += ['-cp', os.pathsep.join(map(str, jars))]
    else:
        cmd += [files[n] for n in ('SubtitleFontFile.java', 'SubtitleViewEpoch.java', 'SubtitleAppearance.java')]
    step('libass-appearance-javac', cmd + [files['SubtitleAppearanceContract.java']], scratch, clean)
    cp = os.pathsep.join(map(str, (classes, *jars)))
    raw = step('libass-appearance-jvm', [Path(java_home) / 'bin/java', '-ea', '-cp', cp, CLASS], scratch, clean)
    require(raw.splitlines().count(MARKER) == 1, 'actual appearance contract result')


def local(src):
    files = sources(src)
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    home = Path(javac).resolve().parent.parent
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='libass-appearance-contract-') as temp:
        scratch = Path(temp).resolve()
        run_local(src, scratch, home, os.environ, step)
        original = files['SubtitleAppearance.java'].read_text(encoding='utf-8')
        for name, old, new, failed_check in MUTANTS:
            require(original.count(old) == 1, 'mutant anchor ' + name)
            folder = scratch / name
            folder.mkdir()
            mutant = folder / 'SubtitleAppearance.java'
            mutant.write_text(original.replace(old, new, 1), encoding='utf-8')
            dest = folder / 'classes'
            dest.mkdir()
            clean = clean_env(os.environ)
            step(name + '-javac', command(home, dest) + [files['SubtitleFontFile.java'],
                files['SubtitleViewEpoch.java'], mutant, files['SubtitleAppearanceContract.java']], folder, clean)
            result = subprocess.run([str(home / 'bin/java'), '-ea', '-cp', str(dest), CLASS], cwd=folder,
                                    env=clean, text=True, capture_output=True, timeout=60)
            expected = 'java.lang.AssertionError: appearance check ' + str(failed_check)
            require(result.returncode == 1 and result.stderr.splitlines()
                    and result.stderr.splitlines()[0].endswith(expected) and MARKER not in result.stdout,
                    'mutant not rejected for intended reason ' + name)
            print('PASS_APPEARANCE_REJECTED_MUTANT', name, result.returncode, expected, flush=True)
    print('PASS_LIBASS_APPEARANCE_NEGATIVE_CONTROLS', len(MUTANTS), flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: verify-appearance.py --local <source-root>')
    local(Path(sys.argv[2]).resolve())
