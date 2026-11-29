#!/usr/bin/env python3
"""Prepare fixed dependencies in the normal Gradle cache, before native work.

No mirrors, cache metadata fabrication, dependency substitutions or credentials.
Gradle resolves the original Maven coordinates with its own repository metadata.
After 429, online resolution stops for the entire candidate.
"""
import concurrent.futures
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
ACTUAL_RUNTIME = 'releaseUnitTestRuntimeClasspath'
ACTUAL_COMPILE = 'releaseUnitTestCompileClasspath'
SDK_CONFIGS = ('fingmiSdk28Warm', 'fingmiSdk36Warm')
ACTUAL_TASK = ':lib-common:prepareFixedDependencies'
GUAVA_MODULE = 'com.google.guava:guava'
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

VARIANT_MISMATCH = re.compile(r'No matching variant of |Cannot choose between (?:the following )?variants|Multiple incompatible variants', re.I)


def classify(log):
    # Never classify a compile/test/identity failure as a retryable download.
    if RATE.search(log) or re.search(r'Received status code 429\b|HTTP (?:status )?429\b', log, re.I):
        return 'RATE_LIMIT'
    if VARIANT_MISMATCH.search(log):
        return 'VARIANT_MISMATCH'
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
             ('No matching variant of com.google.guava:guava:33.4.8-jre was found.','VARIANT_MISMATCH'),
             ('Cannot choose between the following variants of x','VARIANT_MISMATCH'),
             ('No cached version of x\nNo matching variant of y','VARIANT_MISMATCH'),
             (origin+'502\nNo matching variant of y','VARIANT_MISMATCH'),
             ('No matching variant of y\n'+origin+'429','RATE_LIMIT'),
             ('java.lang.AssertionError: invalid class','OTHER_FAILURE'),
             ("Could not GET 'https://untrusted.invalid/x'. Received status code 502",'OTHER_FAILURE'))
    require(all(classify(raw) == expected for raw, expected in cases), 'retry classifier selftest')
    print('PASS_FIXED_DEPENDENCY_RETRY_CLASSIFIER',len(cases),flush=True)

def attempt(root, env, label, offline, deadline, task='prepareFixedDependencies'):
    timeout=min(240,int(deadline-time.monotonic()))
    require(timeout>0,'dependency preparation deadline before '+label)
    target = root / 'resolved.json'
    if target.exists():
        require(target.is_file() and not target.is_symlink(), 'resolution manifest collision')
        target.unlink()
    log = root / (label + '.log')
    command = ['bash','gradlew','--no-daemon','--no-configuration-cache','--console=plain',
               '--max-workers=1','-Dorg.gradle.java.home='+env['JAVA_HOME'],
               '-Dorg.gradle.jvmargs=-Xmx1024m' if task == 'prepareFixedDependencies'
               else '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if offline:
        command.append('--offline')
    command.append(task)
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
    detected=classify(raw)
    reason='PASS' if rc==0 else detected if detected=='RATE_LIMIT' else 'TIMEOUT' if rc==124 else detected
    if detected=='RATE_LIMIT':
        env['FINGMI_GRADLE_OFFLINE']='1'
        print('GRADLE_OFFLINE_AFTER_RATE_LIMIT',flush=True)
        # Preserve the actual matching Maven Central diagnostic for the frozen
        # receipt and throttle_maven(), even when it occurred outside the tail.
        for match in list(RATE.finditer(raw))[:1]:
            print(match.group(),flush=True)
    if rc and VARIANT_MISMATCH.search(raw):
        # Preserve at least one actual, redacted variant diagnostic even if
        # Gradle's detailed variant list is outside the bounded tail.
        for line in raw.splitlines():
            if VARIANT_MISMATCH.search(line):
                print('FIXED_DEPENDENCY_VARIANT_MISMATCH',label,
                      line.replace(str(root),'<dependency-project>').replace(str(Path.home()),'<home>')[:600],flush=True)
                break
    if rc:
        for line in raw.splitlines()[-55:]:
            print('DEPENDENCY_ATTEMPT_DETAIL',line.replace(str(root),'<dependency-project>').replace(str(Path.home()),'<home>'),flush=True)
    print('FIXED_DEPENDENCY_RESULT',label,rc,reason,flush=True)
    return rc,reason

def inventory(root,env,expected):
    data=json.loads((root/'resolved.json').read_text(encoding='utf-8'))
    rows=data['rows'] if isinstance(data,dict) else data
    cache=Path(env.get('GRADLE_USER_HOME',str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'
    result={}
    for row in rows:
        group,artifact,version=row['coordinate'].split(':')
        require(all(re.fullmatch(r'[A-Za-z0-9_.+-]+',s) for s in (group,artifact,version)),
                'unexpected dependency coordinate')
        path=Path(row['file'])
        require(path.is_file() and path.resolve()==path and path.is_relative_to(cache),
                'resolved artifact is not in normal Gradle cache')
        parts=path.relative_to(cache).parts
        # Guava's genuine Gradle metadata publishes both variants, including
        # a cross-version relative artifact URL. Allow only that exact pair
        # when the *resolved* variant declares the corresponding environment.
        versions={version}
        if row.get('coordinate','').startswith(GUAVA_MODULE+':'):
            match=re.fullmatch(r'([0-9]+\.[0-9]+\.[0-9]+)-(jre|android)',version)
            if match:
                flavor={'standard-jvm':'jre','android':'android'}.get(
                    row.get('attributes',{}).get('org.gradle.jvm.environment'))
                require(flavor is not None and path.name=='guava-'+match[1]+'-'+flavor+'.jar',
                        'selected Guava variant/artifact disagreement')
                versions.add(match[1]+'-'+flavor)
        require(len(parts)==5 and parts[:2]==(group,artifact) and parts[2] in versions and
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

def actual_inventory(root,env,expected,include_sdks=True):
    data=json.loads((root/'resolved.json').read_text(encoding='utf-8'))
    names={ACTUAL_COMPILE,ACTUAL_RUNTIME}|(set(SDK_CONFIGS) if include_sdks else set())
    require(isinstance(data,dict) and set(data)=={'consumers','rows'} and
            set(data['consumers'])==names and {row['configuration'] for row in data['rows']}==names,
            'actual host-test configuration closure drift')
    rows=inventory(root,env,expected)
    graph={'consumers':{},'artifacts':[]}
    for name in sorted(names):
        attributes=data['consumers'][name]
        require(isinstance(attributes,dict) and all(isinstance(k,str) and isinstance(v,str)
                for k,v in attributes.items()), 'consumer attribute shape')
        graph['consumers'][name]=attributes
        if name in (ACTUAL_COMPILE,ACTUAL_RUNTIME):
            usage='java-api' if name==ACTUAL_COMPILE else 'java-runtime'
            require(attributes.get('org.gradle.usage')==usage,'actual test consumer usage drift '+name)
            print('ACTUAL_MEDIA_TEST_CONSUMER',name,json.dumps(attributes,sort_keys=True),flush=True)
    for row in data['rows']:
        key=(row['coordinate'],Path(row['file']).name)
        size,sha,_=rows[key]
        require(isinstance(row['variant'],str) and isinstance(row['attributes'],dict),
                'resolved variant shape')
        if row['configuration'] in (ACTUAL_COMPILE,ACTUAL_RUNTIME):
            graph['artifacts'].append({'configuration':row['configuration'],'coordinate':key[0],
                'filename':key[1],'variant':row['variant'],'attributes':row['attributes'],
                'bytes':size,'sha256':sha})
    runtime=[row for row in graph['artifacts'] if row['configuration']==ACTUAL_RUNTIME]
    require(all(sum(row['coordinate']==coord for row in runtime)==1 for coord in (ROBO,NATIVE,JUNIT)),
            'actual runtime does not contain fixed Robolectric/JUnit/native dependency')
    guava=[row for row in runtime if row['coordinate'].startswith(GUAVA_MODULE+':')]
    require(len(guava)==1 and guava[0]['attributes'].get('org.gradle.jvm.environment') in
            ('standard-jvm','android'),'actual runtime Guava selection absent or ambiguous')
    print('ACTUAL_MEDIA_TEST_GUAVA_RUNTIME',json.dumps(guava[0],sort_keys=True),flush=True)
    graph['artifacts'].sort(key=lambda row:json.dumps(row,sort_keys=True))
    # Compare only actual test configurations; SDK configurations have their
    # own exact artifact identities and remain outside the actual PCM graph.
    graph['consumers']={name:graph['consumers'][name] for name in (ACTUAL_COMPILE,ACTUAL_RUNTIME)}
    return rows,graph


def resolve(root,env,label,expected,task='prepareFixedDependencies',actual=False,offline_only=False):
    deadline=time.monotonic()+(300 if label=='node-nanohttpd' else 420)
    read=(lambda: actual_inventory(root,env,expected)) if actual else (lambda: inventory(root,env,expected))
    # The actual Android project may have cold AGP/build-logic plugin metadata
    # before a configuration can exist. Prepare that exact fixed graph once
    # online (normal Gradle cache) when permitted, then prove offline replay.
    # If already limited, only attempt offline. The proven Node path keeps
    # its original cache-first behavior.
    if offline_only or not actual or limited(env):
        rc,reason=attempt(root,env,label+'-cache',True,deadline,task)
        if rc==0:
            result=read()
            print('PASS_FIXED_DEPENDENCIES_OFFLINE',label,len(result[0] if actual else result),flush=True)
            return result
        require(not offline_only and reason=='CACHE_MISS' and not limited(env),
                label+' cannot prepare online: '+reason)
    require(not limited(env),'rate limit before fixed preparation')
    rc,reason=attempt(root,env,label+'-prepare',False,deadline,task)
    if rc and reason=='TRANSIENT_CENTRAL' and not limited(env):
        # One bounded retry for gateway failure only; no retries for 429/503,
        # authentication, checksum, metadata, source or test failures.
        print('FIXED_DEPENDENCY_RETRY_ONCE',label,'CENTRAL_502_504_WAIT_30S',flush=True)
        require(deadline-time.monotonic()>35,'insufficient retry budget')
        time.sleep(30)
        require(not limited(env),'rate limit before retry')
        rc,reason=attempt(root,env,label+'-retry',False,deadline,task)
    require(rc==0,label+' preparation failed: '+reason)
    online=read()
    rc,reason=attempt(root,env,label+'-offline-verify',True,deadline,task)
    require(rc==0,label+' offline replay failed: '+reason)
    offline=read()
    require(online==offline,label+' resolved artifacts or selected variants changed during offline replay')
    print('PASS_FIXED_DEPENDENCIES_OFFLINE',label,len(offline[0] if actual else offline),flush=True)
    return offline

def project(root,kind):
    (root/'settings.gradle').write_text("rootProject.name = 'fingmi-fixed-dependencies'\n",encoding='utf-8')
    # Same repository identities as the actual fixed builds. No mavenLocal or
    # alternate host. For Node the only target is Central's fixed NanoHTTPD.
    require(kind=='node','detached warm-up permitted only for proven Node coordinate')
    repositories='mavenCentral()'
    configurations={'runtimeWarm':[NODE]}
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

def configure_pcm_runtime(root):
    path = root / 'libraries/common/build.gradle.kts'
    text = path.read_text(encoding='utf-8')
    require('testImplementation(' not in text and 'fingmiPcmComponents' not in text,
            'unexpected common test model')
    # The existing pinned Media3 catalog already provides JUnit 4.13.2 and
    # Robolectric 4.16. Only the disposable common module gets these test deps.
    with path.open('a', encoding='utf-8') as out:
        out.write("""
dependencies {
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
}
val fingmiPcmComponents = extensions.getByType(com.android.build.api.variant.AndroidComponentsExtension::class.java)
fingmiPcmComponents.beforeVariants(fingmiPcmComponents.selector().withBuildType("release")) { builder ->
    val unit = requireNotNull((builder as? com.android.build.api.variant.HasHostTestsBuilder)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE))
    unit.enable = true
    println("AUDIO_PCM_RELEASE_UNIT_TEST_BUILDER_ENABLED")
}
fingmiPcmComponents.onVariants(fingmiPcmComponents.selector().withBuildType("release")) { variant ->
    check((variant as? com.android.build.api.variant.HasHostTests)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE) != null)
    println("AUDIO_PCM_RELEASE_UNIT_TEST_MODEL_PRESENT")
}
""")



def install_actual_probe(root,include_sdks):
    """Read the actual AGP consumer, not a hand-made Robolectric graph."""
    script=root/'fingmi-actual-test-runtime.gradle'
    require(not script.exists(),'actual runtime probe collision')
    text="""import groovy.json.JsonOutput
import org.gradle.api.artifacts.component.ModuleComponentIdentifier
import org.gradle.api.attributes.Usage
import org.gradle.api.attributes.Category
import org.gradle.api.attributes.LibraryElements
import org.gradle.api.attributes.Bundling
import org.gradle.api.attributes.java.TargetJvmEnvironment
import org.gradle.api.attributes.java.TargetJvmVersion

def names = ['releaseUnitTestCompileClasspath', 'releaseUnitTestRuntimeClasspath']
"""
    if include_sdks:
        # These are standalone, nontransitive Android SDK test resources, not
        # an alternative runtime graph. Their fixed coordinates are unchanged.
        for name,coord in zip(SDK_CONFIGS,SDKS):
            text+="""
configurations.create('%s') {
    canBeConsumed = false
    canBeResolved = true
    transitive = false
    attributes {
        attribute(Usage.USAGE_ATTRIBUTE, objects.named(Usage, Usage.JAVA_RUNTIME))
        attribute(Category.CATEGORY_ATTRIBUTE, objects.named(Category, Category.LIBRARY))
        attribute(LibraryElements.LIBRARY_ELEMENTS_ATTRIBUTE, objects.named(LibraryElements, LibraryElements.JAR))
        attribute(Bundling.BUNDLING_ATTRIBUTE, objects.named(Bundling, Bundling.EXTERNAL))
        attribute(TargetJvmEnvironment.TARGET_JVM_ENVIRONMENT_ATTRIBUTE,
                  objects.named(TargetJvmEnvironment, TargetJvmEnvironment.STANDARD_JVM))
        attribute(TargetJvmVersion.TARGET_JVM_VERSION_ATTRIBUTE, 21)
    }
}
dependencies.add('%s','%s')
names.add('%s')
"""%(name,name,coord,name)
    text+="""
def attributesOf = { container ->
    container.keySet().collectEntries { attr ->
        [(attr.name): String.valueOf(container.getAttribute(attr))]
    }
}
tasks.register('prepareFixedDependencies') {
    doLast {
        def rows = []
        def consumers = [:]
        names.each { name ->
            def conf = configurations.getByName(name)
            if (!conf.canBeResolved) throw new GradleException('Actual test configuration cannot resolve: ' + name)
            consumers[name] = attributesOf(conf.attributes)
            // Same public artifact-view API used by the proven Node check.
            // Filter project components, not module metadata or variants.
            def view = conf.incoming.artifactView {
                componentFilter { id -> id instanceof ModuleComponentIdentifier }
            }
            view.artifacts.artifacts.each { artifact ->
                def id = artifact.id.componentIdentifier
                rows.add([configuration: name, coordinate: id.group + ':' + id.module + ':' + id.version,
                          file: artifact.file.canonicalPath, variant: artifact.variant.displayName,
                          attributes: attributesOf(artifact.variant.attributes)])
            }
        }
        rootProject.file('resolved.json').text = JsonOutput.toJson([consumers: consumers, rows: rows])
    }
}
"""
    script.write_text(text,encoding='utf-8')
    with (root/'libraries/common/build.gradle.kts').open('a',encoding='utf-8') as out:
        out.write('\napply(from = rootProject.file("fingmi-actual-test-runtime.gradle"))\n')


def cached_sdk_inputs(env):
    # Only the existing normal Gradle cache can be considered. No cache
    # seeding, artifact import, alternate Maven endpoint or online probe.
    cache=Path(env.get('GRADLE_USER_HOME',str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'
    result={}
    absent=[]
    for coord in SDKS:
        group,artifact,version=coord.split(':')
        name=artifact+'-'+version+'.jar'
        paths=list((cache/group/artifact/version).glob('*/'+name))
        if not paths:
            absent.append(coord)
            print('FIXED_ROBOLECTRIC_SDK_CACHE_ABSENT',coord,flush=True)
            continue
        require(len(paths)==1,'ambiguous existing SDK cache entry '+coord)
        path=paths[0]
        require(path.is_file() and path.resolve()==path and path.stat().st_size>0 and
                re.fullmatch(r'[0-9a-f]{40}',path.parent.name) and digest(path,'sha1')==path.parent.name,
                'existing SDK cache identity invalid '+coord)
        result[coord]=(path.stat().st_size,digest(path),path)
        print('FIXED_ROBOLECTRIC_SDK_CACHE_CANDIDATE',coord,result[coord][0],result[coord][1],
              'OFFLINE_METADATA_RESOLUTION_REQUIRED',flush=True)
    require(not absent,'fixed instrumented SDK cache unavailable; online download deferred: '+','.join(absent))
    return result


def prepare_robolectric(src,env,owned,cache_only=False):
    # An explicitly selected cache-only full run may not request either big
    # instrumented SDK JAR from the network. If missing, the mandatory test
    # gate remains red, but independent media work can proceed.
    cached=cached_sdk_inputs(env) if cache_only else None
    media=runpy.run_path(str(fixed(src,'migration/build-media-java.py',MEDIA_HELPER)))
    plan=json.loads(fixed(src,'migration/media-java-source.json',MEDIA_PLAN).read_bytes())
    selected=plan['files']
    require(plan['repository']=='FongMi/media' and plan['commit']==media['REF'] and
            plan['tree']=='b7a4d78a2168bd5065034d37a242b7e51785ea4e' and
            len(selected)==302 and len({row['path'] for row in selected})==302 and
            all(media['source_allowed'](row['path']) for row in selected),
            'fixed Media3 common test project closure drift')
    with tempfile.TemporaryDirectory(prefix='robolectric-deps-',dir=owned) as tmp:
        root=Path(tmp)
        acquisition=time.monotonic()+300
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for i in range(0,len(selected),4):
                require(time.monotonic()<acquisition,'fixed test project source deadline')
                list(pool.map(lambda row:media['retrieve'](root,row),selected[i:i+4]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                =={row['path'] for row in selected} and
                blob((root/'LICENSE').read_bytes())==plan['license_blob'],'fixed source/license closure')
        catalog=(root/'gradle/libs.versions.toml').read_text(encoding='utf-8')
        require('robolectricVersion = "4.16"' in catalog and 'junitVersion = "4.13.2"' in catalog,
                'fixed Media3 test catalog drift')
        media['configure'](root,plan,src/'migration/DanmakuTimelineSnapshotTest.java')
        configure_pcm_runtime(root)
        install_actual_probe(root,True)
        rows,graph=resolve(root,env,'robolectric-runtime',(ROBO,NATIVE,JUNIT,*SDKS),
                           task=ACTUAL_TASK,actual=True,offline_only=cache_only)
        if cached is not None:
            require(all(rows.get((coord,path.name))==(size,sha,path)
                        for coord,(size,sha,path) in cached.items()),
                    'offline resolved SDK differs from existing verified cache entry')
            print('PASS_EXISTING_FIXED_SDK_CACHE_OFFLINE_REPLAY',len(cached),flush=True)
        with (owned/'actual-common-test-graph.json').open('x',encoding='utf-8') as out:
            json.dump(graph,out,sort_keys=True)
        print('PASS_ACTUAL_MEDIA3_TEST_CONFIGURATION_PREPARED_OFFLINE',len(graph['artifacts']),flush=True)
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

def verify_actual_pcm_graph(root,env,deadline):
    verify_sdk(env)
    test_env=dict(env,FINGMI_GRADLE_OFFLINE='1')
    expected_path=Path(env['FINGMI_ROBOLECTRIC_SDK_DIR']).parent/'actual-common-test-graph.json'
    expected=json.loads(expected_path.read_text(encoding='utf-8'))
    install_actual_probe(root,False)
    rc,reason=attempt(root,test_env,'actual-common-graph-offline',True,deadline,ACTUAL_TASK)
    require(rc==0,'actual PCM runtime configuration offline failed: '+reason)
    _,actual=actual_inventory(root,test_env,(ROBO,NATIVE,JUNIT),include_sdks=False)
    if actual!=expected:
        for name in (ACTUAL_COMPILE,ACTUAL_RUNTIME):
            if actual['consumers'][name]!=expected['consumers'][name]:
                print('ACTUAL_MEDIA_TEST_CONSUMER_DRIFT',name,json.dumps(
                    {'prepared':expected['consumers'][name],'actual':actual['consumers'][name]},
                    sort_keys=True),flush=True)
        before={json.dumps(row,sort_keys=True) for row in expected['artifacts']}
        after={json.dumps(row,sort_keys=True) for row in actual['artifacts']}
        for row in sorted(before-after):
            print('ACTUAL_MEDIA_TEST_PREPARED_ONLY',row,flush=True)
        for row in sorted(after-before):
            print('ACTUAL_MEDIA_TEST_SAME_RUN_ONLY',row,flush=True)
        raise RuntimeError('actual same-run PCM external test graph differs from prepared graph')
    print('PASS_ACTUAL_PCM_TEST_GRAPH_IDENTICAL_TO_PREPARED',len(actual['artifacts']),flush=True)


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
