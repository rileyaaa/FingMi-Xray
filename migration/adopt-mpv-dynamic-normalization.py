#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fixed TV dynamic RMS normalizer: exact source projection, real AAR adoption."""
import os
from pathlib import Path
import runpy

DIR = 'migration/mpv-dynamic-normalization/'
BASE = '96c7f38d8dfd9bec27de5fc8c905af08d11dc806'
RESULT = '60f582a16618926b85e50ac2b43180738ca8195f'
METHOD = '6a079619fe69408a55e296aed04e39a83f3d87a1'
CONTRACT = '005d0f80d8cf470f94607ef6478a44c3cd702b81'
DISC = 'bbb8b9c133be33ce5f810d2251cfc7ab870b4183'
OWNER = 'androidx/media3/mpvplayer/audio/MpvAudioFilter'
SOURCE = 'libraries/mpvplayer/src/main/java/' + OWNER + '.java'
COMMAND = 'libraries/mpvplayer/src/main/java/androidx/media3/mpvplayer/audio/MpvAudioFilterCommand.java'
HOST = 'app/src/main/java/com/fongmi/android/tv/player/effect/audio/MpvAudioEffectFilter.java'
EFFECT = 'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEffect.java'
RECIPE = 'migration/ffmpeg-no-av3a.sh'

def require(ok, message):
    if not ok:
        raise RuntimeError('MPV dynamic normalization: ' + message)

def utilities(src):
    # Reuse the already pinned exact class-family replay implementation.
    import hashlib
    raw = (src / 'migration/adopt-mpv-disc-stream.py').read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == DISC,
            'proof helper drift')
    return runpy.run_path(str(src / 'migration/adopt-mpv-disc-stream.py'))

def preflight(src):
    u = utilities(src)
    method = u['fixed'](src / (DIR + 'method.txt'), METHOD)
    u['fixed'](src / (DIR + 'Contract.java'), CONTRACT)
    host = u['fixed'](src / HOST, 'bdf041d959aaf37b4b7c7eb4b9652ff1075b5445')
    effect = u['fixed'](src / EFFECT, '01501ce3797fde9c3a4b68d3b119862f74c65e09')
    recipe = u['fixed'](src / RECIPE, '17b4c32229095e04c5bb31212b67dee719b08d1b')
    require(b'builder.addDynamicNormalization("loudness", 0.125, 4.0);' in host
            and b'MpvAudioEffectFilter.create(config, channelCount)' in effect,
            'fixed consumer call drift')
    require(b'audio_filters=(acompressor alimiter dynaudnorm equalizer pan silenceremove stereotools volume)' in recipe,
            'fixed filter recipe drift')
    print('PASS_MPV_DYNAMIC_FIXED_HOST_PREFLIGHT', flush=True)
    return u, method

def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    u, method = preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'prior AAR drift')
    root = root.resolve(strict=True)
    source = root / SOURCE
    raw = u['fixed'](source, BASE)
    u['fixed'](root / COMMAND, '228fdcb08af60928837f861616bb9aad4b29fe53')
    require(raw.endswith(b'  }\n}\n') and method.endswith(b'\n'), 'source anchor')
    candidate = raw[:-6] + b'\n' + method + raw[-6:]
    require(u['blob'](candidate) == RESULT, 'projection drift')
    scratch = work / 'mpv-dynamic-normalization-evidence'
    scratch.mkdir()
    original = scratch / 'MpvAudioFilter.java'
    original.write_bytes(raw)
    proof = u['class_proof'](src, scratch)
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    name = 'lib-mpvplayer'
    aar = aars[name]
    before = ops['archive'](aar)
    owners = {OWNER}
    proof['intermediate_family'](root, aar, before[1][0], owners, name + '-dynamic-before')
    source.write_bytes(candidate)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step = producer['run_step']
    script, captures = proof['capture_script'](root, scratch, modules=(name,))
    step('mpv-dynamic-real-aar', command + ['--no-build-cache', '--init-script', script,
         ':' + name + ':assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures, name, root, Path(env['ANDROID_HOME']))
    require(str(source) in config['sources'], 'actual Javac source membership')
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, owners)}
    old, new = family(before[0]), family(after[0])
    for label, files, actual in (('dynamic-old', [original], old), ('dynamic-new', [source], new)):
        replay = proof['source_replay'](label, config, files, before[0], owners, scratch,
                    env, step, work / 'logs', deadline, root, name)
        require(actual == replay, 'exact independent class replay ' + label)
    require(set(old) == set(new), 'class inventory drift')
    changed = {n for n in old if old[n] != new[n]}
    require(changed == {OWNER + '$Builder.class'}, 'unexpected class delta: ' + repr(changed))
    ops['delta'](before[1], after[1], set(), changed)
    proof['intermediate_family'](root, aar, after[1][0], owners, name + '-dynamic-after')
    # Run the same contract on the actual new AAR, not a local substitute.
    jar = scratch / 'actual-classes.jar'
    jar.write_bytes(after[0])
    classes = scratch / 'contract-classes'
    classes.mkdir()
    cp, _ = proof['verified_paths'](config, root, name, Path(env['ANDROID_HOME']), 'dynamic-contract')
    classpath = os.pathsep.join(map(str, [jar, *cp]))
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    jdk = Path(env['JAVA_HOME']) / 'bin'
    step('mpv-dynamic-contract-compile', [jdk / 'javac', '-proc:none', '-sourcepath', '',
         '-classpath', classpath, '-d', classes, src / (DIR + 'Contract.java')],
         scratch, clean, work / 'logs', deadline, 120)
    label = 'mpv-dynamic-contract-run'
    step(label, [jdk / 'java', '-cp', str(classes) + os.pathsep + classpath, 'Contract'],
         scratch, clean, work / 'logs', deadline, 120)
    lines = (work / 'logs' / (label + '.log')).read_text(encoding='utf-8').splitlines()
    require(lines.count('PASS_DYNAMIC_NORMALIZATION_CONTRACT 27') == 1
            and lines.count('dynaudnorm@loudness=targetrms=0.125:maxgain=4.0') == 1,
            'actual AAR contract missing')
    require(source.read_bytes() == candidate, 'source drift after assembly')
    require(all(sha(p) == prior['shas'][n] for n, p in aars.items() if n != name),
            'unrelated AAR drift')
    reviewed = dict(prior['shas'])
    reviewed[name] = sha(aar)
    print('PASS_MPV_DYNAMIC_REAL_AAR_EXACT_DELTA', flush=True)
    return {'shas': reviewed, 'added': set()}
