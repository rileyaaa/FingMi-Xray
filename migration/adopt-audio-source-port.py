#!/usr/bin/env python3
"""Adopt the proven two audio APIs in a same-run full host candidate only.

Rebuild actual producer modules, never transplant a historical AAR or modify
the host, native payload, frozen workflow, signing, or distribution boundary.
"""
import hashlib
import os
from pathlib import Path
import runpy
import urllib.request
from io import BytesIO
from zipfile import ZipFile

VERIFY_BLOB = '33de3bf4d85802aeeb15539c2cc3402016e39e6c'
COMMON_BEFORE = 'f835fd9dca0dd562e56430dc0861b468888dbb85301cff314753f1dcdd1fc186'
COMMON_PROVEN = '54a6b7fa3208acbd6ffd13c6c5783731f893567735e644657273392a45bf1710'
GUAVA = '2c3e41d1b380f2044d257947a3aa82dabf3ae4b978622745254aa18b6cf89ab0'
TV_LICENSE = 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
COMMON_CLASSES = frozenset({
    'androidx/media3/common/audio/AudioChannelMix.class',
    'androidx/media3/common/audio/AudioChannelMode.class',
})
LEGACY_CLASS = 'androidx/media3/mpvplayer/audio/AudioChannelMix.class'
HOST_INPUTS = {
    'app/src/main/java/com/fongmi/android/tv/setting/AudioSetting.java':
        'abfa35a88fdd40f00454fea8abfdad5daba7635c',
    'app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioEffectConfig.java':
        'fe304d22b3b1a4c22b80c8d846259603d030af5d',
    'app/src/main/java/com/fongmi/android/tv/player/effect/audio/MpvAudioEffectFilter.java':
        'bdf041d959aaf37b4b7c7eb4b9652ff1075b5445',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('audio adoption: ' + why)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fixed(path, oid):
    require(path.is_file() and path.resolve() == path, 'missing or linked input ' + path.name)
    data = path.read_bytes()
    require(blob(data) == oid, 'fixed blob drift ' + path.name)
    return data


def preflight(src):
    fixed(src / 'migration/verify-audio-source-port.py', VERIFY_BLOB)
    fixed(src / 'LICENSE.md', TV_LICENSE)
    for name, oid in HOST_INPUTS.items():
        fixed(src / name, oid)
    # Exact test of the class/payload delta checker, including rejection of
    # unexpected replacements, missing changes and native/payload mutations.
    before = ({'a': 'a', 'legacy': 'old'}, {'manifest': 'm'}, {'jni/lib.so': 'n'})
    after = ({'a': 'a', 'legacy': 'new', 'added': 'x'}, {'manifest': 'm'}, {'jni/lib.so': 'n'})
    delta(before, after, {'added'}, {'legacy'})
    mutants = [
        ({'a': 'bad', 'legacy': 'new', 'added': 'x'}, after[1], after[2]),
        ({'a': 'a', 'legacy': 'old', 'added': 'x'}, after[1], after[2]),
        ({'a': 'a', 'legacy': 'new'}, after[1], after[2]),
        ({'a': 'a', 'legacy': 'new', 'added': 'x', 'extra': 'x'}, after[1], after[2]),
        (after[0], {'manifest': 'other'}, after[2]),
        (after[0], after[1], {'jni/lib.so': 'other'}),
        (after[0], after[1], {}),
    ]
    for mutant in mutants:
        try:
            delta(before, mutant, {'added'}, {'legacy'})
        except RuntimeError:
            continue
        raise RuntimeError('audio delta mutant accepted')
    print('PASS_AUDIO_ADOPTION_PREFLIGHT', 1 + len(mutants), 'fixed host consumers', flush=True)


def archive(path):
    def inventory(z, excluded=()):
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'invalid ZIP ' + path.name)
        return {name: hashlib.sha256(z.read(name)).hexdigest()
                for name in names if name not in excluded}
    with ZipFile(path) as z:
        require([n for n in z.namelist() if n.endswith('.jar')] == ['classes.jar'],
                'AAR jar closure ' + path.name)
        payload = inventory(z, ('classes.jar',))
        jar = z.read('classes.jar')
    with ZipFile(BytesIO(jar)) as z:
        entries = inventory(z)
    classes = {n: v for n, v in entries.items() if n.endswith('.class')}
    require(classes, 'empty AAR class archive ' + path.name)
    return jar, (classes, {n: v for n, v in entries.items() if n not in classes}, payload)


def delta(before, after, added, replaced):
    old, old_meta, old_payload = before
    new, new_meta, new_payload = after
    require(set(old).isdisjoint(added) and set(new) == set(old) | set(added)
            and set(replaced) <= set(old), 'class inventory delta')
    require({name for name in old if old[name] != new[name]} == set(replaced),
            'unexpected class byte delta')
    require(new_meta == old_meta and new_payload == old_payload,
            'non-class or native payload delta')


def adopt(src, root, work, aars, seen, env, deadline, media, producer):
    preflight(src)
    oracle = runpy.run_path(str(src / 'migration/verify-audio-source-port.py'))
    require(len(aars) == 18 and COMMON_CLASSES.isdisjoint(seen) and LEGACY_CLASS in seen,
            'unexpected baseline full classpath')
    common, mpv = aars['lib-common'], aars['lib-mpvplayer']
    require(sha(common) == COMMON_BEFORE, 'same-source common baseline drift')
    old_common_jar, old_common = archive(common)
    old_mpv_jar, old_mpv = archive(mpv)
    require(COMMON_CLASSES.isdisjoint(old_common[0]) and LEGACY_CLASS in old_mpv[0],
            'wrong owner of audio baseline classes')
    others = {name: sha(path) for name, path in aars.items()
              if name not in ('lib-common', 'lib-mpvplayer')}
    legacy_path = root / oracle['MIX_PATH']
    mix = fixed(legacy_path, oracle['MIX_BASE']).decode('utf-8')
    url = 'https://raw.githubusercontent.com/FongMi/TV/' + oracle['TV'] + '/' + oracle['MODE_PATH']
    with urllib.request.build_opener(media['NoRedirect']()).open(
        urllib.request.Request(url, headers={'User-Agent': 'FingMi-pinned-source-build'}),
        timeout=30) as response:
        require(response.geturl() == url, 'TV source endpoint drift')
        raw = response.read(1462)
    require(len(raw) == 1461 and blob(raw) == oracle['MODE_BASE'], 'TV mode source drift')
    mode = raw.decode('utf-8')
    mix_port = oracle['exact'](mix, oracle['OLD_MIX'], oracle['COMMON'])
    mode_port = oracle['mode_port'](mode)
    delegate = oracle['DELEGATE']
    require(blob(mix_port.encode()) == oracle['MIX_PORT']
            and blob(mode_port.encode()) == oracle['MODE_PORT']
            and blob(delegate.encode()) == '05530134aa45fa6312b2ef1770429275c2ecc46b',
            'reviewed source port drift')
    # Preserve the separate original GPL license alongside the scratch source
    # (not an assertion that this mixed-source candidate may be distributed).
    with (root / 'LICENSE-TV-GPL-3.0.md').open('xb') as out:
        out.write(fixed(src / 'LICENSE.md', TV_LICENSE))
    target = root / 'libraries/common/src/main/java/androidx/media3/common/audio'
    for name, data in (('AudioChannelMix.java', mix_port), ('AudioChannelMode.java', mode_port)):
        with (target / name).open('xb') as out:
            out.write(data.encode('utf-8'))
    legacy_path.write_bytes(delegate.encode('utf-8'))
    command = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache',
               '--console=plain', '--max-workers=2',
               '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
               '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        command.append('--offline')
    producer['run_step']('full-audio-adoption-gradle',
                         command + [':lib-common:assembleRelease', ':lib-mpvplayer:assembleRelease'],
                         root, env, work / 'logs', deadline, 600)
    # Use actual same-run rebuilt AARs at the same paths. Neither the host
    # nor the prior verified unsigned MPV runtime receives foreign native bytes.
    require(sha(common) == COMMON_PROVEN, 'proven common candidate byte drift')
    common_jar, new_common = archive(common)
    mpv_jar, new_mpv = archive(mpv)
    delta(old_common, new_common, COMMON_CLASSES, set())
    delta(old_mpv, new_mpv, set(), {LEGACY_CLASS})
    require(all(sha(aars[name]) == old for name, old in others.items()),
            'unrelated full AAR bytes changed')
    audit = work / 'adopted-audio-oracle'
    audit.mkdir()
    for name, data in (('old-mpv.jar', old_mpv_jar), ('common.jar', common_jar), ('mpv.jar', mpv_jar)):
        (audit / name).write_bytes(data)
    # Public JVM descriptors of the replaced legacy class must stay identical.
    clazz = LEGACY_CLASS[:-6].replace('/', '.')
    def api(jar):
        return producer['output'](['javap', '-classpath', jar, '-public', '-s', clazz], audit, env)
    require(api(audit / 'old-mpv.jar') == api(audit / 'mpv.jar'), 'legacy public API drift')
    cache = Path(env.get('GRADLE_USER_HOME', str(Path.home() / '.gradle')))
    guava = list((cache / 'caches/modules-2/files-2.1/com.google.guava/guava/33.3.1-android')
                 .glob('*/guava-33.3.1-android.jar'))
    require(len(guava) == 1 and sha(guava[0]) == GUAVA, 'actual proven Guava drift')
    cp = os.pathsep.join(map(str, (audit / 'common.jar', audit / 'mpv.jar', guava[0])))
    files = []
    for folder, name, data in (
        ('oracle', 'AudioChannelMix.java',
         oracle['exact'](mix, oracle['OLD_MIX'], 'package fingmi.audit.original;')),
        ('mode', 'AudioChannelMode.java', mode),
        ('test', 'AudioPortAudit.java', oracle['AUDIT']),
    ):
        path = audit / folder / name
        path.parent.mkdir()
        path.write_bytes(data.encode('utf-8'))
        files.append(path)
    classes = audit / 'classes'
    classes.mkdir()
    producer['run_step']('full-audio-adoption-javac',
                         ['javac', '--release', '21', '-cp', cp, '-d', classes, *files],
                         audit, env, work / 'logs', deadline, 60)
    # No compiled test delegate: this loads the actual rebuilt MPV AAR class.
    producer['run_step']('full-audio-adoption-oracle',
                         ['java', '-cp', str(classes) + os.pathsep + cp, 'AudioPortAudit'],
                         audit, env, work / 'logs', deadline, 60)
    log = work / 'logs/full-audio-adoption-oracle.log'
    require(log.read_text(encoding='utf-8').splitlines() ==
            ['PASS_AUDIO_PORT_ORACLE_AND_LEGACY_DELEGATE 1118'], 'actual oracle result drift')
    seen.update(COMMON_CLASSES)
    print('PASS_FULL_AUDIO_SOURCE_ADOPTION', 'lib-common', sha(common),
          'lib-mpvplayer', sha(mpv), '1118 comparisons; exact 2 added and 1 delegate; '
          'other classes, native payload and 16 AARs unchanged; no install/distribution', flush=True)
