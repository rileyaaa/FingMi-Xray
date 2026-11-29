#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Project only the fixed entry-bound GPU command and its actual Java consumers."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
JAVA = 'libraries/mpvplayer/src/main/java/'
MPV = 'androidx/media3/mpvplayer/'
FILES = {
    'java-rows.json': '0da030480e7ada31898dd371a422345c2bb232e0',
    'host-rows.json': '1c8166eaae8aab4251c0ea7c41e7182c10c43f32',
    'native-port.json': '7228945add3d0322548b6469c7822d26f65a7579',
    'MpvGpuOutput.java': '5fb8a8e37c6c5ae1a418517e35aa5f0fb74960be',
    'GpuOutputContract.java': 'ae7eec3c23517d4ab40edd0593c4b3ec46f8c0b7',
    'gpu-properties.cpp': '4d4890ae45f89fe8d300a8881a0c7e6ced948d71',
    'local-contract.py': '16bd13b69361fc913cdf4d0038fe7651dc0f9e18',
    'native-contract.c': 'fa308380e2bb871634d8cb9d850395db75f1ab3f',
    'native-contract.py': '4e172521ec4e1a4b5dd9ab1121b53af3a3c665e6',
    'local-contract.txt': 'c956cd813996d13e816fcfea9be88efe7a04dbcf',
}
EXPECTED = (
    ('nativebridge/MpvFileEventOwner.java', '52a52dc7bb0aded33f0fbac09dd78c48adfcb17c', 'ca148ee3456ae13fe6ce3a3369b5446d70f65582', 1),
    ('nativebridge/MpvClient.java', 'a48e1f626549dff32d7da6185410922ce7c83f02', '683cdfd8c82802d477053b6c699eb25947b4be41', 6),
    ('nativebridge/MpvCommandDispatcher.java', 'b2db839d185a3a62c2786f28ae8e2dc16a97462f', '5176e6359e9ffc0f85c9da6826ef1c08c1119537', 2),
    ('MpvPlayer.java', 'e0de19a1470fedf6874cd6a9b5ae5aefa5eebdab', 'cd4ac0b8f4d5cdc233db517c98a5d89674e08108', 2),
    ('options/MpvOptions.java', '64ce3001dd1dbd95647c4fb28e8d0e9e9c54f72e', '215e249db88bcfc519f9495df930d1e75209a758', 7),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV GPU output: ' + why)


def blob(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def fixed(path, oid):
    require(path.is_file() and path.resolve() == path and not path.is_symlink(),
            'missing or linked source ' + str(path))
    b = path.read_bytes()
    require(blob(b) == oid, 'source identity ' + str(path))
    return b


def preflight():
    data = {n: fixed(HERE / n, oid) for n, oid in FILES.items()}
    rows = json.loads(data['java-rows.json']) + json.loads(data['host-rows.json'])
    require(tuple((r['path'],r['base'],r['result'],len(r['edits'])) for r in rows) == EXPECTED,
            'consumer inventory drift')
    native = json.loads(data['native-port.json'])
    require(native['schema'] == 1 and native['repository'] == 'FongMi/mpv'
            and native['commit'] == 'f964d1495355d5c6626df3de1d3eeb90ddee2aba'
            and native['path'] == 'player/command.c'
            and native['base'] == '9eab98a5df85789f0b4934b13fe315c38b1ece36'
            and native['result'] == '7574bb1d3ab846940caee80f768d47027299ca84'
            and len(native['edits']) == 4, 'native inventory drift')
    return data, rows, native


def project(root, row, prefix=''):
    target = root / (prefix + row['path'])
    require(target.is_relative_to(root), 'projection scope')
    raw = fixed(target, row['base'])
    for old, new in row['edits']:
        old, new = old.encode('utf-8'), new.encode('utf-8')
        require(old and raw.count(old) == 1, 'anchor drift ' + row['path'])
        raw = raw.replace(old, new, 1)
    require(blob(raw) == row['result'], 'result identity ' + row['path'])
    return target, raw


def plan_changes(root):
    root = Path(root).resolve(strict=True)
    data, rows, _ = preflight()
    changes = dict(project(root, row, JAVA + MPV) for row in rows)
    target = root / (JAVA + MPV + 'nativebridge/MpvGpuOutput.java')
    require(target.parent.is_dir() and target.parent.resolve() == target.parent
            and not target.exists() and not target.is_symlink(), 'new source collision')
    changes[target] = data['MpvGpuOutput.java']
    return changes


def project_native(root):
    root = Path(root).resolve(strict=True)
    _, _, row = preflight()
    target, raw = project(root, row)
    target.write_bytes(raw)
    fixed(target, row['result'])
    print('MPV_GPU_OUTPUT_NATIVE_PROJECTED', row['result'], flush=True)
    return target
