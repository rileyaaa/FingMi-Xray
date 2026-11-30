#!/usr/bin/env python3
"""Byte-for-byte evidence for scoped AAR payload deltas; never authorizes a delta."""
import hashlib
from io import BytesIO
import json
from zipfile import ZipFile, is_zipfile


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def snapshot(path, expected):
    if not path.is_file() or path.is_symlink() or path.resolve() != path:
        raise RuntimeError('ISO payload snapshot path drift')
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise RuntimeError('ISO payload snapshot SHA drift')
    return raw


def entries(raw):
    with ZipFile(BytesIO(raw)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or archive.testzip() is not None:
            raise RuntimeError('ISO payload invalid or duplicate ZIP member')
        return {i.filename: (archive.read(i), {
            'directory': i.is_dir(), 'crc32': '%08x' % i.CRC,
            'compressed_bytes': i.compress_size, 'method': i.compress_type,
            'time': i.date_time, 'flags': i.flag_bits, 'attributes': i.external_attr,
            'extra_sha256': digest(i.extra), 'comment_sha256': digest(i.comment),
        }) for i in archive.infolist()}


def describe(entry):
    if entry is None:
        return None
    raw, metadata = entry
    return dict(metadata, bytes=len(raw), sha256=digest(raw))


def changes(before, after):
    return [(name, before.get(name), after.get(name))
            for name in sorted(before.keys() | after.keys())
            if name not in before or name not in after or before[name][0] != after[name][0]]


def emit(label, level, name, old, new):
    print('SCOPED_ISO_PAYLOAD_MEMBER', json.dumps({
        'label': label, 'level': level, 'name': name,
        'old': describe(old), 'new': describe(new),
    }, sort_keys=True), flush=True)


def report(label, before, after):
    old, new = entries(before), entries(after)
    old_jar, new_jar = entries(old.pop('classes.jar')[0]), entries(new.pop('classes.jar')[0])
    old_meta = {n: v for n, v in old_jar.items() if not n.endswith('.class')}
    new_meta = {n: v for n, v in new_jar.items() if not n.endswith('.class')}
    result = {'classes.jar': changes(old_meta, new_meta), 'aar': changes(old, new)}
    total = sum(map(len, result.values()))
    print('SCOPED_ISO_PAYLOAD_COMPARE', json.dumps({
        'label': label, 'before_sha256': digest(before), 'after_sha256': digest(after),
        'class_jar_nonclass_changes': len(result['classes.jar']),
        'aar_payload_changes': len(result['aar']),
    }, sort_keys=True), flush=True)
    for level, rows in result.items():
        for name, a, b in rows:
            emit(label, level, name, a, b)
            # A changed embedded ZIP (for example annotations.zip) may have
            # identical member bytes but different container representation.
            # This is evidence only; the production byte gate still rejects it.
            if a is not None and b is not None and all(
                    is_zipfile(BytesIO(v[0])) for v in (a, b)):
                left, right = entries(a[0]), entries(b[0])
                nested = changes(left, right)
                print('SCOPED_ISO_PAYLOAD_NESTED', json.dumps({
                    'label': label, 'level': level, 'name': name,
                    'member_byte_changes': len(nested),
                    'order_equal': list(left) == list(right),
                    'entry_metadata_equal': {n: v[1] for n, v in left.items()}
                        == {n: v[1] for n, v in right.items()},
                }, sort_keys=True), flush=True)
                for member, x, y in nested:
                    emit(label, level + ':' + name, member, x, y)
    return total
