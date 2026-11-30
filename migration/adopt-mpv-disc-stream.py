#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the fixed TV's existing read-only MPV ISO DataSource consumer."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
from zipfile import ZipFile

DIR = 'migration/mpv-disc-stream/'
FILES = {
    'consumer-rows.json': 'bd93dfcaa6c46382c39a5c0dbf76eaae3b279dae',
    'local-rows.json': '8021990aa63a6bedba05ae15725fa3e76b7a9bb3',
    'rules.json': 'ff6728f697502c0c2fd1bf0ed261e1d47e291d3d',
    'MpvDiscStream.java': 'f4a681bf2a2e02ea74cd5a1af52305b8bab4640b',
    'DiscStreamContract.java': '02886afddf13293e2ed0d7514269154bde0e8996',
    'fixture.py': '3fe6b1cf1c5b750039f5e94ab11ab85e694a1528',
    'local-contract.py': 'd85dd4e2cc3023540936bdbd258e78f8b62cd5c6',
    'local-contract.txt': '0ca740684fc3a4ae0101f4c8bb3cedfb1414ff52',
}
MPV = 'libraries/mpvplayer/src/main/java/'
DS = 'libraries/datasource/src/main/java/'
COMMON = 'libraries/common/src/main/java/'
P = 'androidx/media3/mpvplayer/'
CURSOR = P+'media/MpvDiscStream'
ADDED = {CURSOR+'.class', CURSOR+'$Cursor.class', CURSOR+'$1.class'}
MODULES = {'lib-datasource':DS, 'lib-mpvplayer':MPV}
JAVA_PATHS = {MPV+P+'MpvPlayer.java', MPV+P+'media/MpvMediaLoader.java',
    MPV+P+'nativebridge/MpvClient.java', MPV+P+'nativebridge/MpvCommandDispatcher.java',
    DS+'androidx/media3/datasource/ProgressiveIsoCache.java'}
RULE = 'libraries/mpvplayer/proguard-rules.txt'
PROOF = '88d9a7378ef3b3e5a5f068fa94132267c60d5e58'
LICENSE = 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
HOST = {
    'app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEngine.java':
        'cdd833c714e878850c2a192d1fe426c3f0b5a532',
    'app/src/main/java/com/fongmi/android/tv/player/exo/ExoMediaSourceFactory.java':
        '591bac5944a2e1b95b3ac73a25dfa1eb678b4830',
}

def require(ok, why):
    if not ok: raise RuntimeError('MPV disc stream: '+why)

def blob(raw):
    return hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()

def fixed(path, oid):
    require(path.is_file() and path.resolve()==path and not path.is_symlink(),'missing/linked '+str(path))
    raw=path.read_bytes()
    require(blob(raw)==oid,'blob drift '+str(path))
    return raw

def project(raw,row):
    require(blob(raw)==row['base'],'base '+row['path'])
    for old,new in row['edits']:
        old,new=old.encode(),new.encode()
        require(old and raw.count(old)==1,'anchor '+row['path'])
        raw=raw.replace(old,new,1)
    require(blob(raw)==row['result'],'result '+row['path'])
    return raw

def preflight(src):
    data={name:fixed(src/(DIR+name),oid) for name,oid in FILES.items()}
    rows=json.loads(data['consumer-rows.json'])+json.loads(data['local-rows.json'])
    require(len(rows)==5 and {r['path'] for r in rows}==JAVA_PATHS,'projection inventory')
    rule=json.loads(data['rules.json'])
    require(rule['path']==RULE and len(rule['edits'])==1,'rule inventory')
    before,after=rule['edits'][0]
    require(after.startswith(before) and len(after)>len(before),'rule append only')
    project(before.encode(),rule)
    fixed(src/'migration/libass-state/verify-class-delta.py',PROOF)
    fixed(src/'migration/mpv-surface-attachment/local-contract.py','f6a6cd8ab3b9364f10f0105a0787f43781a91617')
    fixed(src/'LICENSE.md',LICENSE)
    host={p:fixed(src/p,oid).decode() for p,oid in HOST.items()}
    engine,factory=host.values()
    require('player.setDiscDataSourceFactory(ExoMediaSourceFactory.createDataSourceFactory(spec.getHeaders(), spec.getAuth()));' in engine
        and 'ProgressiveIsoCache.withDiskCache(factory, sharedCache)' in factory
        and '.setCacheWriteDataSinkFactory(null)' in factory,'fixed consumer call drift')
    print('PASS_MPV_DISC_FIXED_HOST_PREFLIGHT',flush=True)
    return rows,rule

def class_proof(src,scratch):
    raw=fixed(src/'migration/libass-state/verify-class-delta.py',PROOF)
    edits=(
        (b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',))",
         b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-datasource',), ('lib-mpvplayer',))"),
        (b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui')",
         b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui', 'lib-datasource', 'lib-mpvplayer')"),
    )
    for old,new in edits:
        require(raw.count(old)==1,'compiler proof anchor')
        raw=raw.replace(old,new,1)
    path=scratch/'verify-disc-javac.py'
    with path.open('xb') as f: f.write(raw)
    return runpy.run_path(str(path))

def rules_delta(before,after,old,new):
    # Only the exact added consumer-rule block may alter AAR nonclass payload.
    require(before.count(old)==1,'baseline AAR consumer rules not exact')
    require(after==before.replace(old,new,1),'unexpected consumer-rule byte delta')

def adopt(src,root,work,aars,env,deadline,producer,position,prior):
    rows,rule=preflight(src)
    sha=position['sha']
    require(prior['shas']=={n:sha(p) for n,p in aars.items()},'prior reviewed AAR drift')
    require(fixed(root/'LICENSE-TV-GPL-3.0.md',LICENSE)==fixed(src/'LICENSE.md',LICENSE),'GPL source license absent')
    root=root.resolve(strict=True)
    scratch=work/'mpv-disc-stream-evidence'
    scratch.mkdir()
    proof=class_proof(src,scratch)
    font=position['font_helper'](src)
    ops=font['helper'](src,font['OPS'],font['OPS_BLOB'])
    changes={}
    originals={}
    for row in rows+[rule]:
        p=root/row['path']
        require(p.is_relative_to(root) and p not in changes,'projection path')
        raw=fixed(p,row['base'])
        changes[p]=project(raw,row)
        saved=scratch/'original'/row['path']
        saved.parent.mkdir(parents=True,exist_ok=True)
        saved.write_bytes(raw)
        originals[p]=saved
    addition=root/MPV/(CURSOR+'.java')
    require(not addition.exists() and not addition.is_symlink(),'cursor source collision')
    changes[addition]=fixed(src/(DIR+'MpvDiscStream.java'),FILES['MpvDiscStream.java'])
    for p,raw in changes.items(): p.write_bytes(raw)
    step=producer['run_step']
    clean=dict(env,LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS','CLASSPATH'):
        clean.pop(key,None)
    clean['PATH']=str(Path(env['JAVA_HOME'])/'bin')+os.pathsep+clean['PATH']
    label='mpv-disc-stream-local-contract'
    step(label,[sys.executable,src/(DIR+'local-contract.py'),root/MPV,root/DS,root/COMMON],
        scratch,clean,work/'logs',deadline,240)
    log=(work/'logs'/(label+'.log')).read_text(encoding='utf-8').splitlines()
    expected=fixed(src/(DIR+'local-contract.txt'),FILES['local-contract.txt']).decode().splitlines()
    require(all(log.count(line)==1 for line in expected),'missing local contract marker')
    reviewed=dict(prior['shas'])
    command=font['command'](env)
    if '--offline' not in command: command.append('--offline')
    for name,prefix in MODULES.items():
        folder=scratch/name
        folder.mkdir()
        require(reviewed=={n:sha(p) for n,p in aars.items()},'inter-stage AAR drift')
        aar=aars[name]
        before=ops['archive'](aar)
        targets=[p for p in changes if p.is_relative_to(root/prefix)]
        require(len(targets)=={'lib-datasource':1,'lib-mpvplayer':5}[name],'module source count')
        owners={p.relative_to(root/prefix).as_posix().removesuffix('.java') for p in targets}
        oldowners={p.relative_to(root/prefix).as_posix().removesuffix('.java') for p in targets if p in originals}
        added=ADDED if name=='lib-mpvplayer' else set()
        require({o+'.class' for o in oldowners}<=set(before[1][0])
                and added.isdisjoint(before[1][0]),'class baseline')
        proof['intermediate_family'](root,aar,before[1][0],oldowners,name+'-before')
        if name=='lib-mpvplayer':
            with ZipFile(aar) as z: oldrules=z.read('proguard.txt')
        script,captures=proof['capture_script'](root,folder,modules=(name,))
        step('mpv-disc-real-'+name,command+['--no-build-cache','--init-script',script,
            ':'+name+':assembleRelease'],root,env,work/'logs',deadline,600)
        after=ops['archive'](aar)
        config=proof['load_capture'](captures,name,root,Path(env['ANDROID_HOME']))
        require(all(str(p) in config['sources'] for p in targets),'actual Javac source membership')
        def family(jar):
            classes=proof['class_bytes'](jar)
            return {n:classes[n] for n in proof['family'](classes,owners)}
        actual_old,actual_new=family(before[0]),family(after[0])
        replay_old=proof['source_replay'](name+'-disc-old',config,[originals[p] for p in targets if p in originals],
            before[0],owners,folder,env,step,work/'logs',deadline,root,name)
        replay_new=proof['source_replay'](name+'-disc-new',config,targets,before[0],
            owners,folder,env,step,work/'logs',deadline,root,name)
        require(actual_old==replay_old and actual_new==replay_new
                and set(actual_new)==set(actual_old)|added,'independent projected family bytes')
        changed={n for n in actual_old if actual_old[n]!=actual_new[n]}
        require({o+'.class' for o in oldowners}<=changed,'projected class unchanged')
        if name=='lib-mpvplayer':
            with ZipFile(aar) as z: newrules=z.read('proguard.txt')
            rules_delta(oldrules,newrules,originals[root/RULE].read_bytes(),changes[root/RULE])
            def without_rules(inv):
                return inv[0],inv[1],{n:v for n,v in inv[2].items() if n!='proguard.txt'}
            ops['delta'](without_rules(before[1]),without_rules(after[1]),added,changed)
            jar=folder/'actual-classes.jar'
            jar.write_bytes(after[0])
            def javap(cls):
                return producer['output']([Path(env['JAVA_HOME'])/'bin/javap','-classpath',jar,'-s','-p',cls],folder,clean)
            require(re.search(r'\bsetDiscDataSourceFactory\([^;\n]*\);\s*descriptor: \(Landroidx/media3/datasource/DataSource\$Factory;\)V',
                javap('androidx.media3.mpvplayer.MpvPlayer')),'fixed TV setter descriptor')
            stream=javap('is.xyz.mpv.MPVLib$Stream')
            for method,descriptor in (('read',r'\(Ljava/nio/ByteBuffer;\)I'),('seek',r'\(J\)J'),
                    ('size',r'\(\)J'),('cancel',r'\(\)V'),('close',r'\(\)V')):
                require(re.search(r'\b'+method+r'\([^;\n]*\);\s*descriptor: '+descriptor,stream),'JNI callback descriptor '+method)
        else:
            ops['delta'](before[1],after[1],added,changed)
        proof['intermediate_family'](root,aar,after[1][0],owners,name+'-after')
        require(all(sha(p)==reviewed[n] for n,p in aars.items() if n!=name),'unrelated AAR drift '+name)
        reviewed[name]=sha(aar)
        print('PASS_MPV_DISC_REAL_AAR_EXACT_DELTA',name,len(added),len(changed),flush=True)
    require(all(p.read_bytes()==data for p,data in changes.items()),'source drift after assembly')
    return {'shas':reviewed,'added':ADDED}
