#!/usr/bin/env python3
"""Exact, paired source projection for MPV lifecycle identity transport."""
import hashlib
import json
from pathlib import Path

PORT_BLOB = '84d86aa1049a7a87f983d39c7fb1bf798b02c29c'
HEADER_BLOB = 'cb5977c53ec52442505e819ca8d7e9db4472edc4'


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def apply(root, kind):
    """Only call on the existing owned, materialized scratch source root."""
    here = Path(__file__).resolve().parent
    raw = (here / 'port.json').read_bytes()
    require(blob(raw) == PORT_BLOB, 'MPV lifecycle port manifest drift')
    plan = json.loads(raw)
    require(kind in ('producer', 'media') and plan['schema'] == 1 and
            plan['producer'] == '1bf892e3271e73d8649f2d209027f1fb17515d15' and
            plan['media'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d',
            'MPV lifecycle port identity drift')
    root = Path(root).resolve(strict=True)
    changes = []
    for row in plan['rows']:
        if row['root'] != kind:
            continue
        path = root / row['path']
        require(path.is_file() and not path.is_symlink() and path.resolve() == path,
                'MPV lifecycle source absent or symlink: ' + str(path))
        raw = path.read_bytes()
        require(blob(raw) == row['base'], 'MPV lifecycle base drift: ' + row['path'])
        text = raw.decode('utf-8')
        for old, new in row['edits']:
            require(text.count(old) == 1, 'MPV lifecycle anchor drift: ' + row['path'])
            text = text.replace(old, new, 1)
        result = text.encode('utf-8')
        require(blob(result) == row['result'], 'MPV lifecycle result drift: ' + row['path'])
        changes.append((path, result))
    require(len(changes) == (3 if kind == 'producer' else 1), 'MPV lifecycle projection scope')
    if kind == 'producer':
        header = (here / 'mpv_file_event.h').read_bytes()
        path = root / 'app/src/main/jni/mpv_file_event.h'
        require(blob(header) == HEADER_BLOB and not path.exists() and not path.is_symlink(),
                'MPV lifecycle new header identity or collision')
        changes.append((path, header))
    # Validate every input/result before touching any candidate file.
    for path, data in changes:
        path.write_bytes(data)
    print('MPV_FILE_LIFECYCLE_SOURCE_PROJECTED', kind, len(changes),
          ' '.join(blob(data) for _, data in changes), flush=True)
