#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the fixed TV MPV text selection and external content consumer."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys

DIR = 'migration/mpv-subtitle-session/'
FILES = {
    'rows.json': '5c0207c746667935b3ac90896a014d2a8121517f',
    'MpvSubtitleSession.java': 'db825ef907759777423a7164e91d2b7ce2bbae79',
    'verify-local.py': 'b0c0144eba19917b3262e8dca6ef4229abaff828',
}
DISC = '06c887a3635fa4decdec6827dd4315f59c6c7c81'
# Exact output of source-only configure followed by same-run native packaging.
MPV_GRADLE_BLOB = '6b27a04b12047faa83fff19ab1346c18f834706f'
LICENSE = 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
MPV = 'libraries/mpvplayer/src/main/java/'
EXO = 'libraries/exoplayer/src/main/java/'
COMMON = 'libraries/common/src/main/java/'
P = 'androidx/media3/mpvplayer/'
E = 'androidx/media3/exoplayer/text/'
C = 'androidx/media3/common/text/'
SESSION = P+'trackselection/MpvSubtitleSession'
ADDED = {SESSION+'.class'}
MODULES = {'lib-exoplayer': EXO, 'lib-mpvplayer': MPV}
OLD_PATHS = {MPV+P+x+'.java' for x in (
    'MpvPlayer', 'nativebridge/MpvPropertyAccessor', 'trackselection/MpvTrackReader',
    'trackselection/MpvTrackMapper', 'trackselection/MpvTrackController',
    'trackselection/MpvTrackSelectionApplier', 'core/MpvPropertyEventHandler',
    'core/MpvPlaybackEventHandler')} | {EXO+E+'TranscriptLoads.java'}
VALUES = {
    COMMON+C+'SubtitleContent.java': 'a419149495c58dc03a1b1d2a04837be96f2095dd',
    COMMON+C+'SubtitleOffsets.java': 'd6b899ae5b2b7f09e1d22074d38d464a24514845',
    COMMON+C+'SubtitleSelectionState.java': '100bed8029c0f49bff5294ef0fc87746b9f0eeab',
    COMMON+C+'SubtitleContentLoader.java': '6505967032b898ca5c1975215444ac0923604bb9',
    MPV+P+'MpvSubtitleContentLoader.java': '19c71a25becda4f3915aafa0e64fb0f99bd72a59',
}
HOST = 'app/src/main/java/com/fongmi/android/tv/'
MARKER = 'PASS mpv-subtitle-session checks=39 (synthetic native properties/commands/track snapshots; actual controller/accessor/worker)'
API = {
    'getSubtitleSelectionState': '()Landroidx/media3/common/text/SubtitleSelectionState;',
    'setSecondaryTextTrackSelectionOverride': '(Landroidx/media3/common/TrackSelectionOverride;)V',
    'setSecondaryTextTrackAutoSelectionEnabled': '(Z)V',
    'resetSecondaryTextTrackSelection': '()V',
    'setSubtitleContentLoader': '(Landroidx/media3/mpvplayer/MpvSubtitleContentLoader;)V',
    'setSubtitleContentEnabled': '(Z)V',
    'getSubtitleContentForSelection': '(Landroidx/media3/common/TrackSelectionOverride;)Landroidx/media3/common/text/SubtitleContent;',
    'canRetrySubtitleContent': '(Landroidx/media3/common/Format;)Z',
    'retrySubtitleContent': '(Landroidx/media3/common/Format;)V',
}

def require(ok, why):
    if not ok:
        raise RuntimeError('MPV subtitle session: '+why)

def utilities(src):
    p = src/'migration/adopt-mpv-disc-stream.py'
    raw = p.read_bytes()
    require(p.is_file() and p.resolve()==p and not p.is_symlink()
            and hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()==DISC,
            'proof helper identity')
    return runpy.run_path(str(p))

def preflight(src):
    u = utilities(src)
    data = {name:u['fixed'](src/(DIR+name),oid) for name,oid in FILES.items()}
    manifest = json.loads(data['rows.json'])
    rows = manifest['rows']
    require(manifest['schema']==1 and len(rows)==9 and {r['path'] for r in rows}==OLD_PATHS,
            'exact projection inventory')
    engine = u['fixed'](src/(HOST+'player/mpv/MpvPlayerEngine.java'),
                        'cdd833c714e878850c2a192d1fe426c3f0b5a532').decode()
    util = u['fixed'](src/(HOST+'player/mpv/MpvUtil.java'),
                      '23a5812369a20c978b4cd7015af31c0cbb6a16f1').decode()
    require(all('player.'+call+'(' in engine for call in API if call!='setSubtitleContentLoader')
            and 'player.setSubtitleContentLoader(new SubtitleFileContent());' in util,
            'fixed TV actual consumer drift')
    u['fixed'](src/(HOST+'player/subtitle/SubtitleFileContent.java'),
               '6c1f7cc8de7fae9f5e7156ae8a55905573b8a6ad')
    u['fixed'](src/'LICENSE.md',LICENSE)
    print('PASS_MPV_SUBTITLE_SESSION_FIXED_HOST_PREFLIGHT',flush=True)
    return u,rows

def adopt(src,root,work,aars,env,deadline,producer,position,prior):
    u,rows = preflight(src)
    sha = position['sha']
    require(prior['shas']=={n:sha(p) for n,p in aars.items()},'prior AAR drift')
    root = root.resolve(strict=True)
    u['fixed'](root/'LICENSE','d645695673349e3947e8e5ae42332d0ac3164cd7')
    u['fixed'](root/'LICENSE-TV-GPL-3.0.md',LICENSE)
    gradle_path = root/'libraries/mpvplayer/build.gradle.kts'
    gradle = u['fixed'](gradle_path, MPV_GRADLE_BLOB)
    require(gradle.count(b'implementation(project(":lib-exoplayer"))')==1,
            'existing exoplayer dependency')
    print('PASS_MPV_SUBTITLE_SESSION_PACKAGING_INPUT',u['blob'](gradle),flush=True)
    scratch = work/'mpv-subtitle-session-evidence'
    scratch.mkdir()
    changes,originals = {},{}
    for row in rows:
        p = root/row['path']
        raw = u['fixed'](p,row['base'])
        changes[p] = u['project'](raw,row)
        saved = scratch/'original'/row['path']
        saved.parent.mkdir(parents=True,exist_ok=True)
        saved.write_bytes(raw)
        originals[p] = saved
    addition = root/MPV/(SESSION+'.java')
    require(not addition.exists() and not addition.is_symlink(),'session source collision')
    changes[addition] = u['fixed'](src/(DIR+'MpvSubtitleSession.java'),FILES['MpvSubtitleSession.java'])
    fixture = scratch/'local-sources'
    fixture.mkdir()
    names = {'MpvSubtitleSession.java','MpvTrackController.java','MpvTrackSelectionApplier.java',
             'MpvPropertyAccessor.java','TranscriptLoads.java'}
    for p,data in changes.items():
        if p.name in names:
            (fixture/p.name).write_bytes(data)
    for p,oid in VALUES.items():
        (fixture/Path(p).name).write_bytes(u['fixed'](root/p,oid))
    clean = dict(env,LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS','CLASSPATH'):
        clean.pop(key,None)
    clean['PATH'] = str(Path(env['JAVA_HOME'])/'bin')+os.pathsep+clean['PATH']
    step = producer['run_step']
    label = 'mpv-subtitle-session-local-contract'
    step(label,[sys.executable,src/(DIR+'verify-local.py'),fixture],
         scratch,clean,work/'logs',deadline,120)
    require((work/'logs'/(label+'.log')).read_text(encoding='utf-8').splitlines().count(MARKER)==1,
            'local contract marker')
    proof = u['class_proof'](src,scratch)
    # This adopter has two real stages: exoplayer/TranscriptLoads, then MPV.
    # Keep the shared proof immutable. Add only the required single-exoplayer
    # capture to its existing local projection; replay/delta rules are unchanged.
    require(tuple(MODULES) == ('lib-exoplayer', 'lib-mpvplayer'), 'capture stage inventory')
    proof_path = scratch/'verify-disc-javac.py'
    require(proof_path.is_file() and proof_path.resolve() == proof_path,
            'local compiler proof path')
    raw = proof_path.read_bytes()
    old = b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-datasource',), ('lib-mpvplayer',))"
    new = b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-datasource',), ('lib-mpvplayer',), ('lib-exoplayer',))"
    require(raw.count(old) == 1, 'single-exoplayer capture projection anchor')
    proof_path.write_bytes(raw.replace(old, new, 1))
    proof = runpy.run_path(str(proof_path))
    font = position['font_helper'](src)
    ops = font['helper'](src,font['OPS'],font['OPS_BLOB'])
    reviewed = dict(prior['shas'])
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    for p,data in changes.items():
        p.write_bytes(data)
    for name,prefix in MODULES.items():
        folder = scratch/name
        folder.mkdir()
        require(reviewed=={n:sha(p) for n,p in aars.items()},'inter-stage AAR drift')
        aar = aars[name]
        before = ops['archive'](aar)
        targets = [p for p in changes if p.is_relative_to(root/prefix)]
        require(len(targets)=={'lib-exoplayer':1,'lib-mpvplayer':9}[name],'module inventory')
        owners = {p.relative_to(root/prefix).as_posix().removesuffix('.java') for p in targets}
        oldowners = {p.relative_to(root/prefix).as_posix().removesuffix('.java') for p in targets if p in originals}
        added = ADDED if name=='lib-mpvplayer' else set()
        require({o+'.class' for o in oldowners}<=set(before[1][0])
                and added.isdisjoint(before[1][0]),'class baseline')
        proof['intermediate_family'](root,aar,before[1][0],oldowners,name+'-session-before')
        script,captures = proof['capture_script'](root,folder,modules=(name,))
        step('mpv-subtitle-session-real-'+name,command+['--no-build-cache','--init-script',script,
             ':'+name+':assembleRelease'],root,env,work/'logs',deadline,600)
        after = ops['archive'](aar)
        config = proof['load_capture'](captures,name,root,Path(env['ANDROID_HOME']))
        require(all(str(p) in config['sources'] for p in targets),'actual Javac source membership')
        def family(jar):
            classes = proof['class_bytes'](jar)
            return {n:classes[n] for n in proof['family'](classes,owners)}
        old,new = family(before[0]),family(after[0])
        replay_old = proof['source_replay'](name+'-session-old',config,
            [originals[p] for p in targets if p in originals],before[0],owners,folder,env,step,
            work/'logs',deadline,root,name)
        replay_new = proof['source_replay'](name+'-session-new',config,targets,before[0],owners,
            folder,env,step,work/'logs',deadline,root,name)
        require(old==replay_old and new==replay_new and set(new)==set(old)|added,
                'independent exact projected class replay')
        changed = {n for n in old if old[n]!=new[n]}
        require({o+'.class' for o in oldowners}<=changed,'projected class unchanged')
        ops['delta'](before[1],after[1],added,changed)
        proof['intermediate_family'](root,aar,after[1][0],owners,name+'-session-after')
        if name=='lib-mpvplayer':
            jar = folder/'actual-classes.jar'
            jar.write_bytes(after[0])
            javap = producer['output']([Path(env['JAVA_HOME'])/'bin/javap','-classpath',jar,'-s','-p',
                                        'androidx.media3.mpvplayer.MpvPlayer'],folder,clean)
            for method,descriptor in API.items():
                require(re.search(r'\b'+method+r'\([^;\n]*\);\s*descriptor: '+re.escape(descriptor),javap),
                        'fixed TV method descriptor '+method)
        require(all(sha(p)==reviewed[n] for n,p in aars.items() if n!=name),'unrelated AAR drift '+name)
        reviewed[name] = sha(aar)
        print('PASS_MPV_SUBTITLE_SESSION_REAL_AAR_EXACT_DELTA',name,len(added),len(changed),flush=True)
    require(all(p.read_bytes()==data for p,data in changes.items()),'source drift')
    u['fixed'](gradle_path, MPV_GRADLE_BLOB)
    return {'shas':reviewed,'added':ADDED}
