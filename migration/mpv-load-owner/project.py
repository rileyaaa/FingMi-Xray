#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact source projection after the previously reviewed MPV identity/offset ports."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
JAVA = 'libraries/mpvplayer/src/main/java/'
MPV = 'androidx/media3/mpvplayer/'
HEADER = 'app/src/main/jni/mpv_file_event.h'
FILES = {
    'consumer-rows.json': 'bbc6f2afe592627419e2a815aa83a8b18b7ba5ed',
    'bridge-row.json': '719ca126a3064f99404e287e5061af1eb17f7af3',
    'lifecycle-rows.json': 'f9ce7e6b52245fbc83ce910160e17a72ab45386d',
    'MpvFileEventOwner.java': '52a52dc7bb0aded33f0fbac09dd78c48adfcb17c',
    'mpv_file_event.h': '221f780ea36db77cd37607b73cbbfb6d0e8f681b',
    'driver.cpp': 'c256b81d7b0aa3f87e3420bc54ea9c12a7bdd562',
    'OwnerContract.java': '8396bd30093a6969f385722202635ccf3e058847',
    'local-contract.py': 'fd49459f153d490e5fe43f6bf9365d1cd5ace1ab',
    'local-contract.txt': 'ebb1d7c3f1117391df860818af31e788ace60527',
    'OrderContract.java': '80a57233ceff8777c406dd446fa7a71891ee2a66',
    'order-contract.txt': 'f94830b195a70cb45ea04a60a0f82378a2a1c18b',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV load owner: ' + why)


def blob(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'missing or linked source ' + str(path))
    b = path.read_bytes()
    require(blob(b) == oid, 'source identity ' + str(path))
    return b


def preflight():
    return {n: fixed(HERE / n, oid) for n, oid in FILES.items()}


def plan_changes(root, kind):
    root = Path(root).resolve(strict=True)
    data = preflight()
    life = json.loads(data['lifecycle-rows.json'])
    require(kind in ('native', 'bridge', 'consumer'), 'projection kind')
    if kind == 'native':
        rows = [r for r in life if r['root'] == 'native']
        prefix = ''
    elif kind == 'bridge':
        rows = [json.loads(data['bridge-row.json'])]
        prefix = JAVA
    else:
        rows = json.loads(data['consumer-rows.json']) + [
            r for r in life if r['root'] == 'consumer']
        prefix = JAVA + MPV
    require(len(rows) == {'native': 3, 'bridge': 1, 'consumer': 6}[kind],
            'projection row count')
    changes = {}
    for row in rows:
        target = root / (prefix + row['path'])
        require(target not in changes and target.is_relative_to(root), 'projection path')
        raw = fixed(target, row['base']).decode('utf-8')
        for old, new in row['edits']:
            require(raw.count(old) == 1, 'anchor drift ' + row['path'])
            raw = raw.replace(old, new, 1)
        result = raw.encode('utf-8')
        require(blob(result) == row['result'], 'result drift ' + row['path'])
        changes[target] = result
    if kind == 'native':
        target = root / HEADER
        fixed(target, 'cb5977c53ec52442505e819ca8d7e9db4472edc4')
        changes[target] = data['mpv_file_event.h']
    if kind == 'consumer':
        target = root / (JAVA + MPV + 'nativebridge/MpvFileEventOwner.java')
        require(target.parent.is_dir() and target.parent.resolve() == target.parent
                and not target.exists() and not target.is_symlink(), 'owner source collision')
        changes[target] = data['MpvFileEventOwner.java']
    return changes


def apply(root, kind):
    changes = plan_changes(root, kind)
    for target, data in changes.items():
        target.write_bytes(data)
    print('MPV_LOAD_OWNER_PROJECTED', kind, len(changes),
          ' '.join(blob(data) for data in changes.values()), flush=True)
