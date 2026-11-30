#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the fixed TV diagnostic session's existing native verbosity consumer."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys

DIR = 'migration/mpv-log-mode/'
FILES = {
    'rows.json': 'b5fbebe2ad2989470e7477b8dae737a2705c2cac',
    'verify-local.py': 'dac550b7911008e362dd201d0629b87f5db9a73d',
}
DISC = 'bbb8b9c133be33ce5f810d2251cfc7ab870b4183'
LICENSE = 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
PREFIX = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
OWNERS = {P+'MpvPlayer', P+'MpvPlayerHosts'}
HOST = 'app/src/main/java/com/fongmi/android/tv/'

def require(ok, why):
    if not ok:
        raise RuntimeError('MPV log mode: '+why)

def utilities(src):
    path = src/'migration/adopt-mpv-disc-stream.py'
    raw = path.read_bytes()
    require(path.is_file() and path.resolve()==path and not path.is_symlink()
            and hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()==DISC,
            'proof helper identity')
    return runpy.run_path(str(path))

def preflight(src):
    u = utilities(src)
    data = {name:u['fixed'](src/(DIR+name),oid) for name,oid in FILES.items()}
    manifest = json.loads(data['rows.json'])
    rows = manifest['rows']
    require(manifest['schema']==1 and len(rows)==2
            and {r['path'] for r in rows}=={PREFIX+o+'.java' for o in OWNERS},
            'projection inventory')
    engine = u['fixed'](src/(HOST+'player/mpv/MpvPlayerEngine.java'),
                        'cdd833c714e878850c2a192d1fe426c3f0b5a532').decode()
    session = u['fixed'](src/(HOST+'server/LogSession.java'),
                         'd11414eb7c3c8a881b8fd5fdca2a88d5b4cf170a').decode()
    for call in ('player.setVerboseLoggingEnabled(LogSession.get().isRunning());',
                 'LogSession.get().addListener(logListener);',
                 'LogSession.get().removeListener(logListener);',
                 'App.removeCallbacks(updateLog);',
                 'private final Runnable logListener = () -> App.post(updateLog);'):
        require(engine.count(call)==1,'fixed TV consumer drift '+call)
    require('TimeUnit.MINUTES.toMillis(60)' in session
            and 'scheduler.schedule(() -> stop(current), DURATION, TimeUnit.MILLISECONDS)' in session
            and 'if (session == current) notifyListeners();' in session
            and 'session = null;' in session,
            'fixed diagnostic session lifecycle drift')
    u['fixed'](src/'LICENSE.md',LICENSE)
    print('PASS_MPV_LOG_MODE_FIXED_HOST_PREFLIGHT',flush=True)
    return u,rows

def adopt(src,root,work,aars,env,deadline,producer,position,prior):
    u,rows = preflight(src)
    sha = position['sha']
    require(prior['shas']=={n:sha(p) for n,p in aars.items()},'prior AAR drift')
    root = root.resolve(strict=True)
    u['fixed'](root/'LICENSE','d645695673349e3947e8e5ae42332d0ac3164cd7')
    u['fixed'](root/'LICENSE-TV-GPL-3.0.md',LICENSE)
    # These are the actual preceding projections, not original upstream files.
    event = u['fixed'](root/PREFIX/(P+'core/MpvPlaybackEventHandler.java'),
                        '85972ceb90549db35f0600219b3792188257b577').decode()
    require('host.applySubtitleOffsets();' in event and 'public void onFileLoaded(Tracks tracks)' in event,
            'accepted file-loaded hook drift')
    scratch = work/'mpv-log-mode-evidence'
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
    clean = dict(env,LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS','CLASSPATH'):
        clean.pop(key,None)
    clean['PATH'] = str(Path(env['JAVA_HOME'])/'bin')+os.pathsep+clean['PATH']
    step = producer['run_step']
    label = 'mpv-log-mode-local-contract'
    step(label,[sys.executable,src/(DIR+'verify-local.py'),src/(DIR+'rows.json')],
         scratch,clean,work/'logs',deadline,240)
    log = (work/'logs'/(label+'.log')).read_text(encoding='utf-8').splitlines()
    require(log.count('PASS_MPV_LOG_MODE_PROJECTED_METHODS 26')==1
            and log.count('PASS_MPV_LOG_MODE_MUTANTS 8')==1
            and sum(line.startswith('PASS_MPV_LOG_MODE_NEGATIVE ') for line in log)==8,
            'projected method contract markers')
    proof = u['class_proof'](src,scratch)
    font = position['font_helper'](src)
    ops = font['helper'](src,font['OPS'],font['OPS_BLOB'])
    name = 'lib-mpvplayer'
    aar = aars[name]
    before = ops['archive'](aar)
    proof['intermediate_family'](root,aar,before[1][0],OWNERS,name+'-log-before')
    for p,data in changes.items():
        p.write_bytes(data)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script,captures = proof['capture_script'](root,scratch,modules=(name,))
    step('mpv-log-mode-real-aar',command+['--no-build-cache','--init-script',script,
         ':'+name+':assembleRelease'],root,env,work/'logs',deadline,600)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures,name,root,Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in changes),'actual Javac source membership')
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n:classes[n] for n in proof['family'](classes,OWNERS)}
    old,new = family(before[0]),family(after[0])
    for label,files,actual in (('log-old',list(originals.values()),old),
                               ('log-new',list(changes),new)):
        replay = proof['source_replay'](label,config,files,before[0],OWNERS,scratch,
                                        env,step,work/'logs',deadline,root,name)
        require(actual==replay,'independent class replay '+label)
    require(set(old)==set(new),'unexpected class inventory delta')
    changed = {n for n in old if old[n]!=new[n]}
    require(P+'MpvPlayer.class' in changed
            and any(n.startswith(P+'MpvPlayerHosts$') for n in changed),'missing real consumer class delta')
    ops['delta'](before[1],after[1],set(),changed)
    proof['intermediate_family'](root,aar,after[1][0],OWNERS,name+'-log-after')
    jar = scratch/'actual-classes.jar'
    jar.write_bytes(after[0])
    def javap(cls,*flags):
        return producer['output']([Path(env['JAVA_HOME'])/'bin/javap','-classpath',jar,*flags,
                                    cls],scratch,clean)
    api = javap('androidx.media3.mpvplayer.MpvPlayer','-p','-s')
    require(re.search(r'\bsetVerboseLoggingEnabled\(boolean\);\s*descriptor: \(Z\)V',api),
            'fixed TV method descriptor')
    hooks = '\n'.join(javap(n.removesuffix('.class').replace('/','.'),'-p','-c')
                      for n in new if n.startswith(P+'MpvPlayerHosts$'))
    require(len(re.findall(r'// Method '+P+r'MpvPlayer\.applyRuntimeLogMode:\(\)V',hooks))==2
            and len(re.findall(r'// Method '+P+r'MpvPlayer\.applyRequestedLogMode:',hooks))==1,
            'actual initialization and file-loaded writer call sites')
    require(all(p.read_bytes()==data for p,data in changes.items()),'source drift')
    require(all(sha(p)==prior['shas'][n] for n,p in aars.items() if n!=name),'unrelated AAR drift')
    reviewed = dict(prior['shas'])
    reviewed[name] = sha(aar)
    print('PASS_MPV_LOG_MODE_REAL_AAR_EXACT_DELTA',len(changed),flush=True)
    return {'shas':reviewed,'added':set()}
