#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Prove the one source-derived Player.Event annotation expansion; never edit AARs.

The shared class/non-class delta gate is unchanged. Its expected payload for this
one adoption is derived here from fixed source and fixed before/after ZIP bytes,
not copied from the candidate inventory. Every old annotation is retained.
"""
import hashlib
from io import BytesIO
import json
from pathlib import PurePosixPath
import re
import stat
from zipfile import ZipFile, BadZipFile
import xml.etree.ElementTree as ET

MEMBER = 'annotations.zip'
XML = 'androidx/media3/common/annotations.xml'
BEFORE = '14233a3ca848ee82e44876a37fe93fcbdab5ffafac034d8dba70b785119e7458'
AFTER = 'c8b588614003a73bcc53b5bb83f728c6533ae4fb945aa5f8147e192653a8f51d'
PLAYER_BEFORE = '68cef5bf4661a43a1b3a710294d674c56c98b61a'
PLAYER_AFTER = '7279c0929b484ddbdba277c96563d989e3f050f6'
FIELD = 'EVENT_DISC_MENU_STATE_CHANGED'
PREFIX = 'androidx.media3.common.Player.'
LIMIT = 2 * 1024 * 1024
ITEMS = frozenset({
    PREFIX + 'Event',
    PREFIX + 'Events boolean contains(int) 0',
    PREFIX + 'Events boolean containsAny(int...) 0',
    PREFIX + 'Events int get(int)',
})


def require(ok, why):
    if not ok:
        raise RuntimeError('disc menu annotations: ' + why)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def read_member(aar):
    require(aar.is_file() and not aar.is_symlink() and aar.resolve() == aar,
            'AAR path')
    with ZipFile(aar) as z:
        rows = [i for i in z.infolist() if i.filename == MEMBER]
        require(len(rows) == 1 and 0 < rows[0].file_size <= LIMIT
                and not rows[0].flag_bits & 1, 'annotation member inventory/size')
        raw = z.read(rows[0])
    require(len(raw) <= LIMIT, 'annotation member size')
    return raw


def members(raw):
    require(0 < len(raw) <= LIMIT, 'nested ZIP size')
    try:
        with ZipFile(BytesIO(raw)) as z:
            rows = z.infolist()
            require(0 < len(rows) <= 256 and len({i.filename for i in rows}) == len(rows),
                    'nested ZIP inventory')
            require(sum(i.file_size for i in rows) <= 4 * LIMIT, 'nested ZIP expansion')
            result = {}
            for info in rows:
                name = info.filename
                path = PurePosixPath(name)
                mode = info.external_attr >> 16
                require(name and not path.is_absolute() and '\\' not in name
                        and ':' not in name and '\x00' not in name
                        and all(p not in ('', '.', '..') for p in name.rstrip('/').split('/'))
                        and 0 <= info.file_size <= LIMIT and not info.flag_bits & 1
                        and stat.S_IFMT(mode) in (0, stat.S_IFREG, stat.S_IFDIR),
                        'nested ZIP member')
                data = z.read(info)
                require(not info.is_dir() or not data, 'nonempty directory')
                result[name] = data
            require(XML in result, 'common annotation XML missing')
            return result
    except (BadZipFile, NotImplementedError, RuntimeError) as exc:
        raise RuntimeError('disc menu annotations: invalid nested ZIP') from exc


def event_values(source):
    text = source.decode('utf-8')
    found = re.findall(r'@IntDef\(\{([^{}]*)\}\)\s*@interface Event\s*\{\}', text)
    require(len(found) == 1, 'unique Event typedef')
    names = tuple(n.strip() for n in found[0].split(','))
    require(len(names) == len(set(names)) and
            all(re.fullmatch(r'EVENT_[A-Z_]+', n) for n in names), 'Event values')
    return names


def project_xml(raw, names):
    """Construct expected XML solely from the original bytes and source names."""
    require(0 < len(raw) <= LIMIT and b'<!' not in raw, 'XML size/declaration')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise RuntimeError('disc menu annotations: malformed XML') from exc
    require(root.tag == 'root' and not root.attrib, 'XML root')
    old_value = '{' + ', '.join(PREFIX + name for name in names) + '}'
    new_value = old_value[:-1] + ', ' + PREFIX + FIELD + '}'
    seen = set()
    targets = []
    for item in root:
        require(item.tag == 'item' and set(item.attrib) == {'name'}
                and item.attrib['name'] not in seen, 'XML item identity')
        seen.add(item.attrib['name'])
        for annotation in item:
            require(annotation.tag == 'annotation' and set(annotation.attrib) == {'name'},
                    'XML annotation identity')
            for value in annotation:
                require(value.tag == 'val' and set(value.attrib) == {'name', 'val'}
                        and not list(value), 'XML annotation value')
                if value.attrib.get('val') != old_value:
                    continue
                key = item.attrib['name']
                require(annotation.attrib['name'] == 'androidx.annotation.IntDef'
                        and value.attrib['name'] == 'value'
                        and key in ITEMS and key not in targets,
                        'unexpected Event annotation consumer')
                targets.append(key)
    require(set(targets) == ITEMS and len(targets) == len(ITEMS),
            'Player.Event and all three Player.Events annotations required')
    before = ('<val name="value" val="' + old_value + '"').encode('ascii')
    after = ('<val name="value" val="' + new_value + '"').encode('ascii')
    require(raw.count(before) == len(targets), 'XML lexical projection scope')
    return raw.replace(before, after), sorted(targets)


def report_nested(before, after, names):
    """Read-only, bounded evidence for the exact source-bound ZIP pair.

    Never supplies expected payload or authorizes a consumer. The existing
    project_xml/verify_nested gate still makes the acceptance decision.
    """
    old, new = members(before), members(after)
    old_value = '{' + ', '.join(PREFIX + name for name in names) + '}'
    new_value = old_value[:-1] + ', ' + PREFIX + FIELD + '}'

    def safe_name(value):
        if (len(value) <= 512 and re.fullmatch(r'[A-Za-z0-9_.$, ()\[\]<>?&/@+-]+', value)):
            return value
        return {'sha256': digest(value.encode('utf-8')), 'length': len(value)}

    def identity(data):
        return None if data is None else {'bytes': len(data), 'sha256': digest(data)}

    def consumers(raw):
        require(0 < len(raw) <= LIMIT and b'<!' not in raw, 'evidence XML size/declaration')
        root = ET.fromstring(raw)
        require(root.tag == 'root', 'evidence XML root')
        rows = []
        for item in root:
            for annotation in item:
                for value in annotation:
                    content = value.attrib.get('val')
                    if content not in (old_value, new_value):
                        continue
                    require(len(rows) < 32, 'evidence Event consumer count')
                    rows.append({'item': safe_name(item.attrib.get('name', '')),
                                 'annotation': safe_name(annotation.attrib.get('name', '')),
                                 'value_name': safe_name(value.attrib.get('name', '')),
                                 'event_values': 'before' if content == old_value else 'after',
                                 'value_sha256': digest(content.encode('ascii'))})
        return rows

    changed = [name for name in sorted(old.keys() | new.keys())
               if old.get(name) != new.get(name)]
    require(len(changed) <= 16, 'evidence member change count')
    old_xml, new_xml = old[XML], new[XML]
    before_anchor = ('<val name="value" val="' + old_value + '"').encode('ascii')
    after_anchor = ('<val name="value" val="' + new_value + '"').encode('ascii')
    print('DISC_MENU_ANNOTATION_NESTED_EVIDENCE', json.dumps({
        'before_zip': digest(before), 'after_zip': digest(after),
        'before_members': len(old), 'after_members': len(new),
        'changed_members': [{'name': safe_name(name), 'before': identity(old.get(name)),
                             'after': identity(new.get(name))} for name in changed],
        'before_consumers': consumers(old_xml), 'after_consumers': consumers(new_xml),
        'before_anchor_count': old_xml.count(before_anchor),
        'after_anchor_count': new_xml.count(after_anchor),
        'lexical_projection_equal': old_xml.replace(before_anchor, after_anchor) == new_xml,
        'diagnostic_only': True,
    }, sort_keys=True, ensure_ascii=True), flush=True)


def verify_nested(before, after, names):
    old, new = members(before), members(after)
    require(set(old) == set(new), 'annotation package inventory changed')
    expected_xml, targets = project_xml(old[XML], names)
    for name in old:
        expected = expected_xml if name == XML else old[name]
        require(new[name] == expected, 'unreviewed annotation change ' + name)
    return targets


def review(before_state, after_state, old_zip, new_zip, old_source, new_source):
    require(blob(old_source) == PLAYER_BEFORE and blob(new_source) == PLAYER_AFTER,
            'exact Player generation inputs')
    old_names, new_names = event_values(old_source), event_values(new_source)
    require(len(old_names) == 33 and new_names == old_names + (FIELD,)
            and re.findall(rb'\bint\s+' + FIELD.encode() + rb'\s*=\s*(\d+)\s*;', new_source)
                == [b'33'], 'source Event expansion')
    require(digest(old_zip) == BEFORE and digest(new_zip) == AFTER,
            'observed annotation ZIP identity')
    require(before_state[2].get(MEMBER) == BEFORE and after_state[2].get(MEMBER) == AFTER,
            'AAR snapshot/annotation binding')
    # Record the actual nested identities before the unchanged strict gate.
    # Reporting cannot grant acceptance and a reporting error is not a pass.
    try:
        report_nested(old_zip, new_zip, old_names)
    except (RuntimeError, ValueError, ET.ParseError) as exc:
        print('DISC_MENU_ANNOTATION_NESTED_EVIDENCE_UNAVAILABLE', type(exc).__name__, flush=True)
    targets = verify_nested(old_zip, new_zip, old_names)
    # Do not mutate either observation, remove payload entries, or substitute
    # the candidate inventory. The expected value is independently fixed above.
    expected = (dict(before_state[0]), dict(before_state[1]),
                dict(before_state[2], **{MEMBER: AFTER}))
    print('PASS_DISC_MENU_SOURCE_ANNOTATIONS', json.dumps({
        'before_sha256': BEFORE, 'after_sha256': AFTER,
        'source_before': PLAYER_BEFORE, 'source_after': PLAYER_AFTER,
        'retained_packages': len(members(old_zip)), 'expanded_consumers': targets,
        'added_event': FIELD, 'value': 33, 'aar_rewritten': False,
    }, sort_keys=True), flush=True)
    return expected
