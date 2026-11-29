#!/usr/bin/env python3
"""Exact AAR member evidence; no exception to the existing strict delta gate.

Also exercise the actual generated Fontconfig file with a runner-owned
Linux libass. No Android JNI, host controller or dual-track playback claim.
"""
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request
from zipfile import BadZipFile, ZipFile

LIBASS_REF = 'a6613d2554daff9e1b5ddf2dbfb3fc31b61b9448'
LIBASS_FILES = {
    'libass/ass.h': ('851ca7cb9614f8d5d3175bbcc2925dfb6521bc27', 32518),
    'libass/ass_types.h': ('4d9e0ec7dcbf8168ff3ea31b24a5eb1ffaea22a0', 13383),
    'COPYING': ('3ff0e11457a6edccfab065cae0f905a6e1ed80ee', 755),
}
HARNESS = 'migration/libass-font/LibassNativeFontContract.c'
HARNESS_BLOB = '67b0b94f6a898e85ad96980bf5c26c00757b7b89'
MAX_ZIP_BYTES = 64 * 1024 * 1024
MAX_MEMBERS = 10000
MAX_DIFF = 128

def require(ok, why):
    if not ok:
        raise RuntimeError('libass evidence: ' + why)

def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def emit(label, value):
    print(label, json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')), flush=True)

def archive_members(raw):
    require(len(raw) <= MAX_ZIP_BYTES, 'ZIP input bound')
    with ZipFile(BytesIO(raw)) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        require(len(names) <= MAX_MEMBERS and len(names) == len(set(names))
                and sum(i.file_size for i in infos) <= MAX_ZIP_BYTES
                and all(i.filename and len(i.filename) <= 512 and not i.filename.startswith('/')
                        and not any(x in ('..', '.') for x in i.filename.split('/'))
                        and '\\' not in i.filename and not any(ord(x) < 32 for x in i.filename)
                        for i in infos), 'ZIP member bounds/identity')
        rows = {}
        for i in infos:
            data = z.read(i)
            rows[i.filename] = {
                'sha256': digest(data), 'bytes': i.file_size, 'directory': i.is_dir(),
                'crc32': f'{i.CRC:08x}', 'compressed_bytes': i.compress_size,
                'compression': i.compress_type, 'flags': i.flag_bits,
                'external_attr': f'{i.external_attr:08x}', 'internal_attr': i.internal_attr,
                'create_system': i.create_system, 'date_time': list(i.date_time),
                'extra_sha256': digest(i.extra), 'comment_sha256': digest(i.comment),
            }
        return rows

def intermediate_index(root, aar):
    # Observe actual AGP intermediate members in the same module build tree.
    # This is diagnostic attribution, not a source of trusted artifact bytes.
    build = aar.parent.parent.parent
    require(aar.parent.name == 'aar' and aar.parent.parent.name == 'outputs'
            and build.is_relative_to(root), 'unexpected AGP AAR output layout')
    directory = build / 'intermediates'
    rows, dirs = {}, set()
    count = 0
    total = 0
    complete = directory.is_dir() and not directory.is_symlink()
    if complete:
        for parent, subdirs, files in os.walk(directory, followlinks=False):
            subdirs[:] = sorted(n for n in subdirs if not (Path(parent) / n).is_symlink())
            for name in subdirs:
                if name == 'libass':
                    dirs.add((Path(parent) / name).relative_to(root).as_posix())
            for name in sorted(files):
                path = Path(parent) / name
                if path.is_symlink() or not path.is_file() or path.suffix == '.class':
                    continue
                size = path.stat().st_size
                if size > 16 * 1024 * 1024:
                    complete = False
                    continue
                count += 1
                total += size
                if count > 4096 or total > MAX_ZIP_BYTES:
                    complete = False
                    break
                key = (size, digest(path.read_bytes()))
                matches = rows.setdefault(key, [])
                if len(matches) < 12:
                    matches.append(path.relative_to(root).as_posix())
            if count > 4096 or total > MAX_ZIP_BYTES:
                break
    return rows, sorted(dirs)[:12], complete

def snapshot(root, aar):
    raw = aar.read_bytes()
    outer = archive_members(raw)
    require('classes.jar' in outer, 'missing classes.jar')
    with ZipFile(BytesIO(raw)) as z:
        jar = z.read('classes.jar')
    return {'raw': raw, 'outer': outer, 'jar': jar,
            'inner': archive_members(jar), 'origins': intermediate_index(root, aar)}

def member_origin(row, state, name):
    if row is None:
        return []
    index, dirs, _ = state['origins']
    if row['directory']:
        return dirs if name.endswith('/libass/') else []
    return index.get((row['bytes'], row['sha256']), [])

def content_key(row):
    return None if row is None else (row['sha256'], row['bytes'])

def report_members(layer, old, new, before, after, *, classes=False):
    names = sorted(set(old) | set(new))
    changes = [n for n in names if content_key(old.get(n)) != content_key(new.get(n))]
    metadata = [n for n in names if n in old and n in new and
                content_key(old[n]) == content_key(new[n]) and old[n] != new[n]]
    class_changes = [n for n in changes if classes and n.endswith('.class')]
    other_changes = [n for n in changes if n not in class_changes]
    emit('LIBASS_AAR_MEMBER_SUMMARY', {'layer': layer, 'before_members': len(old),
         'after_members': len(new), 'class_changed': len(class_changes),
         'nonclass_changed': len(other_changes), 'zip_metadata_only_changed': len(metadata)})
    require(len(changes) <= MAX_DIFF, 'changed member report limit')
    for name in changes:
        left, right = old.get(name), new.get(name)
        kind = 'class' if name in class_changes else (
            'directory' if (left or right)['directory'] else
            'native' if name.endswith(('.so', '.a', '.dll')) or name.startswith('jni/') else
            'resource' if name.startswith(('res/', 'assets/')) else 'nonclass')
        emit('LIBASS_AAR_MEMBER_DELTA', {'layer': layer, 'member': name, 'kind': kind,
             'before': left, 'after': right, 'before_origin_matches': member_origin(left, before, name),
             'after_origin_matches': member_origin(right, after, name)})
    # ZIP headers are not part of the old member-byte equality gate. Report
    # their exact differences separately when a changed nested ZIP is examined.
    if layer not in ('aar', 'classes.jar'):
        require(len(metadata) <= MAX_DIFF, 'nested metadata report limit')
        for name in metadata:
            emit('LIBASS_AAR_ZIP_HEADER_DELTA', {'layer': layer, 'member': name,
                 'before': old[name], 'after': new[name]})
    return other_changes

def report(before, after):
    emit('LIBASS_AAR_PAIR_IDENTITY', {
        'before_aar': {'bytes': len(before['raw']), 'sha256': digest(before['raw'])},
        'after_aar': {'bytes': len(after['raw']), 'sha256': digest(after['raw'])},
        'before_classes_jar': {'bytes': len(before['jar']), 'sha256': digest(before['jar'])},
        'after_classes_jar': {'bytes': len(after['jar']), 'sha256': digest(after['jar'])},
        'before_intermediate_scan_complete': before['origins'][2],
        'after_intermediate_scan_complete': after['origins'][2],
        'before_classes_jar_origins': member_origin(before['outer']['classes.jar'], before, 'classes.jar'),
        'after_classes_jar_origins': member_origin(after['outer']['classes.jar'], after, 'classes.jar'),
    })
    outer = report_members('aar',
        {n: x for n, x in before['outer'].items() if n != 'classes.jar'},
        {n: x for n, x in after['outer'].items() if n != 'classes.jar'}, before, after)
    inner = report_members('classes.jar', before['inner'], after['inner'], before, after, classes=True)
    for layer, changes, old_raw, new_raw in (
        ('aar', outer, before['raw'], after['raw']),
        ('classes.jar', inner, before['jar'], after['jar']),
    ):
        with ZipFile(BytesIO(old_raw)) as old, ZipFile(BytesIO(new_raw)) as new:
            for name in changes:
                if name.endswith(('.zip', '.jar')) and name in old.namelist() and name in new.namelist():
                    try:
                        left, right = old.read(name), new.read(name)
                        a, b = archive_members(left), archive_members(right)
                        report_members(layer + ':' + name, a, b, before, after)
                        emit('LIBASS_AAR_NESTED_ZIP_ORDER', {'layer': layer + ':' + name,
                             'same_order': list(a) == list(b)})
                    except (BadZipFile, ValueError, OSError, RuntimeError) as exc:
                        emit('LIBASS_AAR_NESTED_ZIP_UNRESOLVED', {'layer': layer + ':' + name,
                             'reason': type(exc).__name__})
    print('LIBASS_AAR_EVIDENCE_COMPLETE_NO_DELTA_EXCEPTION', flush=True)

def prepare(src, work, env, deadline, step, media, installed_owner):
    folder = work / 'libass-native-consumer'
    folder.mkdir()
    clean = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
             'HOME': str(folder)}
    listing = subprocess.check_output(['/usr/bin/dpkg-query', '-L', 'libass9'],
                                      text=True, env=clean, timeout=15).splitlines()
    candidates = [Path(p) for p in listing if re.fullmatch(
        r'/usr/lib/x86_64-linux-gnu/libass\.so\.9\.[0-9]+\.[0-9]+', p)
        and Path(p).is_file() and Path(p).resolve() == Path(p)]
    require(len(candidates) == 1, 'unique preinstalled libass9 payload absent')
    library = candidates[0]
    installed_owner(library, {'libass9'})
    cc = Path('/usr/bin/cc').resolve()
    require(cc.is_file() and cc.parent == Path('/usr/bin'), 'runner C compiler absent')
    installed_owner(cc, {'gcc-12', 'gcc-13', 'gcc-14', 'gcc-15',
        'gcc-12-x86-64-linux-gnu', 'gcc-13-x86-64-linux-gnu',
        'gcc-14-x86-64-linux-gnu', 'gcc-15-x86-64-linux-gnu'})
    opener = urllib.request.build_opener(media['NoRedirect']())
    for name, (oid, length) in LIBASS_FILES.items():
        url = 'https://raw.githubusercontent.com/libass/libass/' + LIBASS_REF + '/' + name
        with opener.open(urllib.request.Request(url, headers={'User-Agent':
                         'FingMi-pinned-source-build'}), timeout=30) as response:
            require(response.geturl() == url, 'libass header endpoint drift')
            raw = response.read(length + 1)
        require(len(raw) == length and blob(raw) == oid, 'fixed libass header/license drift')
        (folder / Path(name).name).write_bytes(raw)
    reference_url = ('https://raw.githubusercontent.com/FongMi/media/'
                     '9dae39e9689ee305c83f94bd11cf3bcecb9d6171/'
                     'libraries/exoplayer_libass/src/main/jni/media3ass.c')
    with opener.open(urllib.request.Request(reference_url, headers={'User-Agent':
                     'FingMi-pinned-source-build'}), timeout=30) as response:
        require(response.geturl() == reference_url, 'same-author JNI endpoint drift')
        reference = response.read(16351)
    require(len(reference) == 16350 and blob(reference) == '949c5b0db7ca8a5867e52e895920518d82651376'
            and b'ass_set_fonts(context->renderer, NULL,' in reference
            and b'ASS_FONTPROVIDER_AUTODETECT, font_config_chars, 1)' in reference,
            'same-author actual libass font consumer drift')
    (folder / 'reference-media3ass.c').write_bytes(reference)
    print('PASS_LIBASS_NATIVE_SAME_AUTHOR_CONFIG_CONSUMER_REFERENCE', flush=True)
    source = src / HARNESS
    require(source.is_file() and source.resolve() == source and
            blob(source.read_bytes()) == HARNESS_BLOB, 'fixed C fixture drift')
    executable = folder / 'libass-font-contract'
    step('libass-native-consumer-compile',
         [cc, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-I', folder,
          source, library, '-ldl', '-o', executable],
         folder, clean, work / 'logs', deadline, 60)
    emit('LIBASS_HOST_NATIVE_INPUT', {'official_header_commit': LIBASS_REF,
         'library_sha256': digest(library.read_bytes()), 'harness_blob': HARNESS_BLOB})
    return {'exe': executable, 'library': library, 'env': clean}

def verify(state, work, fixture, deadline, step, label):
    require(state, 'preinstalled native consumer unavailable')
    folder, font, first, second = fixture
    family = {'DejaVuSans.ttf': 'DejaVu Sans',
              'LiberationSans-Regular.ttf': 'Liberation Sans'}.get(font.name)
    require(family is not None and not Path('/system/fonts').exists()
            and not Path('/product/fonts').exists(), 'isolated font fixture assumption')
    clean = dict(state['env'], HOME=str(folder), XDG_CACHE_HOME=str(folder / 'xdg-cache'),
                 FONTCONFIG_FILE=str(folder / 'fonts.conf'), FONTCONFIG_PATH=str(folder))
    # The explicit ass_set_fonts config is authoritative. Avoid an environment
    # fallback accidentally making the empty-config negative use the positive.
    clean.pop('FONTCONFIG_FILE')
    clean.pop('FONTCONFIG_PATH')
    step('libass-native-consumer-' + label,
         [state['exe'], folder / 'fonts.conf', folder / 'empty.conf',
          family, first, second, state['library']],
         folder, clean, work / 'logs', deadline, 60)
    lines = (work / 'logs' / ('libass-native-consumer-' + label + '.log')).read_text().splitlines()
    require(any(l.startswith('LIBASS_HOST_ACTUAL_RASTER ') for l in lines)
            and lines.count('PASS_LIBASS_HOST_REAL_FONTCONFIG_RASTER_TWO_CONTEXTS_EMPTY_NEGATIVE') == 1,
            'actual native consumer result missing')
    print('PASS_LIBASS_NATIVE_CONFIG_CONSUMPTION', label, 'LINUX_NOT_ANDROID_JNI_OR_DUAL_TRACK_HOST', flush=True)
