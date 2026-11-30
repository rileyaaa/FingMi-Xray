#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the actual fixed MPV deferred seek and FILE_LOADED recovery path."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys

DIR = 'migration/mpv-deferred-seek/'
FILES = {
    'rows.json': '9d017b9714c62e550d01fc8fb3177a4e675a4b2f',
    'verify-local.py': '8c7fdf0879e02afc817b4030286903d8c76b141c',
    'local-contract.txt': '026775e64c68a1eff1e2dfb954ed453ee9db5590',
}
DISC = 'bbb8b9c133be33ce5f810d2251cfc7ab870b4183'
LICENSE = 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
PREFIX = 'libraries/mpvplayer/src/main/java/'
P = 'androidx/media3/mpvplayer/'
OWNERS = {P+n for n in ('seek/MpvSeekController', 'seek/MpvEndedSeekHandler',
                        'core/MpvPlaybackState', 'core/MpvPlaybackEventHandler')}
UNTOUCHED = {
    'core/MpvNativePositionMapper.java': '2ad4cf2c9299ce37078f4a43e800a59d4ecab9a7',
    'seek/MpvCommandedSeekState.java': '777f5b5ab655ebc01a0381327cd48c63ba306a73',
    'seek/MpvSeekPositionResolver.java': '59d4ee5c8966d3b76241fa35603ce13972cd1442',
}
HOST = 'app/src/main/java/com/fongmi/android/tv/player/'

def require(ok, why):
    if not ok:
        raise RuntimeError('MPV deferred seek: '+why)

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
    require(manifest['schema']==1 and len(rows)==4
            and {r['path'] for r in rows}=={PREFIX+o+'.java' for o in OWNERS},
            'projection inventory')
    manager = u['fixed'](src/(HOST+'PlayerManager.java'),
                         '6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa').decode()
    engine = u['fixed'](src/(HOST+'mpv/MpvPlayerEngine.java'),
                        'cdd833c714e878850c2a192d1fe426c3f0b5a532').decode()
    for call in ('else player.seekTo(time);', 'else player.seekTo(positionMs);',
                 'else if (positionMs == C.TIME_UNSET) player.seekToDefaultPosition();'):
        require(manager.count(call)==1,'fixed TV seek consumer drift '+call)
    require('player.setMediaItem(item, startPositionMs);' in engine,
            'fixed TV load consumer drift')
    u['fixed'](src/'LICENSE.md',LICENSE)
    print('PASS_MPV_DEFERRED_SEEK_FIXED_HOST_PREFLIGHT',flush=True)
    return u,rows

def adopt(src,root,work,aars,env,deadline,producer,position,prior):
    u,rows = preflight(src)
    sha = position['sha']
    require(prior['shas']=={n:sha(p) for n,p in aars.items()},'prior AAR drift')
    root = root.resolve(strict=True)
    u['fixed'](root/'LICENSE','d645695673349e3947e8e5ae42332d0ac3164cd7')
    u['fixed'](root/'LICENSE-TV-GPL-3.0.md',LICENSE)
    player = u['fixed'](root/PREFIX/(P+'MpvPlayer.java'),
                         'ec2bde9f16cb567f70132c914920a2edf4780221').decode()
    loader = u['fixed'](root/PREFIX/(P+'media/MpvMediaLoader.java'),
                         '067fb324cd8812a9b53b50152a6461950576d8bf').decode()
    dispatcher = u['fixed'](root/PREFIX/(P+'nativebridge/MpvCommandDispatcher.java'),
                             'f54d51d8a7091ec1014ee08ca3b1add2d86dbb30').decode()
    require('result = seekController.seekToPositionMs(targetPositionMs, seekCommand);' in player
            and 'seekController.reset();' in player and 'host.resetSeekState();' in loader
            and 'playbackState.startLoading(' in loader
            and 'if (startPositionMs > 0) {\n      playbackState.clearPendingSeek();' in loader
            and 'return client.setPropertyDouble(PROP_TIME_POS, positionMs / 1000.0, callback);' in dispatcher,
            'current projected seek/load consumer drift')
    scratch = work/'mpv-deferred-seek-evidence'
    scratch.mkdir()
    fixture = scratch/'local-sources'
    fixture.mkdir()
    changes,originals = {},{}
    for row in rows:
        p = root/row['path']
        raw = u['fixed'](p,row['base'])
        changes[p] = u['project'](raw,row)
        saved = scratch/'original'/row['path']
        saved.parent.mkdir(parents=True,exist_ok=True)
        saved.write_bytes(raw)
        originals[p] = saved
        (fixture/p.name).write_bytes(raw)
    for path,oid in UNTOUCHED.items():
        p = root/PREFIX/P/path
        (fixture/p.name).write_bytes(u['fixed'](p,oid))
    clean = dict(env,LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS','CLASSPATH'):
        clean.pop(key,None)
    clean['PATH'] = str(Path(env['JAVA_HOME'])/'bin')+os.pathsep+clean['PATH']
    step = producer['run_step']
    label = 'mpv-deferred-seek-local-contract'
    step(label,[sys.executable,src/(DIR+'verify-local.py'),fixture,src/(DIR+'rows.json')],
         scratch,clean,work/'logs',deadline,240)
    expected = u['fixed'](src/(DIR+'local-contract.txt'),FILES['local-contract.txt']).decode().splitlines()
    observed = (work/'logs'/(label+'.log')).read_text(encoding='utf-8').splitlines()
    require([line for line in observed if line.startswith('PASS_DEFERRED_SEEK')]==expected,
            'exact baseline/positive/mutation contract sequence')
    proof = u['class_proof'](src,scratch)
    font = position['font_helper'](src)
    ops = font['helper'](src,font['OPS'],font['OPS_BLOB'])
    name = 'lib-mpvplayer'
    aar = aars[name]
    before = ops['archive'](aar)
    require({o+'.class' for o in OWNERS}<=set(before[1][0]),'class baseline')
    proof['intermediate_family'](root,aar,before[1][0],OWNERS,name+'-seek-before')
    for p,data in changes.items():
        p.write_bytes(data)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script,captures = proof['capture_script'](root,scratch,modules=(name,))
    step('mpv-deferred-seek-real-aar',command+['--no-build-cache','--init-script',script,
         ':'+name+':assembleRelease'],root,env,work/'logs',deadline,600)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures,name,root,Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in changes),'actual Javac source membership')
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n:classes[n] for n in proof['family'](classes,OWNERS)}
    old,new = family(before[0]),family(after[0])
    for label,files,actual in (('seek-old',list(originals.values()),old),
                               ('seek-new',list(changes),new)):
        replay = proof['source_replay'](label,config,files,before[0],OWNERS,scratch,
                                        env,step,work/'logs',deadline,root,name)
        require(actual==replay,'independent class replay '+label)
    require(set(old)==set(new),'unexpected class inventory delta')
    changed = {n for n in old if old[n]!=new[n]}
    require({o+'.class' for o in OWNERS}<=changed,'projected class unchanged')
    ops['delta'](before[1],after[1],set(),changed)
    proof['intermediate_family'](root,aar,after[1][0],OWNERS,name+'-seek-after')
    jar = scratch/'actual-classes.jar'
    jar.write_bytes(after[0])
    def javap(cls,*flags):
        return producer['output']([Path(env['JAVA_HOME'])/'bin/javap','-classpath',jar,*flags,
                                    cls],scratch,clean)
    api = javap('androidx.media3.mpvplayer.seek.MpvSeekController','-p','-s')
    require(re.search(r'\bapplyPendingSeekAfterLoad\(\);\s*descriptor: \(\)V',api),
            'actual deferred seek descriptor')
    hooks = javap('androidx.media3.mpvplayer.core.MpvPlaybackEventHandler','-p','-c')
    require(hooks.count('// Method '+P+'seek/MpvSeekController.applyPendingSeekAfterLoad:()V')==1,
            'actual FILE_LOADED call site')
    require(all(p.read_bytes()==data for p,data in changes.items()),'source drift')
    require(all(u['blob']((root/PREFIX/P/path).read_bytes())==oid for path,oid in UNTOUCHED.items()),
            'unchanged seek source drift')
    require(all(sha(p)==prior['shas'][n] for n,p in aars.items() if n!=name),'unrelated AAR drift')
    reviewed = dict(prior['shas'])
    reviewed[name] = sha(aar)
    print('PASS_MPV_DEFERRED_SEEK_REAL_AAR_EXACT_DELTA',len(changed),flush=True)
    return {'shas':reviewed,'added':set()}
