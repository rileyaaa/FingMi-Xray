#!/usr/bin/env python3
"""Prepare fixed dependencies in the normal Gradle cache, before native work.

No mirrors, cache metadata fabrication, dependency substitutions or credentials.
Gradle resolves the original Maven coordinates with its own repository metadata.
After 429, online resolution stops for the entire candidate.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import subprocess
import tempfile
import time

NODE = 'org.nanohttpd:nanohttpd:2.3.1'
ROBO = 'org.robolectric:robolectric:4.16'
NATIVE = 'org.robolectric:nativeruntime-dist-compat:1.0.18'
JUNIT = 'junit:junit:4.13.2'
# Robolectric 4.16 DefaultSdkProvider (469ef9ea...) uses i7. The tests use
# SDK28; the same version may lazily load its latest compile-time SDK36.
SDKS = ('org.robolectric:android-all-instrumented:9-robolectric-4913185-2-i7',
        'org.robolectric:android-all-instrumented:16-robolectric-13921718-i7')
MEDIA_HELPER = 'acd1a17a7bf85c05d530950366e7ba16ffef3e54'
MEDIA_PLAN = '60ab9031f281f04d805323e8f396603d3b02e3bb'
TV_CATALOG = 'ffe897ef8fb96cc9e722893100d404fa66b186ce'
WRAPPER = ('gradlew', 'gradle/wrapper/gradle-wrapper.jar',
           'gradle/wrapper/gradle-wrapper.properties')
RATE = re.compile(r"Could not (?:GET|HEAD) 'https://repo\.maven\.apache\.org/maven2/[^'\r\n]+'\. Received status code 429(?: from server: Too Many Requests)?")
CACHE_MISS = re.compile(r'No cached (?:version|resource)|not available for offline mode|no cached version|No cached version', re.I)
TRANSIENT = re.compile(r"Could not (?:GET|HEAD) 'https://repo\.maven\.apache\.org/maven2/[^'\r\n]+'\. Received status code (?:502|504)\b")

def require(ok, why):
    if not ok:
        raise RuntimeError('fixed Gradle dependencies: ' + why)

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def fixed(src, name, oid):
    path = src / name
    require(path.is_file() and path.resolve() == path and blob(path.read_bytes()) == oid,
            'fixed source drift ' + name)
    return path

def digest(path, algorithm='sha256'):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()

def limited(env):
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        return True
    folder = env.get('FINGMI_CI_LOG_DIR')
    if folder:
        path = Path(folder) / 'ac-run.log'
        if not path.is_file() or path.is_symlink() or path.stat().st_size >= 16*1024*1024:
            return True
        raw=path.read_text(encoding='utf-8',errors='replace')
        if RATE.search(raw) or re.search(r'(?m)^GRADLE_OFFLINE_AFTER_RATE_LIMIT$',raw):
            env['FINGMI_GRADLE_OFFLINE'] = '1'
            return True
    return False

def classify(log):
    # Never classify a compile/test/identity failure as a retryable download.
    if RATE.search(log) or re.search(r'Received status code 429\b|HTTP (?:status )?429\b', log, re.I):
        return 'RATE_LIMIT'
    if CACHE_MISS.search(log):
        return 'CACHE_MISS'
    if TRANSIENT.search(log):
        return 'TRANSIENT_CENTRAL'
    return 'OTHER_FAILURE'

def selftest():
    origin = "Could not GET 'https://repo.maven.apache.org/maven2/org/example/lib/1/lib-1.jar'. Received status code "
    cases = ((origin+'429 from server: Too Many Requests','RATE_LIMIT'),
             (origin+'502 from server: Bad Gateway','TRANSIENT_CENTRAL'),
             (origin+'504 from server: Gateway Timeout','TRANSIENT_CENTRAL'),
             (origin+'503 from server: Service Unavailable','OTHER_FAILURE'),
             ('No cached version of '+NODE+' available for offline mode.','CACHE_MISS'),
             ('No cached version of x\n'+origin+'429','RATE_LIMIT'),
             ('java.lang.AssertionError: invalid class','OTHER_FAILURE'),
             ("Could not GET 'https://untrusted.invalid/x'. Received status code 502",'OTHER_FAILURE'))
    require(all(classify(raw) == expected for raw, expected in cases), 'retry classifier selftest')
    print('PASS_FIXED_DEPENDENCY_RETRY_CLASSIFIER',len(cases),flush=True)

def attempt(root, env, label, offline, deadline):
    timeout=min(240,int(deadline-time.monotonic()))
    require(timeout>0,'dependency preparation deadline before '+label)
    target = root / 'resolved.json'
    if target.exists():
        require(target.is_file() and not target.is_symlink(), 'resolution manifest collision')
        target.unlink()
    log = root / (label + '.log')
    command = ['bash','gradlew','--no-daemon','--no-configuration-cache','--console=plain',
               '--max-workers=1','-Dorg.gradle.java.home='+env['JAVA_HOME'],
               '-Dorg.gradle.jvmargs=-Xmx1024m']
    if offline:
        command.append('--offline')
    command.append('prepareFixedDependencies')
    print('FIXED_DEPENDENCY_ATTEMPT',label,'offline' if offline else 'online',flush=True)
    with log.open('xb') as stream:
        p = subprocess.Popen(command,cwd=root,env=env,stdout=stream,stderr=subprocess.STDOUT,
                             start_new_session=True)
        try:
            rc=p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL)
            p.wait()
            rc=124
    require(log.stat().st_size < 8*1024*1024,'dependency log cap')
    raw=log.read_text(encoding='utf-8',errors='replace')
    reason='PASS' if rc==0 else classify(raw)
    if reason=='RATE_LIMIT':
        env['FINGMI_GRADLE_OFFLINE']='1'
        print('GRADLE_OFFLINE_AFTER_RATE_LIMIT',flush=True)
        # Preserve the actual matching Maven Central diagnostic for the frozen
        # receipt and throttle_maven(), even when it occurred outside the tail.
        for match in list(RATE.finditer(raw))[:1]:
            print(match.group(),flush=True)
    if rc:
        for line in raw.splitlines()[-55:]:
            print('DEPENDENCY_ATTEMPT_DETAIL',line.replace(str(root),'<dependency-project>').replace(str(Path.home()),'<home>'),flush=True)
    print('FIXED_DEPENDENCY_RESULT',label,rc,reason,flush=True)
    return rc,reason

def inventory(root,env,expected):
    data=json.loads((root/'resolved.json').read_text(encoding='utf-8'))
    cache=Path(env.get('GRADLE_USER_HOME',str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'
    result={}
    for row in data:
        group,artifact,version=row['coordinate'].split(':')
        require(all(re.fullmatch(r'[A-Za-z0-9_.+-]+',s) for s in (group,artifact,version)),
                'unexpected dependency coordinate')
        path=Path(row['file'])
        require(path.is_file() and path.resolve()==path and path.is_relative_to(cache),
                'resolved artifact is not in normal Gradle cache')
        parts=path.relative_to(cache).parts
        require(len(parts)==5 and parts[:3]==(group,artifact,version) and
                re.fullmatch(r'[0-9a-f]{40}',parts[3]) and digest(path,'sha1')==parts[3],
                'Gradle cache content identity mismatch '+row['coordinate'])
        key=(row['coordinate'],path.name)
        value=(path.stat().st_size,digest(path),path)
        require(key not in result or result[key]==value,'ambiguous resolved artifact')
        result[key]=value
    require(result and all(sum(k[0]==coord for k in result)==1 and
            all(k[0]==coord for k in result if k[0].rsplit(':',1)[0]==coord.rsplit(':',1)[0])
            for coord in expected),
            'fixed dependency closure incomplete or version drift')
    for coord in expected:
        key=next(k for k in result if k[0]==coord)
        size,sha,_=result[key]
        require(key[1]==coord.split(':')[1]+'-'+coord.split(':')[2]+'.jar' and size>0,
                'fixed artifact filename drift '+coord)
        print('FIXED_DEPENDENCY_CACHE_ARTIFACT',coord,size,sha,flush=True)
    return result

def resolve(root,env,label,expected):
    deadline=time.monotonic()+(300 if label=='node-nanohttpd' else 420)
    rc,reason=attempt(root,env,label+'-cache',True,deadline)
    if rc==0:
        result=inventory(root,env,expected)
        print('PASS_FIXED_DEPENDENCIES_OFFLINE',label,len(result),flush=True)
        return result
    require(reason=='CACHE_MISS' and not limited(env),
            label+' cannot prepare online: '+reason)
    rc,reason=attempt(root,env,label+'-prepare',False,deadline)
    if rc and reason=='TRANSIENT_CENTRAL' and not limited(env):
        # One bounded retry for gateway failure only; no retries for 429/503,
        # authentication, checksum, metadata, source or test failures.
        print('FIXED_DEPENDENCY_RETRY_ONCE',label,'CENTRAL_502_504_WAIT_30S',flush=True)
        require(deadline-time.monotonic()>35,'insufficient retry budget')
        time.sleep(30)
        require(not limited(env),'rate limit before retry')
        rc,reason=attempt(root,env,label+'-retry',False,deadline)
    require(rc==0,label+' preparation failed: '+reason)
    online=inventory(root,env,expected)
    rc,reason=attempt(root,env,label+'-offline-verify',True,deadline)
    require(rc==0,label+' offline replay failed: '+reason)
    offline=inventory(root,env,expected)
    require(online==offline,label+' resolved artifacts changed during offline replay')
    print('PASS_FIXED_DEPENDENCIES_OFFLINE',label,len(offline),flush=True)
    return offline

def project(root,kind):
    (root/'settings.gradle').write_text("rootProject.name = 'fingmi-fixed-dependencies'\n",encoding='utf-8')
    # Same repository identities as the actual fixed builds. No mavenLocal or
    # alternate host. For Node the only target is Central's fixed NanoHTTPD.
    repositories='google(); mavenCentral()' if kind=='robolectric' else 'mavenCentral()'
    configurations={
        'runtimeWarm': [ROBO,JUNIT], 'sdk28Warm':[SDKS[0]], 'sdk36Warm':[SDKS[1]]
    } if kind=='robolectric' else {'runtimeWarm':[NODE]}
    text='import groovy.json.JsonOutput\nrepositories { '+repositories+' }\n'
    for name,coords in configurations.items():
        text+="configurations.create('%s') { canBeConsumed = false; canBeResolved = true; transitive = %s; attributes { attribute(org.gradle.api.attributes.Usage.USAGE_ATTRIBUTE, objects.named(org.gradle.api.attributes.Usage, org.gradle.api.attributes.Usage.JAVA_RUNTIME)); attribute(org.gradle.api.attributes.Category.CATEGORY_ATTRIBUTE, objects.named(org.gradle.api.attributes.Category, org.gradle.api.attributes.Category.LIBRARY)) } }\n"%(name,'false' if name.startswith('sdk') else 'true')
        for coord in coords:
            text+="dependencies.add('%s', '%s')\n"%(name,coord)
    text+="""
tasks.register('prepareFixedDependencies') {
    doLast {
        def rows = []
        configurations.findAll { it.name.endsWith('Warm') }.each { conf ->
            conf.resolvedConfiguration.resolvedArtifacts.each { artifact ->
                def id = artifact.moduleVersion.id
                rows.add([coordinate: id.group + ':' + id.name + ':' + id.version,
                          file: artifact.file.canonicalPath])
            }
        }
        file('resolved.json').text = JsonOutput.toJson(rows)
    }
}
"""
    (root/'build.gradle').write_text(text,encoding='utf-8')
    (root/'gradle.properties').write_text('org.gradle.java.installations.auto-download=false\n'
        'org.gradle.java.installations.auto-detect=false\n',encoding='utf-8')

def prepare_node(src,prepared,env,owned):
    fixed(src,'nodejs/build.gradle','ce351d5dea5828a387bad7b61e9c52ffcc5912d1')
    catalog=fixed(src,'gradle/libs.versions.toml',TV_CATALOG).read_text(encoding='utf-8')
    require('nanohttpd = "2.3.1"' in catalog and
            'nanohttpd = { group = "org.nanohttpd", name = "nanohttpd", version.ref = "nanohttpd" }' in catalog,
            'Node fixed coordinate drift')
    with tempfile.TemporaryDirectory(prefix='node-deps-',dir=owned) as tmp:
        root=Path(tmp)
        for name in WRAPPER:
            target=root/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(prepared/name,target)
        require('gradle-9.7.1-bin.zip' in (root/WRAPPER[2]).read_text(encoding='utf-8') and
                'distributionSha256Sum=acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a' in (root/WRAPPER[2]).read_text(encoding='utf-8'),
                'Node wrapper drift')
        project(root,'node')
        rows=resolve(root,env,'node-nanohttpd',(NODE,))
        size,sha,_=next(v for k,v in rows.items() if k[0]==NODE)
        with (owned/'node.json').open('x',encoding='utf-8') as out:
            json.dump({'coordinate':NODE,'bytes':size,'sha256':sha},out)
    print('PASS_NODE_NANOHTTPD_PREPARED_FOR_FROZEN_OFFLINE_LANE',flush=True)

def prepare_robolectric(src,env,owned):
    media=runpy.run_path(str(fixed(src,'migration/build-media-java.py',MEDIA_HELPER)))
    plan=json.loads(fixed(src,'migration/media-java-source.json',MEDIA_PLAN).read_bytes())
    selected={r['path']:r for r in plan['files'] if r['path'] in (*WRAPPER,'gradle/libs.versions.toml')}
    require(set(selected)==set((*WRAPPER,'gradle/libs.versions.toml')) and
            plan['commit']==media['REF'],'Media3 wrapper/source plan drift')
    with tempfile.TemporaryDirectory(prefix='robolectric-deps-',dir=owned) as tmp:
        root=Path(tmp)
        for row in selected.values():
            media['retrieve'](root,row)
        catalog=(root/'gradle/libs.versions.toml').read_text(encoding='utf-8')
        require('robolectricVersion = "4.16"' in catalog and 'junitVersion = "4.13.2"' in catalog,
                'fixed Media3 test catalog drift')
        wrapper=root/WRAPPER[2]
        text=wrapper.read_text(encoding='utf-8')
        require('gradle-9.1.0-all.zip' in text and 'distributionSha256Sum=' not in text,
                'Media3 wrapper drift')
        wrapper.write_text(text+'\ndistributionSha256Sum='+media['GRADLE_SHA']+'\n',encoding='utf-8')
        project(root,'robolectric')
        rows=resolve(root,env,'robolectric-runtime',(ROBO,NATIVE,JUNIT,*SDKS))
        sdk=owned/'robolectric-sdk'
        sdk.mkdir()
        manifest={}
        for coord in SDKS:
            key=next(k for k in rows if k[0]==coord)
            size,sha,path=rows[key]
            target=sdk/key[1]
            shutil.copyfile(path,target)
            require(target.stat().st_size==size and digest(target)==sha,'SDK copy drift')
            manifest[key[1]]={'coordinate':coord,'bytes':size,'sha256':sha}
        (sdk/'manifest.json').write_text(json.dumps(manifest,sort_keys=True),encoding='utf-8')
        runtime={}
        for coord in (ROBO,NATIVE,JUNIT):
            key=next(k for k in rows if k[0]==coord)
            size,sha,path=rows[key]
            runtime[coord]={'name':key[1],'bytes':size,'sha256':sha,'cache_sha1':path.parent.name}
        (owned/'robolectric-runtime.json').write_text(json.dumps(runtime,sort_keys=True),encoding='utf-8')
        env['FINGMI_ROBOLECTRIC_SDK_DIR']=str(sdk)
        verify_sdk(env)
    print('PASS_ROBOLECTRIC_FIXED_RUNTIME_AND_LOCAL_SDK_PREPARED',flush=True)

def verify_sdk(env):
    sdk=Path(env['FINGMI_ROBOLECTRIC_SDK_DIR'])
    require(sdk.is_dir() and sdk.resolve()==sdk,'owned SDK directory drift')
    manifest=json.loads((sdk/'manifest.json').read_text(encoding='utf-8'))
    require({v['coordinate'] for v in manifest.values()}==set(SDKS) and len(manifest)==2 and
            {p.name for p in sdk.iterdir()}==set(manifest)|{'manifest.json'},'SDK closure drift')
    for name,row in manifest.items():
        coord=row['coordinate']
        require(name==coord.split(':')[1]+'-'+coord.split(':')[2]+'.jar','SDK name drift')
        p=sdk/name
        require(p.is_file() and p.resolve()==p and p.stat().st_size==row['bytes'] and
                digest(p)==row['sha256'],'local SDK identity drift')
    runtime=json.loads((sdk.parent/'robolectric-runtime.json').read_text(encoding='utf-8'))
    require(set(runtime)=={ROBO,NATIVE,JUNIT},'fixed runtime manifest closure')
    cache=Path(env.get('GRADLE_USER_HOME',str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'
    for coord,row in runtime.items():
        group,artifact,version=coord.split(':')
        require(row['name']==artifact+'-'+version+'.jar' and re.fullmatch(r'[0-9a-f]{40}',row['cache_sha1']),
                'runtime artifact metadata drift')
        path=cache/group/artifact/version/row['cache_sha1']/row['name']
        require(path.is_file() and path.resolve()==path and path.stat().st_size==row['bytes']
                and digest(path,'sha1')==row['cache_sha1'] and digest(path)==row['sha256'],
                'prepared runtime bytes drift '+coord)
    return sdk

def configure_node_verification(dst,owned,env):
    manifest=owned/'node.json'
    if manifest.is_file() and not manifest.is_symlink():
        row=json.loads(manifest.read_text(encoding='utf-8'))
        require(row['coordinate']==NODE and re.fullmatch(r'[0-9a-f]{64}',row['sha256'])
                and isinstance(row['bytes'],int) and row['bytes']>0,'Node preparation manifest drift')
        env['FINGMI_PREPARED_NANOHTTPD_SHA256']=row['sha256']
    else:
        env.pop('FINGMI_PREPARED_NANOHTTPD_SHA256',None)
        print('NODE_NANOHTTPD_PREPARED_MANIFEST_ABSENT_ACTUAL_OFFLINE_CHECK_REQUIRED',flush=True)
    # The actual Node runtime configuration, not just the detached warm-up,
    # must consume the fixed artifact. Keep this task in the scratch project.
    with (dst/'nodejs/build.gradle').open('a',encoding='utf-8') as out:
        out.write("""
tasks.register('fingmiVerifyPreparedNanohttpd') {
    doLast {
        def view = configurations.debugRuntimeClasspath.incoming.artifactView {
            componentFilter { id ->
                id instanceof org.gradle.api.artifacts.component.ModuleComponentIdentifier &&
                    id.group == 'org.nanohttpd' && id.module == 'nanohttpd'
            }
        }
        def selected = view.artifacts.artifacts
        if (selected.size() != 1) throw new GradleException('Missing or ambiguous actual Node NanoHTTPD artifact')
        def artifact = selected.iterator().next()
        def id = artifact.id.componentIdentifier
        if (id.version != '2.3.1' || artifact.file.name != 'nanohttpd-2.3.1.jar')
            throw new GradleException('Actual Node NanoHTTPD version drift')
        def bytes = artifact.file.bytes
        def sha1 = java.security.MessageDigest.getInstance('SHA-1').digest(bytes).encodeHex().toString()
        def sha256 = java.security.MessageDigest.getInstance('SHA-256').digest(bytes).encodeHex().toString()
        if (artifact.file.canonicalFile.parentFile.name != sha1)
            throw new GradleException('Actual Node Gradle cache SHA-1 drift')
        def prepared = System.getenv('FINGMI_PREPARED_NANOHTTPD_SHA256')
        if (prepared != null && prepared != sha256)
            throw new GradleException('Actual Node prepared SHA-256 drift')
        println('PASS_ACTUAL_NODE_NANOHTTPD_OFFLINE ' + bytes.length + ' ' + sha256)
    }
}
""")

def offline_test_environment(env):
    verify_sdk(env)
    return dict(env,FINGMI_GRADLE_OFFLINE='1')
