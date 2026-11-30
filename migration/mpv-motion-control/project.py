#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pinned owner-bound Motion source projection; build and device gates stay separate."""
import hashlib
import json
import runpy

DIR = 'migration/mpv-motion-control/'
MPV = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
FILES = {
    "native-rows.json": "dcfd20e4494cb02e458c731824a60ccc5ee24233",
    "client-row.json": "b04e3587c5a12446fa40a067f57e155a4fcd3549",
    "player-row.json": "bb171c13eae5993b9e0856df387ebe72d881d034",
    "option-rows.json": "8ef1c1e8085de1b74aa93253243b1df13628a0e7",
    "host-row.json": "60e0487650176fff2728a1e5abfe6672028bb36b",
    "motion-control.h": "2f063f073cf953a92c53ba5a86bc1816b2726758",
    "MotionNativeContract.c": "2e78f95811e124177a7d2d25859392bd6b68a12f",
    "MpvMotionControl.java": "b42f9b2db3509ce51ea65be0f11a60143d98ca8e",
    "MotionControlContract.java": "49025351d4d5fd50573b845864cad272aa88f292",
    "verify-local.py": "3f38bac9ad6510fef2084f7db9761242f91d7c1d"
}
ADDED = {P + 'nativebridge/MpvMotionControl' + suffix + '.class'
         for suffix in ('', '$Settings', '$State', '$Ticket')}
ADDED.add(P + 'nativebridge/MpvClient$MotionChange.class')


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV Motion: ' + why)


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'path ' + str(path))
    raw = path.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == oid,
            'identity ' + str(path))
    return raw


def preflight(src):
    return {name: fixed(src / (DIR + name), oid) for name, oid in FILES.items()}


def specs(src, prior):
    data = preflight(src)
    extra = [json.loads(data['client-row.json']), json.loads(data['player-row.json'])]
    extra += json.loads(data['option-rows.json'])
    out = []
    for name, prefix, rows, additions, added in prior:
        if name == 'lib-mpvplayer':
            require(prefix == MPV, 'module prefix')
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'prior row inventory')
            for row in extra:
                path = row['path']
                require(path.startswith(MPV + P), 'Java scope')
                if path in merged:
                    old = merged[path]
                    require(old['result'] == row['base'], 'prior projection ' + path)
                    old['checkpoints'] = list(old.get('checkpoints', [])) + [
                        [len(old['edits']), old['result']]]
                    old['edits'] = old['edits'] + row['edits']
                    old['result'] = row['result']
                else:
                    merged[path] = row
            rows = list(merged.values())
            additions = dict(additions)
            target = MPV + P + 'nativebridge/MpvMotionControl.java'
            require(target not in additions, 'helper collision')
            additions[target] = data['MpvMotionControl.java']
            require(ADDED.isdisjoint(added), 'class collision')
            added = added | ADDED
        out.append((name, prefix, rows, additions, added))
    return out


def native_changes(src, root, project):
    data = preflight(src)
    rows = json.loads(data['native-rows.json'])
    require({r['path'] for r in rows} == {'player/command.c', 'video/out/vo.c',
            'video/out/vo.h', 'video/out/gpu_next/video.c'}, 'native scope')
    return project(root, rows, {'video/out/motion-control.h': data['motion-control.h']})


def apply_host(src, root, project):
    data = preflight(src)
    changes = project(root, [json.loads(data['host-row.json'])], {})
    for path, raw in changes.items():
        path.write_bytes(raw)
    print('MOTION_HOST_REBUILD_OWNER_SOURCE_PROJECTED', flush=True)


def contract(src, root, env):
    preflight(src)
    runpy.run_path(str(src / (DIR + 'verify-local.py')))['run'](
        src / DIR, root / (MPV + P + 'nativebridge/MpvFileEventOwner.java'),
        src / 'migration/mpv-disc-menu-state/MPVLib.java', env['JAVA_HOME'])
