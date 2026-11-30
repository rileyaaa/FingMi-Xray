#!/usr/bin/env python3
"""Use the unchanged class proof with the previously validated single-Exo capture scope."""
import hashlib
import runpy


def load(src, scratch):
    p = src / 'migration/libass-state/verify-class-delta.py'
    raw = p.read_bytes()
    if not p.is_file() or p.resolve() != p or hashlib.sha1(
            b'blob %d\0' % len(raw) + raw).hexdigest() != '88d9a7378ef3b3e5a5f068fa94132267c60d5e58':
        raise RuntimeError('single Exo proof source identity')
    before = b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',))"
    after = b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-exoplayer',))"
    if raw.count(before) != 1:
        raise RuntimeError('single Exo proof enumeration drift')
    dest = scratch / 'single-exo-proof.py'
    with dest.open('xb') as out:
        out.write(raw.replace(before, after, 1))
    return runpy.run_path(str(dest))
