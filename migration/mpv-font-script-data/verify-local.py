#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run actual font and node-routing helpers on Java 8 bytecode; no native execution."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

FILES = {
    'MpvFontPreferences.java': '1ce7199cd3f21b30af8d9acbe25a7082e25befe1',
    'MpvScriptData.java': '0e07621ffdfc325fad3c60400237c2e771fbe359',
    'FontScriptContract.java': '05ceeec6da0a6294b45c1d734b453499b6caa9f1',
}
CASES = (
    ('wrong-sub-dir', 'MpvFontPreferences.java', 'writer.accept("sub-fonts-dir", subtitle)',
     'writer.accept("osd-fonts-dir", subtitle)', 'separate native directory options'),
    ('missing-osd', 'MpvFontPreferences.java', 'if (osd != null) writer.accept("osd-fonts-dir", osd);',
     '// omitted OSD directory', 'separate native directory options'),
    ('relative-path', 'MpvFontPreferences.java', "!directory.isAbsolute() || path.indexOf('\\0') >= 0",
     "path.indexOf('\\0') >= 0", 'relative directory rejected'),
    ('wrong-font-option', 'MpvFontPreferences.java', 'writer.accept("sub-font", family)',
     'writer.accept("sub-font-file", family)', 'real sub-font option only'),
    ('force-default-family', 'MpvFontPreferences.java', 'if (family != null) writer.accept("sub-font", family);',
     'writer.accept("sub-font", family == null ? "sans-serif" : family);', 'unset family omitted for restore'),
    ('wrong-node-path', 'MpvScriptData.java', '"user-data/" + key', 'key', 'exact nested user-data property'),
    ('wrong-root', 'MpvScriptData.java', "return read(\"input-bindings\", '[', ']', session, reader);",
     "return read(\"input-bindings\", '{', '}', session, reader);", 'binding JSON unchanged'),
    ('invalid-key', 'MpvScriptData.java', 'if (!validKey(key)) return null;', '// key validation omitted', 'invalid key rejected'),
    ('fake-empty', 'MpvScriptData.java', 'if (session.get() != owner || value == null) return null;',
     'if (session.get() != owner) return null; if (value == null) return "{}";', 'missing native property'),
    ('stale-owner', 'MpvScriptData.java', 'if (session.get() != owner || value == null) return null;',
     'if (value == null) return null;', 'replaced native owner rejected'),
    ('scalar-as-map', 'MpvScriptData.java', "return trimmed.length() >= 2 && trimmed.charAt(0) == open\n        && trimmed.charAt(trimmed.length() - 1) == close ? value : null;",
     'return value;', 'string node not map'),
)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def verify(folder, java_home, env):
    folder = Path(folder).resolve(strict=True)
    data = {}
    for name, expected in FILES.items():
        p = folder / name
        if not p.is_file() or p.is_symlink() or p.resolve() != p:
            raise RuntimeError('missing fixed source: ' + name)
        raw = p.read_bytes()
        if blob(raw) != expected:
            raise RuntimeError('fixed source identity: ' + name)
        data[name] = raw.decode('utf-8')
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    java = Path(java_home) / 'bin'
    with tempfile.TemporaryDirectory(prefix='mpv-font-script-data-') as tmp:
        p = Path(tmp)
        for name, filename, a, b, label in [('baseline', '', '', '', ''), *CASES]:
            inputs = dict(data)
            if a:
                if inputs[filename].count(a) != 1:
                    raise RuntimeError('mutation anchor: ' + name)
                inputs[filename] = inputs[filename].replace(a, b, 1)
            for filename, source in inputs.items():
                (p / filename).write_text(source, encoding='utf-8')
            classes = p / name
            classes.mkdir()
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options',
                            '-Werror', '-d', classes, *[p / f for f in FILES]],
                           env=clean, check=True, timeout=45)
            result = subprocess.run([java / 'java', '-cp', classes,
                'androidx.media3.mpvplayer.nativebridge.FontScriptContract'],
                env=clean, capture_output=True, text=True, timeout=20)
            if a:
                if result.returncode != 1 or 'AssertionError: ' + label not in result.stderr:
                    raise RuntimeError(name + ' mutation not rejected: ' + result.stdout + result.stderr)
                print('PASS_MPV_FONT_SCRIPT_MUTANT', name, flush=True)
            else:
                if result.returncode != 0 or result.stdout.strip() != 'PASS_MPV_FONT_SCRIPT_DATA 45 LOCAL_JVM_NOT_NATIVE_JSON_OR_RENDERING':
                    raise RuntimeError('baseline: ' + result.stdout + result.stderr)
                actual = {f.relative_to(classes).as_posix() for f in classes.rglob('*.class')}
                expected = {
                    'androidx/media3/mpvplayer/options/MpvFontPreferences.class',
                    'androidx/media3/mpvplayer/nativebridge/MpvScriptData.class',
                    'androidx/media3/mpvplayer/nativebridge/FontScriptContract.class',
                }
                if actual != expected:
                    raise RuntimeError('class inventory: ' + repr(actual ^ expected))
                print(result.stdout.strip(), flush=True)
                print('PASS_MPV_FONT_SCRIPT_JAVA8_CLASS_INVENTORY 2', flush=True)


if __name__ == '__main__':
    verify(Path(__file__).parent, Path(shutil.which('javac')).resolve().parent.parent, os.environ)
