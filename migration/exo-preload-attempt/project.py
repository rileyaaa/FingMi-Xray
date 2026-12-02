#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact ordinary Exo preload attempt adoption and late TV lifecycle projection."""
import hashlib
import json
import os
from pathlib import Path
import sys

BASE = 'migration/exo-preload-attempt/'
JAVA = 'libraries/exoplayer/src/main/java/'
P = 'androidx/media3/exoplayer/source/preload/'
HOST = 'app/src/main/java/com/fongmi/android/tv/player/exo/'
NEW = 'PreloadAttempt.java'
FILES = {
    NEW: '321ecf5a597bdecdc04f8450681197c85ebc2e52',
    'PreloadAttemptContract.java': 'f87a5f5c25a19e6fd3bffefd4927d72e50e66c3c',
    'verify-local.py': 'e27acc783e02830f59446c3234a0568dfe4fe82d',
    'base-row.json': '39c62c027510a6ae11d9d915c21e8b0a6082be32',
    'source-row.json': '214d5a75467dce2b144ce52235894652be08fe9f',
    'manager-row.json': '1fc891e54925b41a98a4f46e280a2dc491e91d59',
    'listener-row.json': '9db0da814ca07419dcd4e88072daa38d8aa7db59',
    'session-row.json': '1feb5ddc51473b1f507a3e0abb51b11703ab3261',
    'engine-rows.json': '3fc1446f322fa63ae29e4829c46f5455106d5e67',
}
ROWS = {
    'BasePreloadManager.java': ('e6382bf2cef1bf5a54f2d0237010a0e3b43edc8a', 'aa87ac9d906ae56892ef9333001ed718d9f3ca9b', 11),
    'DefaultPreloadManager.java': ('91634a58db6757fed410ddfc6c6fd2a5865477e7', 'fe80b10fd4fd980d6c8b2fbf82eeec2924e8ca08', 2),
    'PreloadMediaSource.java': ('20cedc7349d7709692bb1e6ff52d99357dfc4ff9', '947736916d0bf8669077ec6efee23187dd235f7d', 30),
    'PreloadManagerListener.java': ('6996e6e718ddbe91129ad3952484587ddbccbe6b', '47d1bf8c5ba76ba7392b1b34aab53511258eb92b', 1),
}
SESSION = ('1361170eb1591ddccdca79251fd6cd6d0b17da9c',
           '1c7ecf26b9c931f71a476ff9e7020d4f9e654b30', 6)
# Exact composition of the independently pinned Libass host route and preload
# ownership patches. The route removes the old libass preload setter; the
# transcript setter remains an exact unique anchor for retiring the request.
ROUTE_PLAN = 'migration/libass-route/host-port.json'
ROUTE_PLAN_BLOB = 'c5061a821aa69c9df68813dd8068e368ccfdf15c'
ROUTE_SESSION = ('3cbabea603aa9cf59710ec0200729aadb05eb9a5',
                 'b19ef34f50a2e4dc7a0eb51fe1cd7f8923c08848', 6)
ENGINE = {
    '88b7437708476cfd5fea8d93c09e7978991e7ecc': 'b180a316fbb5fe5596a8994760952210cdd2dcb7',
    '4d6f1fa5e1b828a9c03e9781c7a876782efcdc14': '6fa42a2bc214b0783cc8ec5fe853fa281d4fdcb5',
}
MUTANTS = {
    'equal-source': 'identity not equals',
    'duplicate-pressure': 'retry not duplicate pause',
    'duplicate-delivery': 'duplicate pause delivery',
    'ignore-resume-owner': 'foreign resume ignored',
    'stale-pause': 'resumed stale pause',
    'same-source-retired-pause': 'retired attempt late pause rejected',
    'same-source-late-pause': 'same source old attempt event rejected',
    'stale-epoch': 'old epoch rejected',
    'stopped-work': 'stopped no work',
    'duplicate-terminal': 'duplicate terminal',
    'retire-missing': 'retired owner',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('Exo preload attempt: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'fixed input path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'fixed input identity ' + str(path))
    return raw


def project(raw, row):
    require(blob(raw) == row['base'], 'projection base ' + row['path'])
    text = raw.decode('utf-8')
    for old, new in row['edits']:
        require(old and text.count(old) == 1, 'unique anchor ' + row['path'])
        text = text.replace(old, new, 1)
    data = text.encode('utf-8')
    require(blob(data) == row['result'], 'projection result ' + row['path'])
    return data


def session_variants(src, session):
    original = fixed(src / session['path'], SESSION[0])
    plan = json.loads(fixed(src / ROUTE_PLAN, ROUTE_PLAN_BLOB))
    require(plan['repository'] == 'FongMi/TV'
            and plan['commit'] == 'd3a0b84b24cf6628d72a4dbc2be453875b005536',
            'fixed Libass host route provenance')
    candidates = [row for row in plan['patches'] if row['path'] == session['path']]
    require(len(candidates) == 1, 'fixed Libass session row')
    route = candidates[0]
    old_line = '        libassPlaybackSession.setPreloadMediaItem(null);'
    new_line = '        subtitleTranscriptSession.setPreloadMediaItem(null);'
    require((route['base'], route['result'], route['edits']) ==
            (SESSION[0], ROUTE_SESSION[0], [
                ['        libassPlaybackSession.setPreloadMediaItem(mediaItem);\n', ''],
                [old_line + '\n', '']]), 'exact Libass session route')
    routed = project(original, route)
    direct = project(original, session)
    require(sum(part.count(old_line) for edit in session['edits'] for part in edit) == 2,
            'exact overlapping preload anchor')
    late = dict(session, base=ROUTE_SESSION[0], result=ROUTE_SESSION[1],
                edits=[[part.replace(old_line, new_line) for part in edit]
                       for edit in session['edits']])
    require(len(late['edits']) == ROUTE_SESSION[2], 'routed preload edit inventory')
    composed = project(routed, late)
    # Prove order-independence of just these two reviewed edits. Do not add
    # back the removed Libass calls or accept a third unknown predecessor.
    reverse = dict(route, base=SESSION[1], result=ROUTE_SESSION[1])
    require(project(direct, reverse) == composed, 'non-composable Libass/preload projection')
    return [session, late]


def preflight(src):
    data = {name: fixed(src / (BASE + name), oid) for name, oid in FILES.items()}
    rows = [json.loads(data[name]) for name in ('base-row.json', 'source-row.json',
                                                'manager-row.json', 'listener-row.json')]
    require(len(rows) == len(ROWS) and
            {r['path']: (r['base'], r['result'], len(r['edits'])) for r in rows}
            == {JAVA + P + name: row for name, row in ROWS.items()}, 'exact library source inventory')
    manifest = json.loads(fixed(src / 'migration/native-media-source.json',
                                '81a7f4e07dfae4d373e865c1dcf7d20d51d76385'))
    require(manifest['repository'] == 'FongMi/media'
            and manifest['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d',
            'fixed upstream source revision')
    by_path = {r['path']: r['blob'] for r in manifest['files']}
    require(all(by_path.get(r['path']) == r['base'] for r in rows)
            and JAVA + P + NEW not in by_path, 'upstream inventory')
    session = json.loads(data['session-row.json'])
    require(session['path'] == HOST + 'ExoPlayerSession.java'
            and (session['base'], session['result'], len(session['edits'])) == SESSION,
            'exact session projection')
    original = fixed(src / session['path'], SESSION[0])
    require(b'public void onPreloadPaused(@NonNull MediaItem mediaItem)' in original
            and b'onPreloadReady(mediaItem);' in original
            and b'preloadManager.invalidate();' in original, 'fixed TV pause consumer')
    session_variants(src, session)
    engine = json.loads(data['engine-rows.json'])
    require(len(engine) == len(ENGINE) and all(r['path'] == HOST + 'ExoPlayerEngine.java'
            and len(r['edits']) == 1 for r in engine)
            and {r['base']: r['result'] for r in engine} == ENGINE, 'exact engine variants')
    original_engine = fixed(src / (HOST + 'ExoPlayerEngine.java'),
                            '968e64bc90344a0053b2b1783ac5d42d5ac06489')
    require(b'private void onPreloadReady(MediaItem item, PlaySpec spec, long startPositionMs)' in original_engine
            and b'public void clearPreload() {' in original_engine
            and b'        session.clearPreload();' in original_engine
            and b'    public void stop() {\n        clearPreloadQueue();\n        preload.stop();' in original_engine,
            'fixed TV actual queue and stop consumer')
    print('PASS_EXO_PRELOAD_FIXED_SOURCE_INVENTORY', len(rows), len(engine),
          'NOT_ANDROID_JAVAC', flush=True)
    return rows


def production_source(src):
    path = src / (BASE + NEW)
    fixed(path, FILES[NEW])
    return path


def contract(src, scratch, work, env, deadline, producer):
    clean = dict(env)
    clean['PATH'] = str(Path(env['JAVA_HOME']) / 'bin') + os.pathsep + clean['PATH']
    label = 'exo-preload-attempt-local-contract'
    path = src / (BASE + 'verify-local.py')
    fixed(path, FILES['verify-local.py'])
    producer['run_step'](label, [sys.executable, path],
                         scratch, clean, work / 'logs', deadline, 120)
    log = (work / 'logs' / (label + '.log')).read_text(encoding='utf-8').splitlines()
    markers = ['PASS_EXO_PRELOAD_ATTEMPT 52 LOCAL_JVM_NOT_ANDROID_LOADING',
               'PASS_EXO_PRELOAD_JAVA8_CLASS_INVENTORY 1',
               'PASS_EXO_PRELOAD_TRACE resume 4',
               'PASS_EXO_PRELOAD_TRACE attempt 6',
               'PASS_EXO_PRELOAD_TRACE epoch 5']
    markers += ['PASS_EXO_PRELOAD_MUTANT ' + k + ' ASSERT=' + v for k, v in MUTANTS.items()]
    require(all(log.count(m) == 1 for m in markers), 'complete local contract markers')


def apply_host(src, root):
    require(root != src and root.resolve() == root, 'owned host root')
    preflight(src)
    session = json.loads(fixed(src / (BASE + 'session-row.json'), FILES['session-row.json']))
    variants = json.loads(fixed(src / (BASE + 'engine-rows.json'), FILES['engine-rows.json']))
    engine_path = root / (HOST + 'ExoPlayerEngine.java')
    require(engine_path.is_file() and engine_path.resolve() == engine_path, 'engine path')
    raw = engine_path.read_bytes()
    selected = [r for r in variants if r['base'] == blob(raw)]
    require(len(selected) == 1, 'fixed late engine predecessor')
    changes = {}
    session_path = root / session['path']
    require(session_path.is_file() and session_path.resolve() == session_path,
            'session path')
    session_raw = session_path.read_bytes()
    sessions = [row for row in session_variants(src, session) if row['base'] == blob(session_raw)]
    require(len(sessions) == 1, 'fixed late session predecessor')
    for row in [sessions[0], selected[0]]:
        p = root / row['path']
        require(p not in changes, 'duplicate host projection')
        changes[p] = project(fixed(p, row['base']), row)
    for p, raw in changes.items():
        p.write_bytes(raw)
        require(p.read_bytes() == raw, 'host write drift')
        print('EXO_PRELOAD_HOST_SOURCE', p.relative_to(root), blob(raw), flush=True)
    print('PASS_EXO_PRELOAD_HOST_PROJECTION', len(changes), 'NOT_APP_JAVAC', flush=True)
