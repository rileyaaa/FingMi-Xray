#!/usr/bin/env python3
"""Bounded remote ISO metadata cache and immutable subtitle offset value port.

Only actual pinned Media3 source is modified; the upstream TV caller is not
replaced. Native, menu, BD-J, subtitle rendering and device gates stay open.
"""
import hashlib
import json
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET
from zipfile import ZipFile

DIR = 'migration/iso-subtitle/'
FILES = {
    'ProgressiveIsoCache.java': 'c07d779db76914c5ec65cdeb4d6bcb9d71fcf986',
    'SubtitleOffsets.java': 'd6b899ae5b2b7f09e1d22074d38d464a24514845',
    'SubtitleOffsetsContract.java': '8f4d039a773e80953f48fbb38ecc8a45e8560cf4',
    'ProgressiveIsoCacheTest.java': '26203ab4cc5955c9ab9465aa277634fbd2159f07',
    'SubtitleOffsetHostTest.java': 'f4a54d5630f35ed3dbbf46707d9f468ed62de54f',
}
HOST = {
    'app/src/main/java/com/fongmi/android/tv/player/exo/ExoMediaSourceFactory.java':
        '591bac5944a2e1b95b3ac73a25dfa1eb678b4830',
    'app/src/main/java/com/fongmi/android/tv/utils/SubtitleOffsetUtil.java':
        'f13f39d021cfdd56f9c576b65c5b032316858c6d',
}
DS = 'libraries/datasource/src/main/java/androidx/media3/datasource/'
CM = 'libraries/common/src/main/java/androidx/media3/common/text/'
READER = DS + 'IsoDataReader.java'
CACHE = DS + 'cache/CacheDataSource.java'
PATCHES = {
    READER: ('29a818b46eaf080fbd0a9d6b95694cbf5518ea4f',
             '74d0bb49750b00b984e92d4bad1b6434723c43f0',
             '    DataSource dataSource = dataSourceFactory.createDataSource();\n    DataSpec spec =',
             '    DataSource dataSource = ProgressiveIsoCache.createSectorDataSource(dataSourceFactory, uri);\n    DataSpec spec ='),
    CACHE: ('30610d18f023bd991390088c4b3df3a71a4be18f',
            '83d93243fad229852bf7208a487cc75f91a39c30',
            '          upstreamPriority);\n    }\n\n    /**\n     * Returns an instance suitable for downloading content.',
            '          upstreamPriority);\n    }\n'
            '    public CacheDataSource createDataSourceForIsoRanges(CacheKeyFactory keyFactory) { Cache cache = checkNotNull(this.cache); DataSource upstream = checkNotNull(upstreamDataSourceFactory).createDataSource(); return new CacheDataSource(cache, upstream, cacheReadDataSourceFactory.createDataSource(), new CacheDataSink.Factory().setCache(cache).createDataSink(), keyFactory, flags, upstreamPriorityTaskManager, upstreamPriority, eventListener); }\n'
            '    /**\n     * Returns an instance suitable for downloading content.'),
}
ADDED = {
    'lib-common': {'androidx/media3/common/text/SubtitleOffsets.class'},
    'lib-datasource': {'androidx/media3/datasource/ProgressiveIsoCache.class'},
}
REPLACED = {
    'lib-common': set(),
    'lib-datasource': {'androidx/media3/datasource/IsoDataReader.class',
                       'androidx/media3/datasource/cache/CacheDataSource$Factory.class'},
}
BASE = {
    'lib-common': '2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292',
    'lib-datasource': '2efb3c0d8db212efeb069aba77624ac8e0a301129bff17795da1d8d5ce190ba7',
}
TESTS = {
    'lib-datasource': ('androidx.media3.datasource.ProgressiveIsoCacheTest',
        {'actualIsoReaderReopensFromDisk', 'distinctFactoriesCannotReuseAuthenticatedBytes',
         'ordinaryAndLocalReadsStayReadOnly', 'mismatchedCacheRejected'}),
    'lib-common': ('androidx.media3.common.text.SubtitleOffsetHostTest',
        {'fixedTvShiftsAndRejectsOverflow'}),
}

def require(ok, why):
    if not ok:
        raise RuntimeError('ISO/subtitle port: ' + why)

def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def fixed(root,path,oid):
    p=root/path
    require(p.is_file() and p.resolve()==p,'missing/linked '+path)
    data=p.read_bytes()
    require(blob(data)==oid,'blob drift '+path)
    return data

def helper(src,path,oid):
    fixed(src,path,oid)
    return runpy.run_path(str(src/path))

def preflight(src):
    fixed(src,'LICENSE.md','f288702d2fa16d3cdf0035b15a9fcbc552cd88e7')
    for path,oid in HOST.items():
        fixed(src,path,oid)
    for name,oid in FILES.items():
        fixed(src,DIR+name,oid)
    path=next(iter(HOST))
    manifest=json.loads(fixed(src,'migration/recovery-port.json',
        '84313f28efc294ef2661c9d1bd0f146e10babc33'))
    rows=[r for r in manifest['host_rows'] if r['path']==path]
    require(len(rows)==1 and rows[0]['base']=='d2fdb8706c3261feb5687d676278c676e12289c1'
            and rows[0]['result']==HOST[path],'reviewed host projection identity drift')
    text=fixed(src,path,HOST[path]).decode()
    require('ProgressiveIsoCache.withDiskCache(factory, sharedCache)' in text
            and '.setCacheWriteDataSinkFactory(null)' in text
            and 'if (proxy == null) return createDataSourceFactory(headers, auth);' in text
            and 'return () -> new GuardedPlaybackDataSource(upstream.createDataSource());' in text,
            'direct host cache call or existing proxy bypass drift')
    print('PASS_ISO_SUBTITLE_FIXED_HOST_SOURCE_PREFLIGHT',flush=True)

def install(root,src):
    for path,(before,after,old,new) in PATCHES.items():
        data=fixed(root,path,before)
        old,new=old.encode(),new.encode()
        require(data.count(old)==1 and old.count(b'\n')==new.count(b'\n'),'line-stable source anchor '+path)
        result=data.replace(old,new)
        require(blob(result)==after,'reviewed patched source drift '+path)
        (root/path).write_bytes(result)
        print('ISO_SUBTITLE_PATCH',path,before,after,flush=True)
    for folder,name in ((DS,'ProgressiveIsoCache.java'),(CM,'SubtitleOffsets.java')):
        with (root/folder/name).open('xb') as out:
            out.write(fixed(src,DIR+name,FILES[name]))

def adopt(src,root,work,aars,env,deadline,producer):
    preflight(src)
    require(all(sha(aars[n])==v for n,v in BASE.items()),'same-run exact AAR prerequisites')
    require(fixed(root,'LICENSE-TV-GPL-3.0.md','f288702d2fa16d3cdf0035b15a9fcbc552cd88e7')
            ==fixed(src,'LICENSE.md','f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'),'GPL source license absent')
    ops=helper(src,'migration/adopt-audio-source-port.py','c822938157278258e33a7e84fde16676d9083d5b')
    ports=helper(src,'migration/adopt-media-source-ports.py','2290619557e792a03ff92d02db5d63da33afacbe')
    before={n:ops['archive'](aars[n]) for n in BASE}
    others={n:sha(p) for n,p in aars.items() if n not in BASE}
    install(root,src)
    producer['run_step']('iso-subtitle-real-aar-assemble',
        ports['command'](env)+[':lib-common:assembleRelease',':lib-datasource:assembleRelease'],
        root,env,work/'logs',deadline,600)
    for name in BASE:
        module=root/'libraries'/name.removeprefix('lib-')
        files=[p for p in module.rglob(name+'-release.aar') if 'outputs' in p.parts]
        require(files==[aars[name]],'rebuilt AAR identity '+name)
        after=ops['archive'](aars[name])
        ops['delta'](before[name][1],after[1],ADDED[name],REPLACED[name])
        ports['report_class_delta']('iso-subtitle-port',name,before[name],after)
        print('ISO_SUBTITLE_REAL_AAR',name,aars[name].stat().st_size,sha(aars[name]),flush=True)
    require(all(sha(aars[n])==v for n,v in others.items()),'unrelated AAR changed')
    shas={n:sha(p) for n,p in aars.items()}
    folder=work/'actual-subtitle-offset-contract'
    folder.mkdir()
    jar=folder/'common.jar'
    with ZipFile(aars['lib-common']) as z:
        require(z.namelist().count('classes.jar')==1,'actual common AAR class jar')
        jar.write_bytes(z.read('classes.jar'))
    test=folder/'SubtitleOffsetsContract.java'
    test.write_bytes(fixed(src,DIR+test.name,FILES[test.name]))
    classes=folder/'classes'
    classes.mkdir()
    step=producer['run_step']
    step('subtitle-offset-actual-aar-javac',['javac','--release','21','-cp',jar,'-d',classes,test],
         folder,env,work/'logs',deadline,60)
    step('subtitle-offset-actual-aar-jvm',['java','-cp',str(classes)+':'+str(jar),
        'androidx.media3.common.text.SubtitleOffsetsContract'],folder,env,work/'logs',deadline,60)
    require((work/'logs/subtitle-offset-actual-aar-jvm.log').read_text().splitlines()==
            ['PASS_SUBTITLE_OFFSETS_ACTUAL_AAR_VALUE_CONTRACT 49'],'offset JVM results')
    require(shas=={n:sha(p) for n,p in aars.items()},'AAR changed during JVM contract')
    print('PASS_ISO_SUBTITLE_STRICT_AAR_DELTA_AND_VALUE_JVM',2,2,len(others),
          'ANDROID_CACHE_AND_HOST_JUNIT_REQUIRED',flush=True)
    return {'shas':shas,'added':set().union(*ADDED.values())}

def configure_tests(src,root):
    for name,(clazz,cases) in TESTS.items():
        module=root/'libraries'/name.removeprefix('lib-')
        gradle=module/'build.gradle.kts'
        text=gradle.read_text()
        # Reuse the existing mandatory PCM common test model when configured.
        if name!='lib-common' or 'AUDIO_PCM_RELEASE_UNIT_TEST_BUILDER_ENABLED' not in text:
            require('testImplementation(' not in text,'unexpected existing test configuration '+name)
            with gradle.open('a',encoding='utf-8') as out:
                out.write("""
dependencies {
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
}
val fingmiIsoSubtitleComponents = extensions.getByType(com.android.build.api.variant.AndroidComponentsExtension::class.java)
fingmiIsoSubtitleComponents.beforeVariants(fingmiIsoSubtitleComponents.selector().withBuildType("release")) { builder ->
    val unit = requireNotNull((builder as? com.android.build.api.variant.HasHostTestsBuilder)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE))
    unit.enable = true
    println("ISO_SUBTITLE_RELEASE_UNIT_TEST_BUILDER_ENABLED")
}
fingmiIsoSubtitleComponents.onVariants(fingmiIsoSubtitleComponents.selector().withBuildType("release")) { variant ->
    check((variant as? com.android.build.api.variant.HasHostTests)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE) != null)
    println("ISO_SUBTITLE_RELEASE_UNIT_TEST_MODEL_PRESENT")
}
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    systemProperty("robolectric.offline", "true")
    systemProperty("robolectric.dependency.dir", requireNotNull(System.getenv("FINGMI_ROBOLECTRIC_SDK_DIR")))
}
""")
        dest=module/'src/test/java'/(clazz.replace('.','/')+'.java')
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('xb') as out:
            out.write(fixed(src,DIR+dest.name,FILES[dest.name]))
    host=next(p for p in HOST if p.endswith('SubtitleOffsetUtil.java'))
    dest=root/'libraries/common/src/test/java'/host.removeprefix('app/src/main/java/')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('xb') as out:
        out.write(fixed(src,host,HOST[host]))

def verify(src,root,work,aars,env,deadline,producer,state):
    require(state and state['shas']=={n:sha(p) for n,p in aars.items()},'same-run port AAR changed')
    require(env.get('FINGMI_ROBOLECTRIC_SDK_DIR'),'fixed SDK absent; mandatory ISO cache/offset tests NOT_RUN')
    deps=helper(src,'migration/prepare-gradle-deps.py','651d634ac0565d781fa525f06d802d52b453c6c1')
    ports=helper(src,'migration/adopt-media-source-ports.py','2290619557e792a03ff92d02db5d63da33afacbe')
    test_env=deps['offline_test_environment'](env)
    configure_tests(src,root)
    for name,(clazz,cases) in TESTS.items():
        producer['run_step']('iso-subtitle-junit-'+name,
            ports['command'](test_env)+[':'+name+':testReleaseUnitTest','--tests',clazz],
            root,test_env,work/'logs',deadline,600)
        deps['verify_sdk'](env)
        reports=list((root/'libraries'/name.removeprefix('lib-')).rglob('TEST-'+clazz+'.xml'))
        require(len(reports)==1,'missing/ambiguous actual JUnit report '+clazz)
        report=ET.parse(reports[0]).getroot()
        rows=report.findall('testcase')
        require(int(report.get('tests','0'))==len(rows)==len(cases)
                and all(int(report.get(k,'0'))==0 for k in ('errors','failures','skipped'))
                and {c.get('name') for c in rows}==cases
                and all(c.get('classname')==clazz and all(c.find(k) is None for k in ('error','failure','skipped')) for c in rows),
                'actual test case/result drift '+clazz)
        print('PASS_ISO_SUBTITLE_ACTUAL_JUNIT',clazz,len(rows),flush=True)
    require(state['shas']=={n:sha(p) for n,p in aars.items()},'port AAR changed during test')
    print('PASS_ISO_SUBTITLE_SOURCE_ADOPTION_NO_NAVIGATION_RENDERING_OR_DEVICE_CLOSURE',flush=True)
