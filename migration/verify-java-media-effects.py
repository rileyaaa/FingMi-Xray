#!/usr/bin/env python3
"""Focused real Java media AAR validation: Mesa SDR pixels and hardware EQ port.

Reproduce the exact AARs proven by 46256540126 from pinned source, not
artifact download or repeated FFmpeg/MPV native producer. Prepare the fixed
Android test runtime once, then exercise actual ISO cache and subtitle host API.
No full-host, native, Node, signing, device or distribution success claim.
"""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import runpy
import sys
import os
import tempfile
import time
import traceback
import urllib.request

PINS={
 'migration/build-media-java.py':'acd1a17a7bf85c05d530950366e7ba16ffef3e54',
 'migration/native-media-source.json':'81a7f4e07dfae4d373e865c1dcf7d20d51d76385',
 'migration/full-media-source.json':'fd8ee5881e666523a4d310e8d681a99d1c03f804',
 'migration/media-java-source.json':'60ab9031f281f04d805323e8f396603d3b02e3bb',
 'migration/verify-audio-source-port.py':'33de3bf4d85802aeeb15539c2cc3402016e39e6c',
 'migration/verify-audio-effects.py':'469020958d28b76e7e59b36c44a65456e531d132',
 'migration/adopt-audio-source-port.py':'c822938157278258e33a7e84fde16676d9083d5b',
 'migration/adopt-media-source-ports.py':'dedbaaf88aafc2cbcc871a47b5c7bedd1c4d8561',
 'migration/adopt-audio-equalizer.py':'f8e80bc60293a3cb66c3a33b35753e4ff20b920e',
 'migration/build-native-producer.py':'b919489ed1354ac84044de99002e347559956e61',
 'migration/adopt-iso-subtitle.py':'ba02ce7d6b6f8eae779a60d2438ef6d7f8890efd',
 'migration/prepare-gradle-deps.py':'651d634ac0565d781fa525f06d802d52b453c6c1',
}
BASE={
 'lib-datasource':'01ca3ee28ec995eb143c740f3672413b5b3ec429be71565388bf7e265420c15b',
 'lib-exoplayer':'6527da13a137bb02beda0b06fd913d44a2ec48faea69e301ebf2edef5183e388',
 'lib-effect':'3e61c4875b593a04712fdffe599d6b88d78be89d6d7b45850731fa679568b1c0',
}
PROVEN={
 'lib-datasource':'2efb3c0d8db212efeb069aba77624ac8e0a301129bff17795da1d8d5ce190ba7',
 'lib-exoplayer':'a0ecc650c36b91598b1a2f534b4c90ec47a361218ecd88d9ed6fd72e3b77366a',
 'lib-effect':'2b0129f01b22fab9e256603652a174906950b3b65ac544b886d37aab11cb65fd',
}
PCM='2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292'

def require(ok,why):
    if not ok:
        raise RuntimeError('scoped Java media: '+why)

def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def fixed(src,name):
    path=src/name
    require(path.is_file() and path.resolve()==path and blob(path.read_bytes())==PINS[name],
            'fixed helper or source plan drift '+name)
    return path

def helper(src,name):
    return runpy.run_path(str(fixed(src,'migration/'+name+'.py')))

def get_plan(src):
    base=json.loads(fixed(src,'migration/native-media-source.json').read_bytes())
    extra=json.loads(fixed(src,'migration/full-media-source.json').read_bytes())
    old=json.loads(fixed(src,'migration/media-java-source.json').read_bytes())
    require(base['commit']==extra['commit']==old['commit']=='3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and base['tree']==extra['tree']==old['tree']=='b7a4d78a2168bd5065034d37a242b7e51785ea4e'
            and base['license_blob']==extra['license_blob']==old['license_blob']
            and base['patches']==old['patches'] and base['test_blob']==old['test_blob'],
            'fixed manifest provenance')
    selected=[r for r in base['files'] if not r['path'].startswith(
              ('libraries/decoder_ffmpeg/','libraries/mpvplayer/'))]
    effects=[r for r in extra['files'] if r['path'].startswith('libraries/effect/')]
    rows=selected+effects
    modules=[m for m in base['modules'] if m['dir'] not in ('decoder_ffmpeg','mpvplayer')]+[
             m for m in extra['modules'] if m['dir']=='effect']
    names={r['path'] for r in rows}
    require(len(selected)==1159 and len(effects)==134 and len(rows)==len(names)==1293
            and sum(r['bytes'] for r in rows)==12615953 and len(modules)==10
            and all(r in selected for r in old['files'])
            and all(not r['path'].endswith(('.so','.a','.aar','.apk','.dll')) and
                    '/jni/' not in r['path'] and '/jniLibs/' not in r['path'] for r in rows),
            'scoped source closure drift or unexpected native input')
    return dict(base,files=rows,modules=modules)

def channel_source(src,root,work,media,oracle):
    reference=work/'channel-reference'
    media['retrieve'](reference,{'path':oracle['MIX_PATH'],'blob':oracle['MIX_BASE'],'bytes':6906})
    mix=(reference/oracle['MIX_PATH']).read_text(encoding='utf-8')
    url='https://raw.githubusercontent.com/FongMi/TV/'+oracle['TV']+'/'+oracle['MODE_PATH']
    with urllib.request.build_opener(media['NoRedirect']()).open(
        urllib.request.Request(url,headers={'User-Agent':'FingMi-pinned-source-build'}),timeout=30) as response:
        require(response.geturl()==url,'historical channel mode endpoint')
        raw=response.read(1462)
    require(len(raw)==1461 and blob(raw)==oracle['MODE_BASE'],'historical channel source drift')
    for name,data,oid in (
        ('AudioChannelMix.java',oracle['exact'](mix,oracle['OLD_MIX'],oracle['COMMON']),oracle['MIX_PORT']),
        ('AudioChannelMode.java',oracle['mode_port'](raw.decode('utf-8')),oracle['MODE_PORT'])):
        require(blob(data.encode())==oid,'channel port drift')
        target=root/'libraries/common/src/main/java/androidx/media3/common/audio'/name
        with target.open('xb') as out:
            out.write(data.encode())

def aars(root,modules):
    result={}
    for m in modules:
        files=[p for p in (root/'libraries'/m['dir']).rglob(m['name']+'-release.aar') if 'outputs' in p.parts]
        require(len(files)==1,'missing/ambiguous real AAR '+m['name'])
        result[m['name']]=files[0]
    return result

def main(src,scratch,env):
    for name in PINS:
        fixed(src,name)
    media=helper(src,'build-media-java')
    producer=helper(src,'build-native-producer')
    audio=helper(src,'verify-audio-effects')
    oracle=helper(src,'verify-audio-source-port')
    ops=helper(src,'adopt-audio-source-port')
    ports=helper(src,'adopt-media-source-ports')
    equalizer=helper(src,'adopt-audio-equalizer')
    ports['preflight'](src)
    equalizer['preflight'](src)
    iso_subtitle=helper(src,'adopt-iso-subtitle')
    iso_subtitle['preflight'](src)
    deps=helper(src,'prepare-gradle-deps')
    plan=get_plan(src)
    with tempfile.TemporaryDirectory(prefix='fingmi-java-media-effects-',dir=scratch) as tmp:
        work=Path(tmp)
        root=work/'media'
        root.mkdir()
        (work/'logs').mkdir()
        deadline=time.monotonic()+1800
        acquisition=min(deadline,time.monotonic()+360)
        rows=plan['files']
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for i in range(0,len(rows),8):
                require(time.monotonic()<acquisition,'source acquisition deadline')
                list(pool.map(lambda row:media['retrieve'](root,row),rows[i:i+8]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}==
                {r['path'] for r in rows} and blob((root/'LICENSE').read_bytes())==plan['license_blob'],
                'exact scoped materialization/license')
        media['configure'](root,plan,src/'migration/DanmakuTimelineSnapshotTest.java')
        print('PASS_SCOPED_JAVA_MEDIA_SOURCE',len(rows),12615953,len(plan['modules']),flush=True)
        channel_source(src,root,work,media,oracle)
        step=producer['run_step']
        step('java-media-channel-baseline',ports['command'](env)+[':lib-common:assembleRelease'],
             root,env,work/'logs',deadline,600)
        common=audio['common_aar'](root)
        require(sha(common)==audio['BEFORE'],'proven channel AAR drift')
        audio['reproduce_effects'](src,root,work,common,env,deadline,media,producer)
        step('java-media-baseline-assemble',ports['command'](env)+[
             ':'+m['name']+':assembleRelease' for m in plan['modules']],
             root,env,work/'logs',deadline,600)
        built=aars(root,plan['modules'])
        require(built['lib-common']==common and sha(common)==PCM and
                all(sha(built[name])==value for name,value in BASE.items()),
                'exact previously proven Java AAR baseline drift')
        before={name:ops['archive'](built[name]) for name in BASE}
        others={name:sha(path) for name,path in built.items() if name not in BASE}
        original,previous,stable=ports['iso_sources'](root)
        ports['install_iso'](root,src,stable,ports['ISO_AFTER'])
        history=ports['historical'](src,root,work,media)
        step('java-media-proven-iso-sdr-assemble',ports['command'](env)+[
             ':'+name+':assembleRelease' for name in BASE],
             root,env,work/'logs',deadline,600)
        require(aars(root,plan['modules'])==built,'AAR output path drift')
        after={name:ops['archive'](built[name]) for name in BASE}
        video={'androidx/media3/effect/'+n+'.class' for n,*_ in ports['VIDEO']}|{
             'androidx/media3/effect/ColorToneAdjustEffect$Parameters.class',
             'androidx/media3/effect/VideoAdjustment$Builder.class',
             'androidx/media3/effect/VideoAdjustment$1.class'}
        ops['delta'](before['lib-effect'][1],after['lib-effect'][1],video,set())
        ops['delta'](before['lib-datasource'][1],after['lib-datasource'][1],
                     {'androidx/media3/datasource/IsoUri.class'},set())
        ops['delta'](before['lib-exoplayer'][1],after['lib-exoplayer'][1],set(),
                     {ports['ISO_CLASS']+'.class'})
        require(all(sha(built[n])==v for n,v in PROVEN.items()) and
                all(sha(built[n])==v for n,v in others.items()),
                '46256540126 exact AAR reproduction drift')
        for name in BASE:
            ports['report_class_delta']('scoped-proven-reproduction',name,before[name],after[name])
            print('SCOPED_PROVEN_AAR',name,built[name].stat().st_size,sha(built[name]),flush=True)
        print('PASS_SCOPED_EXACT_46256540126_ISO_SDR_AAR_REPRODUCTION',10,1,
              'NO_REPEAT_NATIVE_OR_LINE_LAYOUT_CONTROLS',flush=True)
        failures=[]
        for label,action in (
            ('ACTUAL_SDR_MESA_PIXELS',lambda:ports['run_sdr'](src,work,built['lib-effect'],history,
                                                           env,deadline,producer)),
            ('ACTUAL_EQUALIZER_SOURCE_AAR',lambda:equalizer['adopt'](src,root,work,built,env,deadline,
                                                                  media,producer)),
        ):
            try:
                action()
            except Exception:
                traceback.print_exc()
                failures.append(label)
                print('SCOPED_JAVA_MEDIA_GATE_FAILED',label,flush=True)
            else:
                print('SCOPED_JAVA_MEDIA_GATE_PASS',label,flush=True)
        def gate(label,action):
            try:
                result=action()
            except Exception:
                traceback.print_exc()
                failures.append(label)
                print('SCOPED_JAVA_MEDIA_GATE_FAILED',label,flush=True)
                return None
            print('SCOPED_JAVA_MEDIA_GATE_PASS',label,flush=True)
            return result

        # Unlike the previous cache-only full run, this focused entry may
        # prepare the exact official SDK coordinates once after real AARs exist.
        # Do not retry a 429, use a mirror, or accept a partial SDK manifest.
        def prepare_sdk():
            owned=work/'fixed-test-deps'
            owned.mkdir()
            try:
                deps['cached_sdk_inputs'](env)
                cache_only=True
            except RuntimeError as exc:
                require('fixed instrumented SDK cache unavailable' in str(exc),
                        'existing SDK cache failed identity validation')
                cache_only=False
            deps['prepare_robolectric'](src,env,owned,cache_only=cache_only)
            deps['verify_sdk'](env)
            return True

        sdk_ready=gate('FIXED_ROBOLECTRIC_ANDROID_RUNTIME',prepare_sdk)
        if sdk_ready:
            gate('ACTUAL_PCM_JUNIT',lambda:audio['validate_effects'](
                src,root,work,common,env,deadline,producer))
            before_tests={name:sha(path) for name,path in built.items()}
            def old_media_tests():
                ports['compile_host_video'](src,root,work,built,env,deadline,producer)
                ports['test_iso_and_video'](src,root,work,env,deadline,producer,True)
                require(before_tests=={name:sha(path) for name,path in built.items()},
                        'same-run baseline AAR changed during prior tests')
            gate('ACTUAL_ISO_URI_AND_TV_VIDEO_JUNIT',old_media_tests)
        else:
            print('SCOPED_MANDATORY_PCM_ISO_VIDEO_ANDROID_JUNIT_NOT_RUN_FIXED_SDK_UNAVAILABLE',flush=True)

        state=gate('ACTUAL_ISO_SUBTITLE_AAR',lambda:iso_subtitle['adopt'](
            src,root,work,built,env,deadline,producer))
        if state and sdk_ready:
            gate('ACTUAL_ISO_CACHE_AND_SUBTITLE_HOST_JUNIT',lambda:iso_subtitle['verify'](
                src,root,work,built,env,deadline,producer,state))
        else:
            print('SCOPED_MANDATORY_ISO_SUBTITLE_JUNIT_NOT_RUN_MISSING_PREREQUISITES',flush=True)
            failures.append('ACTUAL_ISO_CACHE_AND_SUBTITLE_HOST_JUNIT_NOT_RUN')
        require(not failures,'independent scope failures '+','.join(failures))
    print('PASS_SCOPED_JAVA_MEDIA_EFFECTS_ONLY_NO_NATIVE_NODE_HOST_APK_OR_DEVICE_CLOSURE',flush=True)

if __name__=='__main__':
    require(len(sys.argv)==3,'usage: verify-java-media-effects.py <candidate> <scratch-parent>')
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),dict(os.environ))
