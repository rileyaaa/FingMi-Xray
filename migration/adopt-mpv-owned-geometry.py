#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fixed-source adoption of host geometry, same-owner native submission and OSD layout."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys

DIR = 'migration/mpv-owned-geometry/'
FILES = {
    'core-port.json':'ad65d025a8638d1c569f9414e00bbfd123f10f36',
    'local-rows.json':'3de8e743bd062e93d7f863605ec0a91dc720a3e3',
    'consumer-rows.json':'e89fff17b41b6c56bff7be7a5a95c6736f7c24b0',
    'bridge-rows.json':'d32655b396d809bc687a5c6d437f3ac08e62c8e1',
    'ui-rows.json':'525f6df1e5eaf3238681a48460fe9fb6d9ed079a',
    'VideoGeometry.java':'56db257a2ae4753ffab2676c6729f3a9cf382383',
    'GeometryCoreContract.c':'9380e02eb569c06e9c395ec2bdef219426a642e1',
    'GeometryQueueContract.cpp':'5a947dbbb7ba9b9731dafe61986c71335d60df17',
    'GeometryOwnerContract.java':'7cf25d33f1ca72319e2866a1bf1b58e70e149e1a',
    'GeometryUiContract.java':'573cf643364f26df9648b4a4710ff53e711aaa18',
    'ui_fixture.py':'672513f90f71e2b72288d19ff54bd0559f460586',
    'local-contract.py':'f9813953b028156533e8a0e847e18e512dd7071a',
}
MPV = 'libraries/mpvplayer/src/main/java/'
COMMON = 'libraries/common/src/main/java/'
UI = 'libraries/ui/src/main/java/'
VALUE = 'androidx/media3/common/VideoGeometry'
ADDED = {VALUE+'.class',VALUE+'$Output.class'}
MODULES = {'lib-common':COMMON,'lib-mpvplayer':MPV,'lib-ui':UI}
PROOF = '88d9a7378ef3b3e5a5f068fa94132267c60d5e58'

def require(ok, why):
    if not ok: raise RuntimeError('MPV owned geometry: '+why)

def blob(raw):
    return hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()

def fixed(path, oid):
    require(path.is_file() and path.resolve()==path and not path.is_symlink(),'invalid source path '+str(path))
    raw=path.read_bytes()
    require(blob(raw)==oid,'blob drift '+str(path))
    return raw

def preflight(src):
    data={name:fixed(src/(DIR+name),oid) for name,oid in FILES.items()}
    plan=json.loads(data['core-port.json'])
    require(plan['schema']==1 and plan['repository']=='FongMi/mpv'
            and plan['commit']=='f964d1495355d5c6626df3de1d3eeb90ddee2aba','fixed core source')
    rows=[dict(row,root='core') for row in plan['rows']]
    for row in json.loads(data['local-rows.json']):
        if row['root']=='java': row['path']=MPV+row['path']
        rows.append(row)
    for name in ('consumer-rows.json','bridge-rows.json','ui-rows.json'):
        rows.extend(dict(row,root='java') for row in json.loads(data[name]))
    require(len(rows)==15 and len({(r['root'],r['path']) for r in rows})==15
            and sum(r['root']=='core' for r in rows)==5
            and sum(r['root']=='native' for r in rows)==3
            and sum(r['root']=='java' for r in rows)==7,'exact projection inventory')
    fixed(src/'migration/libass-state/verify-class-delta.py',PROOF)
    fixed(src/'migration/mpv-surface-attachment/local-contract.py','f6a6cd8ab3b9364f10f0105a0787f43781a91617')
    return rows

def plan_changes(src, root, kind):
    root=root.resolve(strict=True)
    rows=preflight(src)
    require(kind in ('core','native','java'),'projection kind')
    changes={}
    for row in rows:
        if row['root']!=kind: continue
        target=root/row['path']
        require(target.is_relative_to(root) and target not in changes,'projection path')
        raw=fixed(target,row['base'])
        for old,new in row['edits']:
            old,new=old.encode(),new.encode()
            require(old and raw.count(old)==1,'projection anchor '+row['path'])
            raw=raw.replace(old,new,1)
        require(blob(raw)==row['result'],'projected source identity '+row['path'])
        changes[target]=raw
    require(len(changes)=={'core':5,'native':3,'java':7}[kind],'source count')
    return changes

def apply(src, root, kind):
    require(kind in ('core','native'),'native projection kind')
    changes=plan_changes(src,root,kind)
    for target,raw in changes.items():
        target.write_bytes(raw)
        fixed(target,blob(raw))
    print('MPV_OWNED_GEOMETRY_PROJECTED',kind,' '.join(blob(x) for x in changes.values()),flush=True)
    return changes

def verify_markers(output,kind):
    count,marker,labels={
        'core':(53,'CORE',{'native-options','active-on-submit','osd-size','cancel-snapshot'}),
        'native':(12,'QUEUE',{'wrong-command'}),
        'java':(31,'JAVA',{'no-active','no-token-match'}),
        'ui':(13,'UI',{'premature-osd'}),
    }[kind]
    lines=output.splitlines()
    prefix='PASS_OWNED_GEOMETRY_'+marker
    negatives=[line[len(prefix+'_NEGATIVE '):].split()[0] for line in lines if line.startswith(prefix+'_NEGATIVE ')]
    require(lines.count(prefix+' checks='+str(count))==1 and len(negatives)==len(labels)
            and set(negatives)==labels,'local contract markers '+kind)

def class_proof(src,scratch):
    # Only extend the existing exact compiler evidence allowlist for the three
    # separate module invocations. Preserve all actual input/replay checks.
    raw=fixed(src/'migration/libass-state/verify-class-delta.py',PROOF)
    edits=(
        (b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',))",
         b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-common',), ('lib-mpvplayer',))"),
        (b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui')",
         b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui', 'lib-common', 'lib-mpvplayer')"),
    )
    for old,new in edits:
        require(raw.count(old)==1,'compiler proof anchor')
        raw=raw.replace(old,new,1)
    path=scratch/'verify-geometry-javac.py'
    with path.open('xb') as stream: stream.write(raw)
    return runpy.run_path(str(path))

def adopt(src,root,work,aars,env,deadline,producer,position,prior):
    sha=position['sha']
    require(prior['shas']=={n:sha(p) for n,p in aars.items()},'prior reviewed AAR drift')
    root=root.resolve(strict=True)
    changes=plan_changes(src,root,'java')
    common=root/COMMON/(VALUE+'.java')
    require(not common.exists() and not common.is_symlink(),'common geometry source collision')
    changes[common]=fixed(src/(DIR+'VideoGeometry.java'),FILES['VideoGeometry.java'])
    font=position['font_helper'](src)
    ops=font['helper'](src,font['OPS'],font['OPS_BLOB'])
    scratch=work/'mpv-owned-geometry-evidence'
    scratch.mkdir()
    proof=class_proof(src,scratch)
    originals=scratch/'original'
    originals.mkdir()
    old_sources={}
    for target,data in changes.items():
        if target!=common:
            saved=originals/target.relative_to(root)
            saved.parent.mkdir(parents=True,exist_ok=True)
            saved.write_bytes(target.read_bytes())
            old_sources[target]=saved
        target.write_bytes(data)
    step=producer['run_step']
    clean=dict(env,LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS','CLASSPATH'):
        clean.pop(key,None)
    clean['PATH']=str(Path(env['JAVA_HOME'])/'bin')+os.pathsep+clean['PATH']
    for kind,prefix in (('java',MPV),('ui',UI)):
        label='mpv-owned-geometry-'+kind+'-contract'
        step(label,[sys.executable,src/(DIR+'local-contract.py'),kind,root/prefix,root/COMMON],
             scratch,clean,work/'logs',deadline,180)
        verify_markers((work/'logs'/(label+'.log')).read_text(encoding='utf-8'),kind)
    # Assemble each real module and independently recompile the changed class
    # family using its actual captured SDK/dependencies/flags, not host stubs.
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
        require(len(targets)=={'lib-common':1,'lib-mpvplayer':5,'lib-ui':2}[name],'module source count')
        owners={p.relative_to(root/prefix).as_posix().removesuffix('.java') for p in targets}
        added=ADDED if name=='lib-common' else set()
        if name!='lib-common':
            require({o+'.class' for o in owners}<=set(before[1][0]),'class baseline')
            proof['intermediate_family'](root,aar,before[1][0],owners,name+'-before')
        else:
            require(added.isdisjoint(before[1][0]),'geometry class collision')
        script,captures=proof['capture_script'](root,folder,modules=(name,))
        step('mpv-geometry-real-'+name,command+['--no-build-cache','--init-script',script,
            ':'+name+':assembleRelease'],root,env,work/'logs',deadline,600)
        after=ops['archive'](aar)
        config=proof['load_capture'](captures,name,root,Path(env['ANDROID_HOME']))
        require(all(str(p) in config['sources'] for p in targets),'actual Javac source membership')
        def family(jar):
            classes=proof['class_bytes'](jar)
            return {n:classes[n] for n in proof['family'](classes,owners)}
        actual_old,actual_new=family(before[0]),family(after[0])
        if name!='lib-common':
            replay_old=proof['source_replay'](name+'-geometry-old',config,[old_sources[p] for p in targets],
                before[0],owners,folder,env,step,work/'logs',deadline,root,name)
            require(actual_old==replay_old,'original family bytes')
        else:
            require(not actual_old,'new common class absent before adoption')
        replay_new=proof['source_replay'](name+'-geometry-new',config,targets,before[0],
            owners,folder,env,step,work/'logs',deadline,root,name)
        require(actual_new==replay_new and set(actual_new)==set(actual_old)|added,'independent projected family bytes')
        changed={n for n in actual_old if actual_old[n]!=actual_new[n]}
        if name!='lib-common':
            require({o+'.class' for o in owners}<=changed,'projected class unchanged')
        ops['delta'](before[1],after[1],added,changed)
        proof['intermediate_family'](root,aar,after[1][0],owners,name+'-after')
        require(all(sha(p)==reviewed[n] for n,p in aars.items() if n!=name),'unrelated AAR drift '+name)
        reviewed[name]=sha(aar)
        print('PASS_MPV_GEOMETRY_REAL_AAR_EXACT_DELTA',name,len(added),len(changed),flush=True)
        if name=='lib-mpvplayer':
            jar=folder/'actual-classes.jar'
            jar.write_bytes(after[0])
            api=producer['output']([Path(env['JAVA_HOME'])/'bin/javap','-classpath',jar,'-s','-p','is.xyz.mpv.MPVLib'],folder,clean)
            require(re.search(r'\benqueueVideoGeometryFrame\([^;\n]*\);\s*descriptor: \(JJJJJIIIIIIIID\)I',api),
                    'geometry JNI Java descriptor absent')
    require(all(p.read_bytes()==data for p,data in changes.items()),'source drift after assembly')
    return {'shas':reviewed,'added':ADDED}
