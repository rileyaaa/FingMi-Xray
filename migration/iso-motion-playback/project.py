#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact playback source projection; no native or Android test claims."""
import hashlib
import json
from pathlib import Path
import runpy

BASE = 'migration/iso-motion-playback/'
FILES = {
    'IsoEditionOwnership.java': '215f3661867716648b02c14fb3c0d55ccf3d9b3c',
    'IsoEditionTimeline.java': '33660b05f51c890caac95e0d837e0241465074b0',
    'MotionStartupOptions.java': '827a3bbbec1da46b5192cee9e3067df3143205d6',
    'MotionUpdateOwner.java': '7ac1ee3b3089be8008b8468ca72cf1972a7c0523',
    'IsoEditionOwnershipContract.java': 'be20aca3378e84e1d1233c76beb0e5f1d756e1ee',
    'MotionStartupOptionsContract.java': 'b258e9c2da3193ba6814a854e440bf9ea1dc5a50',
    'MotionUpdateOwnerContract.java': '4fad0ae785055aff61e19dde60d680d264b9fa12',
    'MotionSettingOperation.java': '54f72004792d6fabe717d60b1f3df6eedb893c4f',
    'MotionSettingOperationContract.java': '78a9ba45601ad0d8a5a8f27c4288a12bbb0ef8ad',
    'run_contract.py': '097dfa375fd93525ec8380fbd8bfbf4391cf8c53',
    'iso-row.json': '6b2eb5ea3499fbf6fde740b57c9539cc4d9bab8c',
    'host-rows.json': 'e67d29562dcc368726c3977ad58e26e5f163446e',
}
EXO = 'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/source/iso/'
HOST = 'app/src/main/java/com/fongmi/android/tv/'
HOST_ADDITIONS = {
    HOST + 'player/mpv/MotionStartupOptions.java': 'MotionStartupOptions.java',
    HOST + 'ui/dialog/MotionUpdateOwner.java': 'MotionUpdateOwner.java',
    HOST + 'setting/MotionSettingOperation.java': 'MotionSettingOperation.java',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('ISO/Motion playback: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and not p.is_symlink(), 'path ' + path)
    raw = p.read_bytes()
    require(blob(raw) == oid, 'identity ' + path)
    return raw


def project(root, rows):
    result = {}
    for row in rows:
        raw = fixed(root, row['path'], row['base'])
        p = root / row['path']
        require(p not in result, 'duplicate row')
        for old, new in row['edits']:
            old, new = old.encode(), new.encode()
            require(old and raw.count(old) == 1, 'anchor ' + row['path'])
            raw = raw.replace(old, new, 1)
        require(blob(raw) == row['result'], 'result ' + row['path'])
        result[p] = raw
    return result


def preflight(src):
    data = {name: fixed(src, BASE + name, oid) for name, oid in FILES.items()}
    iso = json.loads(data['iso-row.json'])
    require(iso['path'] == EXO + 'IsoMediaSource.java'
            and iso['base'] == '668bcc477ef51a5a5cf746ff277f52b02c7a9446'
            and iso['result'] == '858082f61d0fc8497fceee3bdbcf5841dc7a953a', 'ISO row')
    host = json.loads(data['host-rows.json'])
    require(len(host) == 4 and {row['path'] for row in host} == {
        HOST + 'player/mpv/MpvUtil.java', HOST + 'ui/dialog/MotionSettingPanel.java',
        HOST + 'ui/dialog/VideoSettingPanel.java', HOST + 'setting/OutputSetting.java'}, 'host scope')
    project(src, host)
    return data


def exo_inputs(src):
    data = preflight(src)
    return json.loads(data['iso-row.json']), {
        EXO + name: data[name] for name in ('IsoEditionOwnership.java', 'IsoEditionTimeline.java')}


def apply_host(src, root):
    data = preflight(src)
    writes = project(root, json.loads(data['host-rows.json']))
    for path, name in HOST_ADDITIONS.items():
        p = root / path
        require(not p.exists() and not p.is_symlink() and p.parent.resolve() == p.parent
                and p.parent.is_dir(), 'new host source collision ' + path)
        writes[p] = data[name]
    for p, raw in writes.items():
        p.write_bytes(raw)
    print('PASS_ISO_MOTION_FIXED_HOST_SOURCE_PROJECTION', len(writes), 'NOT_ANDROID_JAVAC', flush=True)


def contract(src, java_home):
    preflight(src)
    runpy.run_path(str(src / (BASE + 'run_contract.py')))['run'](src / BASE, java_home)
