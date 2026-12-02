# SPDX-License-Identifier: GPL-3.0-only
"""Exact ordinary stream and startup ownership projection, in the real MPV AAR lane."""
import hashlib
import json

DIR = 'migration/mpv-startup-io/'
PREFIX = 'libraries/mpvplayer/src/main/java/'
PACKAGE = 'androidx/media3/mpvplayer/media/'
HOST = 'app/src/main/java/com/fongmi/android/tv/player/mpv/'
FILES = {
    'native-rows.json': '863907f76ce101719e316b4e1e29e7502d8f8677',
    'java-host-rows.json': '015f6942cff28c4a080f3d0a1ec54bb4f5300478',
    'MpvStreamRegistration.java': '51f80c01f8e9f6692e1186ad2c6a6b47a9e1bf86',
    'MpvProgressiveStream.java': '48e26f1b2604f49ef0308fd889f9c772fa8f13f7',
}
ADDED = {PACKAGE + 'MpvStreamRegistration.class',
         PACKAGE + 'MpvProgressiveStream.class',
         PACKAGE + 'MpvProgressiveStream$Cursor.class',
         PACKAGE + 'MpvStreamRegistration$CancellableSource.class'}


def require(ok, reason):
    if not ok:
        raise RuntimeError('MPV startup/ordinary transport: ' + reason)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def read(path):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'non-owned input ' + str(path))
    return path.read_bytes()


def fixed(path, oid):
    raw = read(path)
    require(blob(raw) == oid, 'fixed identity ' + str(path))
    return raw


def inputs(src):
    data = {name: fixed(src / (DIR + name), oid) for name, oid in FILES.items()}
    native = json.loads(data['native-rows.json'])
    hostjava = json.loads(data['java-host-rows.json'])
    require(set(native['native']) == {'options/options.h', 'options/options.c',
                                     'player/core.h', 'player/scripting.c', 'player/command.c'}
            and set(native['jni']) == {'app/src/main/jni/stream.cpp'},
            'native scope')
    require(set(hostjava['java']) == {PREFIX + 'androidx/media3/mpvplayer/' + p for p in (
        'MpvPlayerConfig.java', 'MpvPlayer.java', 'nativebridge/MpvClient.java',
        'nativebridge/MpvNativeLifecycle.java',
        'nativebridge/MpvCommandDispatcher.java', 'media/MpvMediaLoader.java',
        'media/MpvDiscStream.java')} and set(hostjava['addedClasses']) == ADDED,
        'Java scope')
    require(set(hostjava['hosts']) == {HOST + p for p in (
        'MpvScripts.java', 'MpvScriptSession.java', 'MpvPlayerEngine.java', 'MpvUtil.java')}, 'host scope')
    return data, native, hostjava


def edit(raw, row, path):
    for old, new in row['edits']:
        old, new = old.encode('utf-8'), new.encode('utf-8')
        require(old and raw.count(old) == 1, 'unique anchor ' + path + ': ' + repr(old[:80]))
        raw = raw.replace(old, new, 1)
    return raw


def preflight(src):
    _, _, h = inputs(src)
    for path, row in h['hosts'].items():
        if path.endswith('/MpvScriptSession.java'):
            raw = fixed(src / path, '99046f37515aa5d159ed93f59f40497fad2d7491')
            prior = json.loads(fixed(src / 'migration/mpv-script-owner/host-row.json',
                                     '849f1ca3b74773a2e3cf3da34fdf78d0bb93fcbd'))
            raw = edit(raw, prior, path)
            require(blob(raw) == row['base'], 'script owner predecessor')
        else:
            raw = fixed(src / path, row['base'])
        require(edit(raw, row, path) != raw, 'unchanged host source ' + path)
    # The host factory continues to own the existing OkHttp and Exo cache.
    util = fixed(src / (HOST + 'MpvUtil.java'), '23a5812369a20c978b4cd7015af31c0cbb6a16f1')
    require(b'.setDataSourceFactory(createDataSourceFactory())' in util
            and b'new OkHttpDataSource.Factory(OkHttp.player())' in util
            and b'.setCacheWriteDataSinkFactory(null)' in util,
            'original ordinary source provider')
    print('PASS_MPV_STARTUP_IO_FIXED_HOST_PREFLIGHT', flush=True)


def project_native(src, root, group):
    _, n, _ = inputs(src)
    changes = {}
    for name, row in n[group].items():
        p = root / name
        raw = fixed(p, row['base'])
        revised = edit(raw, row, name)
        require(revised != raw, 'unchanged native input ' + name)
        changes[p] = revised
    for p, raw in changes.items():
        p.write_bytes(raw)
        require(p.read_bytes() == raw, 'native projection readback')
        print('MPV_STARTUP_IO_NATIVE_SOURCE', str(p.relative_to(root)), blob(raw), flush=True)
    return changes


def extend_specs(src, root, specs, project):
    data, _, h = inputs(src)
    result = []
    for name, prefix, rows, additions, added in specs:
        if name == 'lib-mpvplayer':
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'prior row inventory')
            for path, row in h['java'].items():
                if path in merged:
                    old = merged[path]
                    require(old['result'] == row['base'], 'predecessor ' + path)
                    raw = project(root, [old], {})[root / path]
                    old['checkpoints'] = list(old.get('checkpoints', [])) + [
                        [len(old['edits']), old['result']]]
                    old['edits'] = old['edits'] + row['edits']
                else:
                    require(path.endswith(('/MpvMediaLoader.java', '/MpvDiscStream.java', '/MpvNativeLifecycle.java')),
                            'unexpected fresh owner ' + path)
                    raw = fixed(root / path, row['base'])
                    old = dict(row, path=path)
                    merged[path] = old
                require(blob(raw) == row['base'], 'complete prior source ' + path)
                revised = edit(raw, row, path)
                old['result'] = blob(revised)
                require(revised != raw and project(root, [old], {})[root / path] == revised,
                        'exact complete replay ' + path)
                print('MPV_STARTUP_IO_JAVA_SOURCE', path, row['base'], old['result'], flush=True)
            rows = list(merged.values())
            additions = dict(additions)
            for name_in in ('MpvStreamRegistration.java', 'MpvProgressiveStream.java'):
                target = PREFIX + PACKAGE + name_in
                require(target not in additions, 'new source collision')
                additions[target] = data[name_in]
            require(ADDED.isdisjoint(added), 'new class collision')
            added = added | ADDED
        result.append((name, prefix, rows, additions, added))
    return result


def apply_host(src, root):
    preflight(src)
    _, _, h = inputs(src)
    changes = {}
    for name, row in h['hosts'].items():
        p = root / name
        raw = read(p)
        if name.endswith('/MpvScriptSession.java'):
            require(blob(raw) in (row['base'], '99046f37515aa5d159ed93f59f40497fad2d7491'),
                    'late startup host identity')
        elif name.endswith('/MpvScripts.java'):
            require(blob(raw) == row['base'], 'late wrapper host identity')
        # MpvPlayerEngine already has the separately verified ordinary output,
        # media routing and motion changes. Alter exactly its owned load call.
        revised = edit(raw, row, name)
        require(revised != raw, 'unchanged host source ' + name)
        changes[p] = revised
    for p, raw in changes.items():
        p.write_bytes(raw)
        require(p.read_bytes() == raw, 'late host readback')
        print('MPV_STARTUP_IO_HOST_SOURCE', str(p.relative_to(root)), blob(raw), flush=True)
    print('PASS_MPV_STARTUP_IO_HOST_PROJECTION', flush=True)
