#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Port ordinary font family/default directories and existing native JSON property reads."""
import hashlib
import json
import runpy
from pathlib import Path

DIR = 'migration/mpv-font-script-data/'
MPV = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
HOST = 'app/src/main/java/com/fongmi/android/tv/player/'
FILES = {
    'MpvFontPreferences.java': '1ce7199cd3f21b30af8d9acbe25a7082e25befe1',
    'MpvScriptData.java': '0e07621ffdfc325fad3c60400237c2e771fbe359',
    'FontScriptContract.java': '05ceeec6da0a6294b45c1d734b453499b6caa9f1',
    'verify-local.py': '4cff79960ee9832a2c565047d65d45994e1bc33c',
    'font-rows.json': '749cf61638b3dec8c7feda1489fe10029edcddf6',
    'player-row.json': '718b91e44d910b3fc2a4dd465f24f1f24d988979',
    'dispatcher-row.json': 'e203fe81b07c244fb286aaed70a15069a00eaed5',
}
ADDED = {P + 'options/MpvFontPreferences.class', P + 'nativebridge/MpvScriptData.class'}


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV font and script data: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'identity ' + str(path))
    return raw


def native_lock(src):
    lock = json.loads(fixed(src / 'migration/native-media-dependencies.json',
                            'cecb71386b1f7a8cc3d64fed99771ce805c3736a'))
    require(lock['producer']['repository'] == 'FongMi/mpv-android'
            and lock['producer']['commit'] == '1bf892e3271e73d8649f2d209027f1fb17515d15'
            and any(r['path'] == 'app/src/main/jni/property.cpp'
                    and r['blob'] == 'f39455b1152d0854a0d72c9aa95c8d4d7d36e0d6'
                    for r in lock['producer']['recipes'])
            and any(r['name'] == 'mpv' and r['repository'] == 'FongMi/mpv'
                    and r['commit'] == 'f964d1495355d5c6626df3de1d3eeb90ddee2aba'
                    for r in lock['dependencies']), 'native serializer source lock')
    return lock


def preflight(src):
    data = {n: fixed(src / (DIR + n), oid) for n, oid in FILES.items()}
    util = fixed(src / (HOST + 'mpv/MpvUtil.java'), '23a5812369a20c978b4cd7015af31c0cbb6a16f1')
    require(b'.setDefaultFontDirectories(defaultFontsDirectory, defaultFontsDirectory)' in util
            and b'File defaultFontsDirectory = ExternalFont.getDirectory();' in util
            and b'AndroidFontConfig.prepare();' in util
            and b'.setFontFamily(font.familyName()).setFontFile(font.subtitleFontFile())' in util
            and b'player.setSubtitleOptions(buildSubtitleOptions(SubtitleSetting.getFont()));' in util,
            'fixed TV font consumers')
    external = fixed(src / (HOST + 'subtitle/ExternalFont.java'), '6d91178353fbf391290c7820992e401fa03d39e7')
    font_config = fixed(src / (HOST + 'subtitle/AndroidFontConfig.java'), '8f682233617540e428c48fa4263a8ef409a145e4')
    require(b'return Path.font();' in external and b'new SubtitleFontFile(file(), faceIndex)' in external
            and b'ExternalFont.getDirectories(null)' in font_config,
            'font face remains a distinct consumer')
    script = fixed(src / (HOST + 'mpv/MpvScriptSession.java'), '99046f37515aa5d159ed93f59f40497fad2d7491')
    scripts = fixed(src / (HOST + 'mpv/MpvScripts.java'), '8da0852b9c2bc610cad7d6a9a2645452439d4713')
    require(b'player.getScriptData(item.statusKey())' in script
            and b'new JSONObject(value)' in script
            and b'player.getInputBindings()' in script and b'new JSONArray(value)' in script
            and b'return "tv-scripts/" + id;' in scripts,
            'fixed TV JSON consumer')
    for name, oid in (
        ('script-button.lua', '971b1457a43216c338392ae6d72db32d8800951d'),
        ('script-startup.lua', 'dd355b152ad225178f6a991d78212b3baa11dc6c'),
        ('command-button.lua', '62c571ceb3568f171c83b68ee4375e9ceaf02d27'),
    ):
        raw = fixed(src / ('app/src/main/assets/mpv/' + name), oid)
        require(b'mp.set_property_native(status, {' in raw, 'fixed Lua node-map producer')
    native_lock(src)
    return data


def specs(src, root, prior, project):
    data = preflight(src)
    extra = json.loads(data['font-rows.json']) + [
        json.loads(data['player-row.json']), json.loads(data['dispatcher-row.json'])]
    fresh = {MPV + P + 'MpvSubtitleOptions.java': 'e7f5186d4a6ac079911c6c17edc508f3f9b5abe4',
             MPV + P + 'options/MpvSubtitleOptionDefaults.java': '149d01a466debad4e41b770f4826bb275c8065b5'}
    require(len(extra) == 5 and {r['path'] for r in extra} == set(fresh) | {
        MPV + P + n for n in ('MpvPlayerConfig.java', 'MpvPlayer.java', 'nativebridge/MpvCommandDispatcher.java')},
        'source scope')
    controller = fixed(root / (MPV + P + 'media/MpvSubtitleController.java'),
                       '0123a8ebc628e0c3005216ea39e9d68803b55840')
    require(b'options.applySubtitle(host::setStringOptionOrProperty, host::setDoubleOptionOrProperty);' in controller
            and b'options.applySubtitle(perFileOptions::add, perFileOptions::add);' in controller
            and b'restoreRemovedStringOptions(nextStringOptions);' in controller,
            'actual subtitle apply/restore path')
    out = []
    matched = False
    for name, prefix, rows, additions, added in prior:
        if name == 'lib-mpvplayer':
            require(prefix == MPV and not matched, 'module identity')
            matched = True
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'prior row inventory')
            client = MPV + P + 'nativebridge/MpvClient.java'
            client_raw = project(root, [merged[client]], {})[root / client]
            require(blob(client_raw) == 'ac2bc660966ef1d6d0ff9dc010c62c015b5f290c'
                    and b'public @Nullable Object getScriptSessionToken()' in client_raw
                    and b'MPVLib.getPropertyString(property)' in client_raw,
                    'real session and native string getter')
            for row in extra:
                path = row['path']
                if path in fresh:
                    require(path not in merged and row['base'] == fresh[path], 'prior layout identity')
                    merged[path] = dict(row)
                else:
                    require(path in merged, 'missing prior projection ' + path)
                    old = merged[path]
                    require(old['result'] == row['base'], 'fixed predecessor ' + path)
                    old['checkpoints'] = list(old.get('checkpoints', [])) + [
                        [len(old['edits']), old['result']]]
                    old['edits'] = old['edits'] + row['edits']
                    old['result'] = row['result']
                raw = project(root, [merged[path]], {})[root / path]
                require(blob(raw) == row['result'], 'fixed result ' + path)
                print('MPV_FONT_SCRIPT_DATA_SOURCE', path, row['base'], row['result'], flush=True)
            rows = list(merged.values())
            additions = dict(additions)
            require(ADDED.isdisjoint(added), 'class collision')
            for relative in ('options/MpvFontPreferences.java', 'nativebridge/MpvScriptData.java'):
                target = MPV + P + relative
                require(target not in additions, 'source collision')
                additions[target] = data[relative.rsplit('/', 1)[1]]
            added = added | ADDED
        out.append((name, prefix, rows, additions, added))
    require(matched, 'MPV module missing')
    return out


def contract(src, env):
    path = src / (DIR + 'verify-local.py')
    fixed(path, FILES['verify-local.py'])
    runpy.run_path(str(path))['verify'](path.parent, env['JAVA_HOME'], env)
