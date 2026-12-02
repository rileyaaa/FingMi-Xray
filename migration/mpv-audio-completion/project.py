#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Actual MPV audio effect command receipt coordination; no new native ABI."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

DIR = 'migration/mpv-audio-completion/'
MPV = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
FILES = {
    'MpvAudioFilterCompletion.java': '7a364cc61bd74349af192b28d8945d78cca7e0f1',
    'MpvAudioFilterCompletionContract.java': 'e91556dad3d8010e1176575d022c41838165ffcf',
    'client-row.json': 'd99381f4aeb5800fb8b793776103ffdfebe2cb30',
    'dispatcher-row.json': '9c894680d989f525ee1098d64087f42d67a7d35e',
    'player-row.json': 'a508eac6ce94c5c549d2ef0f1b4cb05da50910f4',
    'effect-row.json': 'ed72ab2f070ed544a61c2d157f38a222a69f520c',
}
ADDED = {P + 'nativebridge/MpvAudioFilterCompletion' + suffix + '.class'
         for suffix in ('', '$Owner', '$Graph', '$Queue', '$Listener', '$Transaction')}


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV audio filter completion: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'identity ' + str(path))
    return raw


def preflight(src):
    data = {name: fixed(src / (DIR + name), oid) for name, oid in FILES.items()}
    host = fixed(src / 'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEffect.java',
                 '01501ce3797fde9c3a4b68d3b119862f74c65e09')
    require(b'player.setAudioFilterListener(this::onAudioFilterApplied);' in host
            and b'private void onAudioFilterApplied(boolean success)' in host
            and b'audioEffectFailed = !success;' in host
            and b'if (!player.setAudioFilter(MpvAudioFilter.EMPTY)) audioEffectFailed = true;' in host,
            'fixed TV listener and admission contract')
    return data


def specs(src, root, prior, project):
    data = preflight(src)
    names = ('client-row.json', 'dispatcher-row.json', 'player-row.json', 'effect-row.json')
    extra = [json.loads(data[n]) for n in names]
    effect = MPV + P + 'core/MpvEffectController.java'
    require({r['path'] for r in extra} == {MPV + P + n for n in (
        'nativebridge/MpvClient.java', 'nativebridge/MpvCommandDispatcher.java',
        'MpvPlayer.java', 'core/MpvEffectController.java')} and len(extra) == 4, 'source scope')
    out = []
    matched = False
    for name, prefix, rows, additions, added in prior:
        if name == 'lib-mpvplayer':
            require(prefix == MPV and not matched, 'module identity')
            matched = True
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'prior row inventory')
            for row in extra:
                path = row['path']
                if path == effect:
                    require(path not in merged and row['base'] == 'b66bf75c2703a5027c7de6cff237eadebd75c58a',
                            'fixed effect source baseline')
                    merged[path] = dict(row)
                else:
                    require(path in merged, 'missing prior projection ' + path)
                    old = merged[path]
                    require(old['result'] == row['base'], 'fixed predecessor ' + path)
                    old['checkpoints'] = list(old.get('checkpoints', [])) + [
                        [len(old['edits']), old['result']]]
                    old['edits'] = old['edits'] + row['edits']
                    old['result'] = row['result']
                result = project(root, [merged[path]], {})[root / path]
                require(blob(result) == row['result'], 'fixed result ' + path)
                print('MPV_AUDIO_COMPLETION_SOURCE', path, row['base'], row['result'], flush=True)
            rows = list(merged.values())
            target = MPV + P + 'nativebridge/MpvAudioFilterCompletion.java'
            additions = dict(additions)
            require(target not in additions and ADDED.isdisjoint(added), 'addition collision')
            additions[target] = data['MpvAudioFilterCompletion.java']
            added = added | ADDED
        out.append((name, prefix, rows, additions, added))
    require(matched, 'MPV module missing')
    return out


def contract(src, env):
    # This JVM-only production-helper regression has no dependency on a private AAR,
    # Android, Gradle, libmpv, or an installed SDK. The real AAR proof runs separately.
    names = ('MpvAudioFilterCompletion.java', 'MpvAudioFilterCompletionContract.java')
    data = {name: fixed(src / (DIR + name), FILES[name]) for name in names}
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    java = Path(env['JAVA_HOME']) / 'bin'
    cases = (
        ('baseline', '', '', ''),
        ('enqueue-success', 'if (!accepted) reply(transaction, index, false);',
         'reply(transaction, index, accepted);', 'queue not completion'),
        ('partial-success', '    } else {\n      submit(transaction);',
         '    } else {\n      notifyListener(true);\n      submit(transaction);', 'partial success not applied'),
        ('keep-confirmed', '      // A failed command can follow earlier successful steps. No complete graph is known.\n      confirmed = null;',
         '      // A failed command can follow earlier successful steps. No complete graph is known.', 'partial failure rebuild'),
        ('missing-owner', 'if (!Objects.equals(transaction.owner, currentOwner.get())) {',
         'if (false) {', 'stale file receipt ignored'),
        ('missing-session', 'return session == other.session && request == other.request && entry == other.entry;',
         'return request == other.request && entry == other.entry;', 'new session same numeric IDs stale'),
        ('duplicate-step', ' || transaction.index != index', '', 'duplicate step receipt ignored'),
        ('superseded', '} else if (!latest) {', '} else if (false) {', 'replace partially changed graph'),
        ('release', '    released = true;\n    listener = null;\n    reset();',
         '    // release omitted', 'release discards pending'),
    )
    with tempfile.TemporaryDirectory(prefix='mpv-audio-completion-') as tmp:
        p = Path(tmp)
        test = p / names[1]
        test.write_bytes(data[test.name])
        for name, a, b, label in cases:
            raw = data[names[0]].decode()
            if a:
                require(raw.count(a) == 1, 'mutation anchor ' + name)
                raw = raw.replace(a, b, 1)
            source = p / names[0]
            source.write_text(raw, encoding='utf-8')
            classes = p / name
            classes.mkdir()
            subprocess.run([java / 'javac', '--release', '8', '-Xlint:all,-options',
                            '-Werror', '-d', classes, source, test],
                           env=clean, check=True, timeout=45)
            result = subprocess.run([java / 'java', '-cp', classes,
                'androidx.media3.mpvplayer.nativebridge.MpvAudioFilterCompletionContract'],
                env=clean, capture_output=True, text=True, timeout=20)
            if a:
                require(result.returncode == 1 and 'AssertionError: ' + label in result.stderr,
                        'mutant not rejected ' + name)
                print('PASS_MPV_AUDIO_FILTER_MUTANT', name, flush=True)
            else:
                require(result.returncode == 0 and result.stdout.strip() ==
                        'PASS_MPV_AUDIO_FILTER_COMPLETION 99 LOCAL_JVM_NOT_NATIVE_AUDIO', 'completion contract')
                actual = {f.relative_to(classes).as_posix() for f in classes.rglob('*.class')
                          if f.name == 'MpvAudioFilterCompletion.class'
                          or f.name.startswith('MpvAudioFilterCompletion$')}
                require(actual == ADDED, 'exact Java 8 production class inventory')
                print(result.stdout.strip(), flush=True)
                print('PASS_MPV_AUDIO_FILTER_JAVA8_CLASS_INVENTORY', len(actual), flush=True)
