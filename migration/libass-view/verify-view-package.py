#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact occupied UI package proof; no production ZIP is rewritten."""
import hashlib
import json
from pathlib import Path

DIR = 'androidx/media3/ui/libass/'
CLASSES = {DIR + n + '.class' for n in (
    'SubtitleViewEpoch', 'SubtitleAppearance', 'LibassSubtitleLayer',
    'LibassSubtitleLayer$NativeSlot', 'LibassPlayerViewController',
    'LibassPlayerViewController$Source', 'LibassPlayerViewController$SessionSource')}
MANIFEST = 'fd8ee5881e666523a4d310e8d681a99d1c03f804'
PREFIX = 'libraries/ui/src/main/'


def require(ok, why):
    if not ok:
        raise RuntimeError('libass view package: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def resource_sources(src, root):
    p = src / 'migration/full-media-source.json'
    require(p.is_file() and p.resolve() == p, 'fixed source manifest path')
    raw = p.read_bytes()
    require(blob(raw) == MANIFEST, 'fixed source manifest identity')
    q = json.loads(raw)
    require(q['repository'] == 'FongMi/media' and
            q['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d', 'fixed media revision')
    rows = {r['path']: (r['blob'], r['bytes']) for r in q['files']
            if r['path'].startswith(PREFIX) and not r['path'].startswith(PREFIX + 'java/')}
    require(len(rows) == 142 and PREFIX + 'AndroidManifest.xml' in rows and
            sum(n.startswith(PREFIX + 'res/') for n in rows) == 141, 'UI resource inventory')
    main = root / PREFIX
    require(main.is_dir() and main.resolve() == main, 'actual UI source root')
    actual = {}
    for child in sorted(main.rglob('*')):
        require(not child.is_symlink() and child.resolve() == child, 'UI source path drift')
        if child.is_file() and not child.is_relative_to(main / 'java'):
            data = child.read_bytes()
            actual[child.relative_to(root).as_posix()] = (blob(data), len(data))
    require(actual == rows, 'UI resource/manifest/source payload changed')
    print('PASS_LIBASS_VIEW_FIXED_RESOURCE_INPUTS', len(actual), flush=True)
    return actual


def snapshot(aar, archive, evidence):
    raw = aar.read_bytes()
    rows = {'outer': evidence['archive_members'](raw),
            'inner': evidence['archive_members'](archive[0])}
    require(rows['outer']['classes.jar']['sha256'] == hashlib.sha256(archive[0]).hexdigest()
            and evidence['snapshot_inventory'](rows) == archive[1], 'actual archive inventory binding')
    return rows


def differences(before, after, old, new):
    # Log the actual names and metadata before any acceptance decision.
    for label, a, b, left, right in (
            ('jar_nonclass', old[1], new[1], before['inner'], after['inner']),
            ('aar_payload', old[2], new[2], before['outer'], after['outer'])):
        names = sorted(n for n in set(a) | set(b) if a.get(n) != b.get(n))
        require(len(names) <= 256, 'member delta report bound')
        print('LIBASS_VIEW_ACTUAL_MEMBER_DELTA', json.dumps({'layer': label,
            'count': len(names), 'members': {n: {'before': left.get(n), 'after': right.get(n)}
                                            for n in names}}, sort_keys=True), flush=True)


def strict_delta(before, after, old, new, added, changed, ops, evidence):
    require(evidence['snapshot_inventory'](before) == old and
            evidence['snapshot_inventory'](after) == new, 'snapshot/inventory mismatch')
    differences(before, after, old, new)
    require(set(added) == CLASSES and not any(n.startswith(DIR) for n in before['inner']),
            'new fixed UI package/class inventory')
    require({n for n in after['inner'] if n.startswith(DIR)} == {DIR} | CLASSES,
            'new package contains unexpected member or missing class')
    require(after['inner'].get(DIR) == evidence['PACKAGE_ENTRY'] and
            all(after['inner'][n]['bytes'] > 0 and not after['inner'][n]['directory'] for n in CLASSES),
            'exact occupied UI directory/class metadata')
    # This one directory is the exact reviewed addition, not an exclusion of
    # directories, resources or any category of nonclass members.
    expected_meta = dict(old[1])
    expected_meta[DIR] = evidence['EMPTY_SHA']
    require(new[1] == expected_meta and new[2] == old[2], 'unreviewed nonclass or outer payload delta')
    ops['delta']((old[0], expected_meta, old[2]), new, added, changed)
    print('PASS_LIBASS_VIEW_OCCUPIED_PACKAGE_DIRECTORY_EXACT', DIR, len(CLASSES),
          'ALL_OTHER_NONCLASS_AND_OUTER_PAYLOAD_BYTES_IDENTICAL', flush=True)


def selftest(ops, evidence):
    from io import BytesIO
    from zipfile import ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED
    existing = 'androidx/media3/ui/PlayerView.class'
    initial = [(existing, b'old', {}), ('META-INF/LICENSE', b'license', {})]
    payload = [('AndroidManifest.xml', b'manifest', {}), ('res/layout/test.xml', b'resource', {}),
               ('R.txt', b'symbols', {}), ('jni/arm64-v8a/libfixture.so', b'native', {})]
    additions = [(DIR, b'', {})] + [(n, b'class', {}) for n in sorted(CLASSES)]
    projected = [(existing, b'new', {}), initial[1]] + additions

    def archive(entries):
        with BytesIO() as out:
            with ZipFile(out, 'w') as z:
                for name, data, overrides in entries:
                    info = ZipInfo(name, (1981, 1, 1, 1, 1, 2))
                    info.create_system = 3
                    info.external_attr = 0x41ed0000 if name.endswith('/') else 0x81a40000
                    info.compress_type = ZIP_STORED
                    for k, v in overrides.items():
                        setattr(info, k, v)
                    z.writestr(info, data)
            return out.getvalue()

    def fixture(entries, outer):
        jar = archive(entries)
        return {'inner': evidence['archive_members'](jar),
                'outer': evidence['archive_members'](archive(outer + [('classes.jar', jar, {})]))}

    def verify(new, outer=payload, old=initial):
        a, b = fixture(old, payload), fixture(new, outer)
        strict_delta(a, b, evidence['snapshot_inventory'](a), evidence['snapshot_inventory'](b),
                     CLASSES, {existing}, ops, evidence)

    verify(projected)
    cases = [
        lambda: verify(projected[:2] + projected[3:]),
        lambda: verify(projected + [('other/', b'', {})]),
        lambda: verify(projected + [(DIR + 'Extra.class', b'extra', {})]),
        lambda: verify(projected + [(DIR + 'font.ttf', b'font', {})]),
        lambda: verify(projected[:-1]),
        lambda: verify(projected[:2] + [(DIR, b'x', {})] + projected[3:]),
        lambda: verify(projected[:2] + [(DIR, b'', {'external_attr': 0xa1ff0000})] + projected[3:]),
        lambda: verify(projected[:2] + [(DIR, b'', {'compress_type': ZIP_DEFLATED})] + projected[3:]),
        lambda: verify(projected[:2] + [(DIR, b'', {'comment': b'x'})] + projected[3:]),
        lambda: verify(projected[:2] + [(DIR, b'', {'extra': b'\x01\x00\x00\x00'})] + projected[3:]),
        lambda: verify(projected, old=initial + [(DIR, b'', {})]),
        lambda: verify([(existing, b'old', {}), *projected[1:]]),
        lambda: verify([projected[0], ('META-INF/LICENSE', b'changed', {}), *additions]),
        lambda: verify(projected, [payload[0], ('res/layout/test.xml', b'changed', {}), *payload[2:]]),
        lambda: verify(projected, [*payload[:2], ('R.txt', b'changed', {}), payload[3]]),
        lambda: verify(projected, [*payload[:3], ('jni/arm64-v8a/libfixture.so', b'changed', {})]),
        lambda: verify(projected, payload + [('annotations.zip', b'new', {})]),
    ]
    import contextlib
    with contextlib.redirect_stdout(BytesIOTextSink()):
        for case in cases:
            try:
                case()
            except RuntimeError:
                continue
            raise RuntimeError('libass view package: negative control accepted')
    print('PASS_LIBASS_VIEW_PACKAGE_SELFTEST', 1, len(cases), flush=True)


class BytesIOTextSink:
    def write(self, text):
        return len(text)

    def flush(self):
        pass
