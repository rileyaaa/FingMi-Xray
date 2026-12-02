#!/usr/bin/env python3
"""Same-author libass track/JNI position port and real host-facing configuration.

The focused lane builds a real AGP exoplayer AAR over the exact prior font AAR,
then executes its actual classes through JNI linked to verified Linux libass.
Also port the exact same-author Matroska ASS producer and dual slot state.
No Android JNI/extraction, subtitle selector, PlayerView/session, APK, or device claim.
"""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

FONT_HELPER = 'migration/adopt-libass-font.py'
FONT_HELPER_BLOB = '8fb5fee92496de92417684907f11eba110c51c57'
STATE_HELPER = 'migration/adopt-libass-state.py'
STATE_HELPER_BLOB = '80fa5a709a3bd1494a609612a1c9ebe46588267b'
SELECTION_HELPER = 'migration/adopt-secondary-text.py'
SELECTION_HELPER_BLOB = '9e5a18bff2541a6dbb480484196212733f00ddb9'
BASE = 'migration/libass-position/'
PACKAGE = 'androidx/media3/exoplayer/libass/'
TARGET = 'libraries/exoplayer/src/main/java/' + PACKAGE
SOURCES = {
    'LibassConfiguration.java': '41c878291cf8cdcd66b1aeb2f6ceacc3c4a0d82a',
    'LibassFrame.java': '30a11db43ba12733a635b2f87520717cb930ef46',
    'LibassImage.java': '14f38c97175d3afea7bdc473121b46022d6ba08d',
    'LibassNative.java': 'd9f37369021a56acea9534c72550b005b1d7eab8',
    'LibassTrack.java': '94484b745f63722b5055355737689ed9d178aa10',
}
TEST = 'LibassPositionContract.java'
TEST_BLOB = 'fdd249db15b0c1b202279b7c8069f2066a06dd8e'
JNI = 'media3ass.c'
JNI_BLOB = '1abed9d1725001876b78459fd70fa98054eb55fb'
HISTORICAL_JNI_BLOB = '9d08969998060394622f785f8dddb9206f2bec87'
JNI_REPUBLISH_PLAN = '3ce2481c682d561faca65d1f2d81331300501c30'
ADDED = {PACKAGE + name.removesuffix('.java') + '.class' for name in SOURCES}
ADDED.add(PACKAGE + 'LibassConfiguration$Builder.class')
AUTHOR_REF = '9dae39e9689ee305c83f94bd11cf3bcecb9d6171'
AUTHOR_BASE = 'libraries/exoplayer_libass/src/main/'
AUTHOR = {
    AUTHOR_BASE + 'java/' + PACKAGE + 'LibassTrack.java': ('18c65387f902990574f34f06d852ecab4a60e117', 5924),
    AUTHOR_BASE + 'java/' + PACKAGE + 'LibassNative.java': ('64ccdc3e82871b435e7a6f7cd7521a8933d7e774', 1966),
    AUTHOR_BASE + 'java/' + PACKAGE + 'LibassFrame.java': ('d0d57cc920953a7c82da9a0152d4926a535df1fe', 1364),
    AUTHOR_BASE + 'java/' + PACKAGE + 'LibassImage.java': ('2af50c44b12df3b313712bf28424a307afd6f4b5', 1900),
    AUTHOR_BASE + 'jni/media3ass.c': ('949c5b0db7ca8a5867e52e895920518d82651376', 16350),
}
LIBASS_SHA = '64f3d967f24112a29183c5e7727992180262d8f45032d5aeb64288f5521323a0'
FONT_SHA = 'ae7b7855e115a5966d8b1b3f80f254ccc117ec86f9965e202ee2940453837280'
FONT_AAR_SHA = '8f5e49c6a0dd5bdf0dcc9c0c41dd9ea04d0aa9ca862547ba1e4a4929407c41a2'
FONT_JAR_SHA = '7b04cc78372e6c81f220e48bbdba58fcbe8e2729e4613f165307f0a339f4ff05'
FONT_CLASS_SHA = 'f016a29064ff1c5fa0c66fef9926df073595a167d60887289c6e0088ed26b894'

def require(ok, why):
    if not ok:
        raise RuntimeError('libass position: ' + why)

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def fixed(src, path, oid):
    p = src / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid,
            'fixed input drift ' + path)
    return p

def font_helper(src):
    return runpy.run_path(str(fixed(src, FONT_HELPER, FONT_HELPER_BLOB)))

def state_helper(src):
    return runpy.run_path(str(fixed(src, STATE_HELPER, STATE_HELPER_BLOB)))

def selection_helper(src):
    return runpy.run_path(str(fixed(src, SELECTION_HELPER, SELECTION_HELPER_BLOB)))

def historical_jni_source(src):
    # Preserve the exact old binary control for the existing scoped state path;
    # the changed source must not be compared to a historical binary as if equal.
    plan = json.loads(fixed(src, BASE + 'seek-republish.json', JNI_REPUBLISH_PLAN).read_bytes())
    require(plan['schema'] == 1 and plan['path'] == BASE + JNI
            and plan['base'] == HISTORICAL_JNI_BLOB and plan['result'] == JNI_BLOB
            and len(plan['edits']) == 4, 'seek publication projection identity')
    raw = fixed(src, BASE + JNI, JNI_BLOB).read_bytes().decode('utf-8')
    for old, new in reversed(plan['edits']):
        require(raw.count(new) == 1, 'historical seek projection anchor')
        raw = raw.replace(new, old, 1)
    require(blob(raw.encode('utf-8')) == HISTORICAL_JNI_BLOB, 'historical JNI exact source replay')
    return raw.encode('utf-8')


def preflight(src, verify_prior=True):
    if verify_prior:
        evidence_selftest()
    selection_helper(src)['preflight'](src, globals())
    state_helper(src)['preflight'](src, globals())
    font = font_helper(src)
    for name, oid in {**SOURCES, TEST: TEST_BLOB, JNI: JNI_BLOB}.items():
        fixed(src, BASE + name, oid)
    historical_jni_source(src)
    fixed(src, font['PORT'], font['PORT_BLOB'])
    fixed(src, font['OPS'], font['OPS_BLOB'])
    fixed(src, font['RUNNER_LIBASS'], font['RUNNER_LIBASS_BLOB'])
    fixed(src, font['CONSUMPTION'], font['CONSUMPTION_BLOB'])
    session = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java',
                    '1361170eb1591ddccdca79251fd6cd6d0b17da9c').read_text()
    controller = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoSubtitleController.java',
                       'a924836d66ad69ca11460d57c68bfaacf5cf101e').read_text()
    settings = fixed(src, 'app/src/main/java/com/fongmi/android/tv/setting/SubtitleSetting.java',
                     '6cfef21353c64457afe43f328feedecb8dd7276b').read_text()
    require(all(s in session for s in ('new LibassConfiguration.Builder()',
        '.setFontConfig(fontConfigPath)', '.setFontsDirectory(fontsDirectory)',
        '.setDefaultFontFamily(fontFamily)', '.setMaximumRenderPixels(LIBASS_MAX_RENDER_PIXELS)',
        '.setMaximumGlyphCount(LIBASS_MAX_GLYPH_COUNT)',
        '.setMaximumBitmapCacheSizeMb(LIBASS_MAX_BITMAP_CACHE_SIZE_MB)',
        'new LibassPlaybackSession(configuration)'))
        and 'setBottomPositionFraction(SubtitleSetting.getPosition() / 100.0f)' in controller
        and 'setSecondaryBottomPositionFraction(getSecondaryBottomPositionFraction())' in controller
        and '(100.0f - SubtitleSetting.getSecondaryPosition()) / 100.0f' in controller
        and all(s in settings for s in ('MIN_POSITION = -100.0f', 'MAX_POSITION = 100.0f',
            'MIN_SECONDARY_POSITION = 0.0f', 'MAX_SECONDARY_POSITION = 200.0f')),
        'fixed host signed position and configuration contract')
    print('PASS_LIBASS_POSITION_FIXED_HOST_PREFLIGHT', flush=True)
    return font

def retrieve(media, repository, ref, path, oid, length):
    opener = urllib.request.build_opener(media['NoRedirect']())
    url = 'https://raw.githubusercontent.com/' + repository + '/' + ref + '/' + path
    with opener.open(urllib.request.Request(url, headers={'User-Agent':
                     'FingMi-pinned-source-build'}), timeout=30) as response:
        require(response.geturl() == url, 'fixed source URL drift')
        data = response.read(length + 1)
    require(len(data) == length and blob(data) == oid, 'fixed original source drift ' + path)
    return data

def verify_jni_evidence(raw, fixture_font):
    # run_step captures stdout and stderr in the same raw file, and separately
    # requires exit zero. The two native messages have distinct semantics:
    # Loading font file reports a pathname; fontselect reports family/weight/
    # slant and PostScript name, not necessarily a pathname (actual 0.17.1).
    lines = raw.splitlines()
    load = "Loading font file '" + str(fixture_font) + "'"
    selection = "fontselect: (DejaVu Sans, 400, 0) -> DejaVuSans, 0, DejaVuSans"
    loads = [i for i, line in enumerate(lines) if line.startswith("Loading font file ")]
    providers = [i for i, line in enumerate(lines) if line.startswith("Using font provider ")]
    selects = [i for i, line in enumerate(lines) if line.startswith("fontselect:")]
    require(len(loads) == len(providers) == len(selects) == 2
            and all(lines[i] == load for i in loads)
            and all(lines[i] == "Using font provider fontconfig" for i in providers)
            and all(lines[i] == selection for i in selects)
            and loads[0] < providers[0] < loads[1] < providers[1] < selects[0] < selects[1],
            'actual JNI font load/provider/selection evidence absent or drift')
    markers = [line for line in lines if line.startswith('PASS_LIBASS_JNI_SIGNED_POSITION_CONTRACT')]
    raster = [line for line in lines if line.startswith('LIBASS_TRACK_POSITION_RASTER')]
    require(markers == ['PASS_LIBASS_JNI_SIGNED_POSITION_CONTRACT 50']
            and len(raster) == 1 and selects[1] < lines.index(raster[0]) < lines.index(markers[0]),
            'actual JNI assertion/raster report count or order drift')
    match = re.fullmatch(r'LIBASS_TRACK_POSITION_RASTER primary=([1-9][0-9]*) secondary=([1-9][0-9]*) scaled=([1-9][0-9]*)', raster[0])
    require(match is not None and 'WARNING in native method' not in raw
            and 'FATAL ERROR in native method' not in raw, 'actual JNI positive raster or JNI diagnostic evidence absent')
    counts = tuple(int(v) for v in match.groups())
    require(counts[0] != counts[2] and all(v <= 64 * 1024 * 1024 for v in counts),
            'actual JNI raster/scale evidence invalid')
    return counts

def evidence_selftest():
    # Exact observed report shape, with an owned synthetic pathname. Do not
    # turn a path-only load, a family-only select, or a generic PASS into proof.
    font = Path('/owned/fixture fonts & native/DejaVuSans.ttf')
    load = "Loading font file '" + str(font) + "'"
    provider = 'Using font provider fontconfig'
    selection = 'fontselect: (DejaVu Sans, 400, 0) -> DejaVuSans, 0, DejaVuSans'
    raster = 'LIBASS_TRACK_POSITION_RASTER primary=1750 secondary=2232 scaled=2812'
    passed = 'PASS_LIBASS_JNI_SIGNED_POSITION_CONTRACT 50'
    rows = [load, provider, load, provider, selection, selection, raster, passed]
    raw = '\n'.join(rows) + '\n'
    require(verify_jni_evidence(raw, font) == (1750, 2232, 2812), 'observed evidence fixture')
    mutants = [
        raw.replace(load + '\n', '', 1),
        raw.replace(str(font), '/unowned/DejaVuSans.ttf', 1),
        raw.replace(provider, 'Using font provider none', 1),
        raw.replace(selection + '\n', '', 1),
        raw.replace('DejaVu Sans, 400, 0', 'DejaVu Sans, 0', 1),
        raw.replace('DejaVu Sans, 400, 0', 'DejaVu Sans, 700, 0', 1),
        raw.replace('DejaVu Sans, 400, 0', 'DejaVu Sans, 400, 1', 1),
        raw.replace('DejaVu Sans, 400, 0', 'Other Sans, 400, 0', 1),
        raw.replace('-> DejaVuSans, 0, DejaVuSans', '-> OtherSans, 0, OtherSans', 1),
        raw.replace('-> DejaVuSans, 0, DejaVuSans', '-> DejaVuSans, 1, DejaVuSans', 1),
        raw.replace(' secondary=2232', ''),
        raw.replace('scaled=2812', 'scaled=0'),
        raw.replace('scaled=2812', 'scaled=1750'),
        raw.replace(passed, passed.replace('50', '49')),
        raw + passed + '\n',
        raw + raster + '\n',
        raw + 'WARNING in native method: fixture\n',
        raw + 'FATAL ERROR in native method: fixture\n',
        '\n'.join([selection, selection, load, provider, load, provider, raster, passed]),
    ]
    for index, mutant in enumerate(mutants):
        try:
            verify_jni_evidence(mutant, font)
        except RuntimeError:
            continue
        raise RuntimeError('libass JNI evidence mutant accepted ' + str(index))
    print('PASS_LIBASS_JNI_EVIDENCE_SELFTEST', 1, len(mutants), flush=True)

def native_contract(src, work, jar, env, deadline, media, step, font, verify_position=True):
    folder = work / 'libass-position-jni'
    folder.mkdir()
    headers = folder / 'ass'
    headers.mkdir()
    evidence = font['helper'](src, font['CONSUMPTION'], font['CONSUMPTION_BLOB'])
    for name, (oid, size) in AUTHOR.items():
        original = retrieve(media, 'FongMi/media', AUTHOR_REF, name, oid, size)
        require(b'Permission is hereby granted' in original if name.endswith('.c') else
                b'Apache License, Version 2.0' in original, 'original source license marker')
    for name, (oid, size) in evidence['LIBASS_FILES'].items():
        data = retrieve(media, 'libass/libass', evidence['LIBASS_REF'], name, oid, size)
        (headers / Path(name).name).write_bytes(data)
    print('PASS_LIBASS_POSITION_SAME_AUTHOR_SOURCE_AND_LICENSES', AUTHOR_REF, len(AUTHOR), flush=True)
    package = font['helper'](src, font['RUNNER_LIBASS'], font['RUNNER_LIBASS_BLOB'])
    native = package['prepare'](src, folder)
    library, cc = native['library'], native['cc']
    require(sha(library) == LIBASS_SHA, 'previously verified Linux libass binary drift')
    font_file = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    require(native['record'](font_file, {'fonts-dejavu-core'}) == font_file
            and sha(font_file) == FONT_SHA, 'previously verified fixture font drift')
    java_home = Path(env['JAVA_HOME'])
    require((java_home / 'include/jni.h').is_file() and
            (java_home / 'include/linux/jni_md.h').is_file(), 'JDK JNI headers missing')
    so = folder / 'libmedia3ass.so'
    clean = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
             'HOME': str(folder), 'XDG_CACHE_HOME': str(folder / 'xdg')}
    if native['dirs']:
        clean['LD_LIBRARY_PATH'] = os.pathsep.join(map(str, native['dirs']))
    compile_command = [cc, '-std=c11', '-O2', '-fPIC', '-shared', '-Wall', '-Wextra', '-Werror',
                       '-Wl,-z,defs', '-Wl,-soname,libmedia3ass.so',
                       '-I', folder, '-I', java_home / 'include', '-I', java_home / 'include/linux',
                       *('-Wl,-rpath-link,' + str(d) for d in native['dirs'])]
    if not verify_position:
        # The prior scoped state lane used an exact historical binary check.
        # Keep it on the original source, then run all original assertions
        # against the changed same-run JNI; never accept the old library as new.
        previous = folder / 'historical-jni'
        previous.mkdir()
        old_source = previous / JNI
        old_source.write_bytes(historical_jni_source(src))
        old_so = previous / so.name
        step('libass-position-historical-jni-compile',
             compile_command + [old_source, library, '-o', old_so],
             folder, clean, work / 'logs', deadline, 90)
        package['verify_linkage'](old_so, native, clean)
        require(sha(old_so) == '1458057e7e452c503e65e751bdb4e4cf4f2b10c09694cee02c6faf63d8ad2524',
                'previously accepted exact Linux JNI binary drift')
        print('PASS_LIBASS_POSITION_PRIOR_JNI_IDENTITY_ONLY_46269969788', sha(old_so),
              'HISTORICAL_SOURCE_CONTROL_NOT_CURRENT_JNI', flush=True)
    step('libass-position-jni-compile',
         compile_command + [fixed(src, BASE + JNI, JNI_BLOB), library, '-o', so],
         folder, clean, work / 'logs', deadline, 90)
    package['verify_linkage'](so, native, clean)
    print('LIBASS_POSITION_JNI_IDENTITY', so.stat().st_size, sha(so), LIBASS_SHA,
          'LINUX_X64_NOT_ANDROID', flush=True)
    classes = folder / 'classes'
    classes.mkdir()
    step('libass-position-contract-javac',
         [java_home / 'bin/javac', '--release', '21', '-cp', jar,
          '-d', classes, fixed(src, BASE + TEST, TEST_BLOB)],
         folder, clean, work / 'logs', deadline, 60)
    fixture = folder / 'fixture'
    fixture.mkdir()
    step('libass-position-real-jni',
         [java_home / 'bin/java', '-Xcheck:jni', '-cp', str(classes) + os.pathsep + str(jar),
          'androidx.media3.exoplayer.libass.LibassPositionContract', jar, so, fixture, font_file],
         folder, clean, work / 'logs', deadline, 90)
    raw = (work / 'logs/libass-position-real-jni.log').read_text(errors='strict')
    fixture_font = fixture / 'fixture fonts & native' / font_file.name
    counts = verify_jni_evidence(raw, fixture_font)
    require(fixture_font.is_file() and fixture_font.resolve() == fixture_font
            and sha(fixture_font) == FONT_SHA, 'actual loaded fixture font bytes drift')
    print('PASS_LIBASS_JNI_FONT_LOAD_AND_POSTSCRIPT_SELECTION', *counts,
          'EXACT_50_ASSERTIONS_NO_FINAL_PATH_INFERENCE', flush=True)
    require(sha(library) == LIBASS_SHA and sha(font_file) == FONT_SHA,
            'native input changed during test')
    print('PASS_LIBASS_POSITION_REAL_AAR_JNI_CONSUMPTION_LINUX_NOT_ANDROID', flush=True)
    return {'so': so, 'sha': sha(so), 'env': clean, 'font': font_file, 'library': library}

def adopt(src, root, work, aars, env, deadline, media, producer):
    font = preflight(src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    evidence = font['helper'](src, font['CONSUMPTION'], font['CONSUMPTION_BLOB'])
    exo = aars['lib-exoplayer']
    before = ops['archive'](exo)
    require(before[1][0].get(font['CLASS']) == FONT_CLASS_SHA
            and before[1][1].get(evidence['PACKAGE_DIR']) == evidence['EMPTY_SHA']
            and not (ADDED & set(before[1][0])), 'previous verified font package input drift')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    for name, oid in SOURCES.items():
        dest = root / TARGET / name
        with dest.open('xb') as out:
            out.write(fixed(src, BASE + name, oid).read_bytes())
    step = producer['run_step']
    step('libass-position-real-exoplayer-assemble',
         font['command'](env) + [':lib-exoplayer:assembleRelease'],
         root, env, work / 'logs', deadline, 600)
    after = ops['archive'](exo)
    # The package directory already exists. No new metadata exception is needed.
    ops['delta'](before[1], after[1], ADDED, set())
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'},
            'unrelated AAR changed')
    shas = {n: sha(p) for n, p in aars.items()}
    print('PASS_LIBASS_POSITION_REAL_AAR_STRICT_DELTA', exo.stat().st_size,
          shas['lib-exoplayer'], len(ADDED), len(others),
          json.dumps({n: after[1][0][n] for n in sorted(ADDED)}, sort_keys=True), flush=True)
    if set(aars) == {'lib-common', 'lib-extractor', 'lib-exoplayer'}:
        require(shas['lib-exoplayer'] ==
                'e0779ebb78821631514b9685d3f0fb28017723e95a92145d7e95f5f29ef2ca65',
                '46268707941 position AAR exact replay drift')
        print('PASS_LIBASS_POSITION_46268707941_EXACT_AAR_REPLAY', flush=True)
    jar = work / 'libass-position-actual-aar.jar'
    jar.write_bytes(after[0])
    if set(aars) == {'lib-common', 'lib-extractor', 'lib-exoplayer'}:
        native = lambda: native_contract(src, work, jar, env, deadline, media, step, font,
                                         verify_position=False)
    else:
        native = native_contract(src, work, jar, env, deadline, media, step, font)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR changed during JNI contract')
    result = state_helper(src)['adopt'](src, root, work, aars, env, deadline,
                                       media, producer, globals(), native)
    require(ADDED.isdisjoint(result['added']), 'state class collision')
    require(result['shas'] == {n: sha(p) for n, p in aars.items()},
            'state AAR changed before secondary text adoption')
    selection = selection_helper(src)['adopt'](src, root, work, aars, env, deadline,
                                                producer, globals())
    require((ADDED | result['added']).isdisjoint(selection['added']), 'secondary text class collision')
    return {'shas': selection['shas'], 'added': ADDED | result['added'] | selection['added']}

def main(src, scratch, env):
    font = preflight(src, verify_prior=False)
    media = font['helper'](src, font['MEDIA'], font['MEDIA_BLOB'])
    plan = json.loads(fixed(src, font['MANIFEST'], font['MANIFEST_BLOB']).read_bytes())
    excluded = ('decoder_ffmpeg', 'mpvplayer')
    rows = [r for r in plan['files'] if not r['path'].startswith(
        tuple('libraries/' + n + '/' for n in excluded))]
    modules = [m for m in plan['modules'] if m['dir'] not in excluded]
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == font['REF']
            and plan['tree'] == 'b7a4d78a2168bd5065034d37a242b7e51785ea4e'
            and plan['license_blob'] == font['LICENSE']
            and len(rows) == len({r['path'] for r in rows}) == 1159
            and sum(r['bytes'] for r in rows) == 11719892 and len(modules) == 9
            and all('/jni/' not in r['path'] and '/jniLibs/' not in r['path']
                    and not r['path'].endswith(('.so', '.a', '.aar', '.apk', '.dll')) for r in rows),
            'fixed Java-only source closure')
    with tempfile.TemporaryDirectory(prefix='fingmi-secondary-text-', dir=scratch) as tmp:
        work = Path(tmp)
        root = work / 'media'
        root.mkdir()
        (work / 'logs').mkdir()
        deadline = time.monotonic() + 1500
        acquisition = min(deadline, time.monotonic() + 360)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for i in range(0, len(rows), 8):
                require(time.monotonic() < acquisition, 'fixed source acquisition deadline')
                list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+8]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                == {r['path'] for r in rows}, 'exact source materialization')
        fixed(root, 'LICENSE', font['LICENSE'])
        media['configure'](root, dict(plan, files=rows, modules=modules),
                           src / 'migration/DanmakuTimelineSnapshotTest.java')
        target = root / font['TARGET']
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as out:
            out.write(fixed(src, font['PORT'], font['PORT_BLOB']).read_bytes())
        # Reconstruct the accepted complete state AARs in one ordinary build.
        # No previous font, position, independent class replay or JNI fixture
        # is rerun. Exact accepted SHA-256 identities are required instead.
        for name, oid in SOURCES.items():
            with (root / TARGET / name).open('xb') as out:
                out.write(fixed(src, BASE + name, oid).read_bytes())
        state_helper(src)['port'](src, root, media, globals())
        step = font['run_step']
        step('secondary-text-prior-state-aar-input', font['command'](env) +
             [':lib-common:assembleRelease', ':lib-extractor:assembleRelease', ':lib-exoplayer:assembleRelease'],
             root, env, work / 'logs', deadline, 600)
        aars = {}
        for name in ('lib-common', 'lib-extractor', 'lib-exoplayer'):
            files = [p for p in (root / 'libraries' / name.removeprefix('lib-')).rglob(name + '-release.aar')
                     if 'outputs' in p.parts]
            require(len(files) == 1, 'actual baseline AAR ' + name)
            aars[name] = files[0]
        require({n: sha(p) for n, p in aars.items()} == selection_helper(src)['PRIOR'],
                'previous accepted state AAR exact input drift')
        selection_helper(src)['adopt'](src, root, work, aars, env, deadline,
                                       {'run_step': step}, globals())
        print('SCOPED_SECONDARY_TEXT_ANDROID_JUNIT_NOT_RUN_FULL_GATE_REQUIRED', flush=True)
    print('PASS_SCOPED_SECONDARY_TEXT_SOURCE_AND_POLICY_NO_ANDROID_HOST_APK_OR_DEVICE', flush=True)

if __name__ == '__main__':
    require(len(sys.argv) == 3, 'usage: adopt-libass-position.py <candidate> <scratch-parent>')
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), dict(os.environ))
