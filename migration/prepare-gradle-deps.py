#!/usr/bin/env python3
"""Prepare fixed dependencies in the normal Gradle cache, before native work.

No mirrors, cache metadata fabrication, dependency substitutions or credentials.
Gradle resolves the original Maven coordinates with its own repository metadata.
After unresolved 429, online resolution stops for the entire candidate.
Only the fixed pluginapi sidecars may retry once after a valid Retry-After.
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
import urllib.error
import urllib.request

NODE = 'org.nanohttpd:nanohttpd:2.3.1'
ROBO = 'org.robolectric:robolectric:4.16'
NATIVE = 'org.robolectric:nativeruntime-dist-compat:1.0.18'
JUNIT = 'junit:junit:4.13.2'
PLUGINAPI = 'org.robolectric:pluginapi:4.16'
ACTUAL_RUNTIME = 'releaseUnitTestRuntimeClasspath'
ACTUAL_COMPILE = 'releaseUnitTestCompileClasspath'
SDK_CONFIGS = ('fingmiSdk28Warm', 'fingmiSdk36Warm')
ACTUAL_TASK = ':lib-common:prepareFixedDependencies'
GUAVA_MODULE = 'com.google.guava:guava'
# Robolectric 4.16 DefaultSdkProvider (469ef9ea...) uses i7. The tests use
# SDK28; the same version may lazily load its latest compile-time SDK36.
SDKS = ('org.robolectric:android-all-instrumented:9-robolectric-4913185-2-i7',
        'org.robolectric:android-all-instrumented:16-robolectric-13921718-i7')
# Independent expected release digests, never derived from this runner's cache.
# SDK28/36: robolectric/robolectric-bazel 4930278330bf0595fdb5a2094fa6f1ab6866e241
# bazel/robolectric.bzl blob ab568a1fcb7b0d4ae9698197bd43a07261eafd7f.
# Robolectric 4.16/JUnit/native runtime: JetBrains/kotlin
# b38aa842d54804e9a1c608ccf826f4b3f91a34e4 gradle/verification-metadata.xml
# blob 8599fabafa924c3f3e534f122fdb28325c89e991 (SDK36 agrees).
PUBLISHED_SHA256 = {
    SDKS[0]: 'dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7',
    SDKS[1]: '16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec',
    JUNIT: '8e495b634469d64fb8acfa3495a065cbacc8a0fff55ce1e31007be4c16dc57d3',
    NATIVE: 'a6c34d92c990754e5aee076032a36f8e38fcacb5eb878ebe0a324509f3864eef',
    ROBO: 'd5b073aa051c88995a621e13c9c0d2afd1be835800d59c80d58c1dbfd8eca19b',
    PLUGINAPI: 'ffdb38f7d0a667e10d0609472ec13792018a69ccaf52c776166e03c61eae6428',
    'org.robolectric:annotations:4.16': '409f50354fc08b382a8fa8c42416438d3664d2cb4e63bf252022c875288fbf7a',
    'org.robolectric:junit:4.16': '2c9aca263f0c41b1f0452c88d28ad618e553325f0213ce75de42fb02dd5c0479',
    'org.robolectric:nativeruntime:4.16': '85c9c9763de195a166a2cfc88e8623b572bef92cb96f60342fcca3cbbd69ed25',
    'org.robolectric:plugins-maven-dependency-resolver:4.16': '60858ba0f8c21b2ca38aca7bf18b0fb39ebd10ddf80ef74777fac9ba8909880a',
    'org.robolectric:resources:4.16': '0d6abfd274d3c853a564ea23ce1c52d31d075281ae0e7d64bbbc1477b2ed7679',
    'org.robolectric:sandbox:4.16': '78462f9987db60b24283eebdf31a7f4d11487197f8508a2ea262aa5ca4bb0b18',
    'org.robolectric:shadowapi:4.16': '8502d044ab781668fc52eb8784dcacd50c54eaa819cf5cc5fbb1b8457c9931a6',
    'org.robolectric:shadows-framework:4.16': 'f3ddb731c95cb4663634355bed62932ec8f2c7a3daab876885a16b48e1530eda',
    'org.robolectric:utils:4.16': '51940c4668ed065101c8a932c6b8a7efa7b546fd5a8e98180f40ac3840b27428',
    'org.robolectric:utils-reflector:4.16': 'efa21dcd2d68b8f3e202580a141b5f338a33e194a46bcd33b70ddb9e6d5ad63d',
}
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

def gradle_sha1_directory(sha1):
    # Exact Gradle 9.1.0 AND 9.7.1 source:
    # GroupedAndNamedUniqueFileStore.java fd932ad496092067fbf0b5d0ec52bb107aa4d979
    # toPath() calls stripLeadingZeros(checksumService.sha1(file).toString()).
    require(re.fullmatch(r'[0-9a-f]{40}', sha1) and sha1 != '0'*40,
            'invalid full SHA-1')
    return sha1.lstrip('0')


def published_digest(coord):
    pin=PUBLISHED_SHA256.get(coord)
    require(not coord.startswith('org.robolectric:') or pin is not None,
            'unreviewed Robolectric release coordinate '+coord)
    return pin


def verify_cache_file(path,cache,coordinate,versions,pin,context=None,report=True):
    group,artifact,version=coordinate.split(':')
    require(path.is_file() and path.resolve()==path and path.is_relative_to(cache),
            'resolved artifact is not in normal Gradle cache '+coordinate)
    parts=path.relative_to(cache).parts
    size=path.stat().st_size
    sha1=digest(path,'sha1')
    sha256=digest(path)
    canonical=gradle_sha1_directory(sha1)
    layout=(len(parts)==5 and parts[:2]==(group,artifact)
            and parts[2] in versions and parts[3]==canonical)
    pinned=(pin is None or
            (path.name==artifact+'-'+version+'.jar' and sha256==pin))
    # Bounded cache-relative paths, never the runner home or request headers.
    if report and (coordinate==PLUGINAPI or len(canonical)!=40 or not layout or not pinned):
        print('FIXED_DEPENDENCY_CACHE_IDENTITY',json.dumps({
            'coordinate':coordinate,'configuration':(context or {}).get('configuration'),
            'variant':(context or {}).get('variant'),'relative_parts':list(parts),
            'bytes':size,'sha1':sha1,'expected_directory':canonical,
            'sha256':sha256,'expected_sha256':pin,
            'layout_match':layout,'published_pin_match':pinned},sort_keys=True),flush=True)
    require(layout,'Gradle cache content identity mismatch '+coordinate)
    require(size>0 and pinned,'independent published artifact identity mismatch '+coordinate)
    return size,sha256,path


def cache_identity_selftest():
    # Real content with a two-nibble zero prefix, not a mocked digest. The
    # canonical location must match Gradle exactly, not any short hex name.
    data=next(b for i in range(10000)
              if hashlib.sha1(b:=('fingmi-cache-fixture-'+str(i)).encode()).hexdigest().startswith('00'))
    sha1=hashlib.sha1(data).hexdigest()
    sha256=hashlib.sha256(data).hexdigest()
    coord='fixture:artifact:1'
    with tempfile.TemporaryDirectory(prefix='fingmi-cache-identity-') as tmp:
        cache=Path(tmp).resolve()
        def make(directory,content=data,name='artifact-1.jar',version='1'):
            p=cache/'fixture'/'artifact'/version/directory/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(content)
            return p
        good=make(sha1.lstrip('0'))
        require(len(good.parent.name)<40 and verify_cache_file(
            good,cache,coord,{'1'},sha256,report=False)==(len(data),sha256,good),
            'canonical leading-zero positive selftest')
        cases=((make(sha1),sha256,'Gradle cache content identity mismatch'),
               (make('f'+sha1.lstrip('0')),sha256,'Gradle cache content identity mismatch'),
               (make(sha1.lstrip('0'),name='other.jar'),sha256,'independent published artifact identity mismatch'),
               (make(sha1.lstrip('0'),version='2'),sha256,'Gradle cache content identity mismatch'),
               (good,'f'*64,'independent published artifact identity mismatch'))
        for path,pin,reason in cases:
            try:
                verify_cache_file(path,cache,coord,{'1'},pin,report=False)
            except RuntimeError as exc:
                require(reason in str(exc),'cache identity negative reason drift')
            else:
                raise RuntimeError('cache identity accepted invalid fixture')
        good.write_bytes(data+b'corrupt')
        try:
            verify_cache_file(good,cache,coord,{'1'},sha256,report=False)
        except RuntimeError as exc:
            require('Gradle cache content identity mismatch' in str(exc),'tamper reason drift')
        else:
            raise RuntimeError('cache identity accepted changed content')
        # A self-consistent cache path with different bytes is NOT a trusted
        # artifact: the independent SHA-256 must still reject it.
        changed=data+b'corrupt'
        forged=make(gradle_sha1_directory(hashlib.sha1(changed).hexdigest()),changed)
        try:
            verify_cache_file(forged,cache,coord,{'1'},sha256,report=False)
        except RuntimeError as exc:
            require('independent published artifact identity mismatch' in str(exc),'relock reason drift')
        else:
            raise RuntimeError('cache identity accepted self-consistent replacement')
        try:
            published_digest('org.robolectric:unreviewed:4.16')
        except RuntimeError as exc:
            require('unreviewed Robolectric release coordinate' in str(exc),'unknown release reason drift')
        else:
            raise RuntimeError('cache identity accepted unknown Robolectric release')
    print('PASS_GRADLE_CANONICAL_CACHE_AND_INDEPENDENT_PIN_SELFTEST',9,flush=True)


def pluginapi_sidecar_absent(exc,url):
    return exc.code==404 and exc.geturl()==url


def pluginapi_identity_matches(published,missing,actual_sha1,actual_sha256,resolved_sha256,cache_dir):
    return (actual_sha256==resolved_sha256==PUBLISHED_SHA256[PLUGINAPI] and
            cache_dir==gradle_sha1_directory(actual_sha1) and
            set(published).isdisjoint(missing) and
            set(published).union(missing)=={'sha1','sha256'} and
            all(value=={'sha1':actual_sha1,'sha256':actual_sha256}[algorithm]
                for algorithm,value in published.items()))


def pluginapi_retry_helper():
    src=Path(__file__).resolve().parent.parent
    return runpy.run_path(str(fixed(src,'migration/pluginapi-checksum-retry.py',
                                   'a6f694a7d83604ea70931d71c5d32c0d162e87a2')))


def verify_central_pluginapi(rows,env,deadline):
    # Only in the permitted online preparation lane; independent source pin
    # is required even offline. Do not download another jar, trust a local
    # checksum sidecar, accept redirects, or switch repositories.
    require(not limited(env),'rate limit before original pluginapi checksum read')
    name='pluginapi-4.16.jar'
    key=(PLUGINAPI,name)
    require(key in rows,'pluginapi original artifact missing')
    size,sha256,path=rows[key]
    retry=pluginapi_retry_helper()
    retry_available=True
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            raise RuntimeError('pluginapi checksum redirect rejected')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    published={}
    missing=[]
    for algorithm,length in (('sha1',40),('sha256',64)):
        require(not limited(env),'rate limit before original pluginapi checksum read')
        try:
            raw,retry_available=retry['read_sidecar'](
                opener,algorithm,env,deadline,retry_available,limited)
        except urllib.error.HTTPError as exc:
            print('FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP',PLUGINAPI,algorithm,exc.code,flush=True)
            raise
        if raw is None:
            missing.append(algorithm)
            continue
        require(0<len(raw)<=256,'published checksum response size')
        value=raw.decode('ascii').strip()
        match=re.fullmatch(r'([0-9a-fA-F]{'+str(length)+r'})(?:[ \t]+\*?'+re.escape(name)+r')?',value)
        require(match is not None,'published checksum response shape '+algorithm)
        published[algorithm]=match.group(1).lower()
    # A missing optional release sidecar is not a different artifact.
    # The exact JAR is independently pinned in JetBrains/kotlin
    # b38aa842d54804e9a1c608ccf826f4b3f91a34e4,
    # gradle/verification-metadata.xml (blob 8599fabafa924c3f3e534f122fdb28325c89e991).
    # Rehash the resolved JAR; no locally generated checksum is a source pin.
    require(path.is_file() and not path.is_symlink() and
            path.name==name and path.stat().st_size==size and size>0,
            'pluginapi original release file identity failed')
    actual_sha1=digest(path,'sha1')
    actual_sha256=digest(path,'sha256')
    print('FIXED_PLUGINAPI_ORIGINAL_RELEASE_COMPARISON',json.dumps({
        'coordinate':PLUGINAPI,'filename':name,'bytes':size,
        'official_sha1':published.get('sha1'),'official_sha256':published.get('sha256'),
        'independent_sha256':PUBLISHED_SHA256[PLUGINAPI],
        'actual_sha1':actual_sha1,'actual_sha256':actual_sha256,
        'actual_cache_directory':path.parent.name},sort_keys=True),flush=True)
    require(pluginapi_identity_matches(published,missing,actual_sha1,actual_sha256,
                                       sha256,path.parent.name),
            'pluginapi original release/checksum/cache comparison failed')
    for algorithm in missing:
        print('FIXED_DEPENDENCY_CHECKSUM_PIN_FALLBACK',PLUGINAPI,algorithm,404,flush=True)
    print('PASS_PLUGINAPI_ORIGINAL_RELEASE_AND_INDEPENDENT_PIN',flush=True)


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
    pluginapi_retry_helper()
    src=Path(__file__).resolve().parent.parent
    runpy.run_path(str(fixed(src,'migration/test-pluginapi-checksum-retry.py',
                             'e08032b9dd0fb2716bd556c1e861ed90753e457f')))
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
    url='https://repo.maven.apache.org/maven2/org/robolectric/pluginapi/4.16/pluginapi-4.16.jar.sha1'
    for code,where,expected in ((404,url,True),(404,url+'.other',False),(429,url,False),
                                (403,url,False),(500,url,False)):
        require(pluginapi_sidecar_absent(urllib.error.HTTPError(where,code,'fixture',{},None),url)
                ==expected,'checksum sidecar status selftest')
    s1='0b3d7f28e7910dd93aa857624bea3aa25610eca9'
    s256=PUBLISHED_SHA256[PLUGINAPI]
    cache=gradle_sha1_directory(s1)
    for published,missing,actual,resolved,directory,expected in (
            ({'sha1':s1,'sha256':s256},[],s256,s256,cache,True),
            ({'sha256':s256},['sha1'],s256,s256,cache,True),
            ({},['sha1','sha256'],s256,s256,cache,True),
            ({'sha1':'1'*40},['sha256'],s256,s256,cache,False),
            ({'sha256':'1'*64},['sha1'],s256,s256,cache,False),
            ({},['sha1','sha256'],'1'*64,s256,cache,False),
            ({},['sha1','sha256'],s256,'1'*64,cache,False),
            ({},['sha1','sha256'],s256,s256,'1'*40,False),
            ({},['sha1'],s256,s256,cache,False)):
        require(pluginapi_identity_matches(published,missing,s1,actual,resolved,directory)
                ==expected,'checksum pin fallback selftest')
    print('PASS_PLUGINAPI_CHECKSUM_POLICY_SELFTEST 14',flush=True)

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

def fixed_dependency_closure(keys,expected,scope,exact=False,report=True):
    """Require one exact JAR per fixed G:A in this resolution scope."""
    keys=list(keys)
    failures=[]
    wanted={(coord,coord.split(':')[1]+'-'+coord.split(':')[2]+'.jar') for coord in expected}
    for coord,name in sorted(wanted):
        selected=sorted(k for k in keys if k[0].rsplit(':',1)[0]==coord.rsplit(':',1)[0])
        if selected!=[(coord,name)]:
            failures.append({'expected':[coord,name],'selected_count':len(selected),
                             'selected':[list(k) for k in selected[:8]]})
    if exact:
        extra=sorted(set(keys)-wanted)
        if extra:
            failures.append({'unexpected_count':len(extra),
                             'unexpected':[list(k) for k in extra[:8]]})
    if not keys or failures:
        if report:
            print('FIXED_DEPENDENCY_CLOSURE_MISMATCH',scope,json.dumps(
                {'artifact_count':len(keys),'failures':failures},sort_keys=True),flush=True)
        raise RuntimeError('fixed Gradle dependencies: fixed dependency closure incomplete or version drift '+scope)
    if report:
        print('PASS_FIXED_DEPENDENCY_CLOSURE_SCOPE',scope,len(keys),len(wanted),flush=True)


def scoped_dependency_closure(rows,expected,report=True):
    """The two SDKS are separate nontransitive configurations, not one graph."""
    runtime_expected=(ROBO,NATIVE,JUNIT,PLUGINAPI)
    require(set(expected) in (set(runtime_expected),set(runtime_expected)|set(SDKS)),
            'unexpected actual fixed dependency contract')
    include_sdks=set(SDKS).issubset(expected)
    names={ACTUAL_COMPILE,ACTUAL_RUNTIME}|(set(SDK_CONFIGS) if include_sdks else set())
    by_scope={name:[] for name in names}
    for row in rows:
        scope=row['configuration']
        require(scope in by_scope,'unexpected actual dependency configuration')
        by_scope[scope].append((row['coordinate'],Path(row['file']).name))
    # Preserve the original single-version guard across actual test
    # compile/runtime, and require all four fixed artifacts at runtime.
    # Native runtime can legitimately be absent on the compile classpath.
    actual=set(by_scope[ACTUAL_COMPILE]+by_scope[ACTUAL_RUNTIME])
    sdk_module=SDKS[0].rsplit(':',1)[0]
    for scope in (ACTUAL_COMPILE,ACTUAL_RUNTIME):
        leaked=[k for k in by_scope[scope] if k[0].rsplit(':',1)[0]==sdk_module]
        if leaked:
            if report:
                print('FIXED_DEPENDENCY_SDK_SCOPE_LEAK',scope,json.dumps(leaked[:8]),flush=True)
            raise RuntimeError('fixed Gradle dependencies: SDK in actual test classpath '+scope)
    fixed_dependency_closure(actual,runtime_expected,'actual-test-compile-and-runtime',report=report)
    fixed_dependency_closure(by_scope[ACTUAL_RUNTIME],runtime_expected,ACTUAL_RUNTIME,report=report)
    if include_sdks:
        for scope,coord in zip(SDK_CONFIGS,SDKS):
            fixed_dependency_closure(by_scope[scope],(coord,),scope,exact=True,report=report)


def scoped_closure_selftest():
    def row(scope,coord,name=None):
        _,artifact,version=coord.split(':')
        return {'configuration':scope,'coordinate':coord,'file':name or artifact+'-'+version+'.jar'}
    fixed_runtime=(ROBO,NATIVE,JUNIT,PLUGINAPI)
    expected=(*fixed_runtime,*SDKS)
    compile_rows=[row(ACTUAL_COMPILE,c) for c in (ROBO,JUNIT,PLUGINAPI)]
    runtime_rows=[row(ACTUAL_RUNTIME,c) for c in fixed_runtime]
    actual=compile_rows+runtime_rows
    sdk_rows=[row(scope,coord) for scope,coord in zip(SDK_CONFIGS,SDKS)]
    good=actual+sdk_rows
    # Both distinct SDK versions must pass together, and the no-SDK replay
    # must verify exactly the same actual test contract.
    scoped_dependency_closure(good,expected,report=False)
    scoped_dependency_closure(actual,fixed_runtime,report=False)
    fixed_dependency_closure([(NODE,'nanohttpd-2.3.1.jar')],(NODE,),'node',report=False)
    cases=(
        (good[:-1],SDK_CONFIGS[1]),
        (actual+[row(SDK_CONFIGS[0],SDKS[1]),sdk_rows[1]],SDK_CONFIGS[0]),
        (good+[row(SDK_CONFIGS[0],SDKS[1])],SDK_CONFIGS[0]),
        (good+[sdk_rows[0]],SDK_CONFIGS[0]),
        (good+[row(SDK_CONFIGS[1],JUNIT)],SDK_CONFIGS[1]),
        (good+[row(ACTUAL_RUNTIME,SDKS[0])],'SDK in actual test classpath '+ACTUAL_RUNTIME),
        (good+[row(ACTUAL_COMPILE,SDKS[1])],'SDK in actual test classpath '+ACTUAL_COMPILE),
        (good+[row(ACTUAL_COMPILE,'junit:junit:4.12')],'actual-test-compile-and-runtime'),
        ([x for x in good if x!=row(ACTUAL_RUNTIME,NATIVE)]+[row(ACTUAL_COMPILE,NATIVE)],ACTUAL_RUNTIME),
        (good+[row(ACTUAL_RUNTIME,PLUGINAPI)],ACTUAL_RUNTIME),
        ([x for x in good if x!=sdk_rows[1]]+[row(SDK_CONFIGS[1],SDKS[1],'wrong.jar')],SDK_CONFIGS[1]),
        ([x for x in good if x!=row(ACTUAL_RUNTIME,JUNIT)]+[row(ACTUAL_RUNTIME,'junit:junit:4.12')],
         'actual-test-compile-and-runtime'),
    )
    for rows,reason in cases:
        try:
            scoped_dependency_closure(rows,expected,report=False)
        except RuntimeError as exc:
            require(str(exc).endswith(reason),'scoped closure negative reason drift '+reason)
        else:
            raise RuntimeError('scoped closure accepted invalid fixture '+reason)
    try:
        fixed_dependency_closure([(NODE,'nanohttpd-2.3.1.jar'),('org.nanohttpd:nanohttpd:2.3.0',
                                  'nanohttpd-2.3.0.jar')],(NODE,),'node',report=False)
    except RuntimeError as exc:
        require(str(exc).endswith('node'),'Node closure negative reason drift')
    else:
        raise RuntimeError('Node closure accepted version drift')
    print('PASS_FIXED_DEPENDENCY_SCOPED_CLOSURE_SELFTEST',3+len(cases)+1,flush=True)


def inventory(root,env,expected,scoped=False):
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
        key=(row['coordinate'],path.name)
        value=verify_cache_file(path,cache,row['coordinate'],versions,
                                published_digest(row['coordinate']),row)
        require(key not in result or result[key]==value,'ambiguous resolved artifact')
        result[key]=value
    if scoped:
        scoped_dependency_closure(rows,expected)
    else:
        fixed_dependency_closure(result,expected,'detached-fixed')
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
    rows=inventory(root,env,expected,scoped=True)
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
    require(all(sum(row['coordinate']==coord for row in runtime)==1 for coord in (ROBO,NATIVE,JUNIT,PLUGINAPI)),
            'actual runtime does not contain fixed Robolectric/JUnit/native/plugin API dependency')
    guava=[row for row in runtime if row['coordinate'].startswith(GUAVA_MODULE+':')]
    require(len(guava)==1 and guava[0]['attributes'].get('org.gradle.jvm.environment') in
            ('standard-jvm','android'),'actual runtime Guava selection absent or ambiguous')
    print('ACTUAL_MEDIA_TEST_GUAVA_RUNTIME',json.dumps(guava[0],sort_keys=True),flush=True)
    graph['artifacts'].sort(key=lambda row:json.dumps(row,sort_keys=True))
    # Compare only actual test configurations; SDK configurations have their
    # own exact artifact identities and remain outside the actual PCM graph.
    graph['consumers']={name:graph['consumers'][name] for name in (ACTUAL_COMPILE,ACTUAL_RUNTIME)}
    return rows,graph


def resolve(root,env,label,expected,task='prepareFixedDependencies',actual=False,offline_only=False,
            prefer_offline=False,deadline=None):
    if deadline is None:
        deadline=time.monotonic()+(300 if label=='node-nanohttpd' else 420)
    read=(lambda: actual_inventory(root,env,expected,include_sdks=set(SDKS).issubset(expected))) if actual else (lambda: inventory(root,env,expected))
    # The actual Android project may have cold AGP/build-logic plugin metadata
    # before a configuration can exist. Prepare that exact fixed graph once
    # online (normal Gradle cache) when permitted, then prove offline replay.
    # If already limited, only attempt offline. The proven Node path keeps
    # its original cache-first behavior.
    if offline_only or prefer_offline or not actual or limited(env):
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
    if actual:
        verify_central_pluginapi(online[0],env,deadline)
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
def writeFixedManifest = { scopes ->
        def rows = []
        def consumers = [:]
        scopes.each { name ->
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
tasks.register('prepareFixedDependencies') {
    doLast { writeFixedManifest(names) }
}
"""
    if include_sdks:
        # Resolve each large standalone SDK independently in the exact same
        # actual project, attributes and normal Gradle cache. The final joint
        # task below still has to prove both SDKs and the entire real graph.
        text+="""
tasks.register('prepareFixedSdk28') {
    doLast { writeFixedManifest(['fingmiSdk28Warm']) }
}
tasks.register('prepareFixedSdk36') {
    doLast { writeFixedManifest(['fingmiSdk36Warm']) }
}
tasks.register('prepareFixedRuntimeOnly') {
    doLast { writeFixedManifest(['releaseUnitTestCompileClasspath', 'releaseUnitTestRuntimeClasspath']) }
}
"""
    script.write_text(text,encoding='utf-8')
    with (root/'libraries/common/build.gradle.kts').open('a',encoding='utf-8') as out:
        out.write('\napply(from = rootProject.file("fingmi-actual-test-runtime.gradle"))\n')


def cached_sdk_inputs(env,allow_missing=False):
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
        result[coord]=verify_cache_file(path,cache,coord,{version},published_digest(coord))
        print('FIXED_ROBOLECTRIC_SDK_CACHE_CANDIDATE',coord,result[coord][0],result[coord][1],
              'OFFLINE_METADATA_RESOLUTION_REQUIRED',flush=True)
    require(allow_missing or not absent,'fixed instrumented SDK cache unavailable; online download deferred: '+','.join(absent))
    return result


def sdk_inventory(root,env,scope,coord):
    data=json.loads((root/'resolved.json').read_text(encoding='utf-8'))
    require(isinstance(data,dict) and set(data)=={'consumers','rows'} and
            set(data['consumers'])=={scope} and len(data['rows'])==1,
            'standalone fixed SDK scope closure '+scope)
    row=data['rows'][0]
    require(row['configuration']==scope and row['coordinate']==coord and
            isinstance(row['variant'],str) and isinstance(row['attributes'],dict),
            'standalone fixed SDK artifact identity '+scope)
    rows=inventory(root,env,(coord,))
    fixed_dependency_closure(rows,(coord,),scope,exact=True)
    size,sha,path=next(iter(rows.values()))
    # Actual artifact sizes observed in the independently pinned successful
    # runs. SHA-256 and canonical cache SHA-1 remain the authoritative pins.
    sizes=dict(zip(SDKS,(106130412,213431622)))
    require(size==sizes[coord] and sha==published_digest(coord),
            'standalone fixed SDK size/digest drift '+scope)
    return rows,data


def sdk_lane(has_cache,attempt_fn,read_fn,limited_fn,scope):
    # No speculative GET or HEAD, no alternate repository and no retry on
    # HTTP 429 (or any other failed online request). A known absent artifact
    # needs one normal online resolution; a present one starts offline.
    if has_cache or limited_fn():
        rc,reason=attempt_fn('cache',True)
        if rc==0:
            return read_fn()
        require(reason=='CACHE_MISS' and not limited_fn(),
                'fixed SDK '+scope+' offline resolution failed: '+reason)
    require(not limited_fn(),'rate limit before fixed SDK '+scope)
    rc,reason=attempt_fn('prepare',False)
    require(rc==0,'fixed SDK '+scope+' preparation failed: '+reason)
    online=read_fn()
    rc,reason=attempt_fn('offline-verify',True)
    require(rc==0,'fixed SDK '+scope+' offline replay failed: '+reason)
    offline=read_fn()
    require(online==offline,'fixed SDK '+scope+' online/offline identity drift')
    return offline


def sdk_lane_selftest():
    def run(has_cache,results,initial_limited=False,reads=None):
        calls=[]
        limited_state=[initial_limited]
        supplied=iter(results)
        values=iter(reads or ['fixed']*4)
        def invoke(label,offline):
            calls.append((label,offline))
            rc,reason=next(supplied)
            if reason=='RATE_LIMIT':
                limited_state[0]=True
            return rc,reason
        try:
            sdk_lane(has_cache,invoke,lambda:next(values),lambda:limited_state[0],'fixture')
            return calls,True
        except RuntimeError:
            return calls,False
    cache=[('cache',True)]
    online=[('prepare',False)]
    replay=[('offline-verify',True)]
    cases=(
        (True,[(0,'PASS')],False,None,cache,True),
        (False,[(0,'PASS'),(0,'PASS')],False,None,online+replay,True),
        (True,[(1,'CACHE_MISS'),(0,'PASS'),(0,'PASS')],False,None,cache+online+replay,True),
        (False,[(1,'RATE_LIMIT')],False,None,online,False),
        (True,[(1,'CACHE_MISS')],True,None,cache,False),
        (True,[(1,'VARIANT_MISMATCH')],False,None,cache,False),
        (False,[(1,'TRANSIENT_CENTRAL')],False,None,online,False),
        (False,[(0,'PASS'),(0,'PASS')],False,['one','other'],online+replay,False),
        (False,[(0,'PASS'),(1,'CACHE_MISS')],False,None,online+replay,False),
    )
    for present,results,limited_state,reads,calls,passed in cases:
        require(run(present,results,limited_state,reads)==(calls,passed),
                'fixed SDK lane schedule selftest')
    print('PASS_FIXED_SDK_LANE_SCHEDULE_SELFTEST',len(cases),flush=True)


def prepare_split_robolectric(root,env,cached):
    deadline=time.monotonic()+420
    expected=(ROBO,NATIVE,JUNIT,PLUGINAPI,*SDKS)
    # Warm real cache: one joint offline check suffices. Cold cache: do not
    # request both SDK jars in an all-or-nothing multi-configuration task.
    if len(cached)==len(SDKS):
        rc,reason=attempt(root,env,'robolectric-runtime-joint-cache',True,deadline,ACTUAL_TASK)
        if rc==0:
            result=actual_inventory(root,env,expected)
            require(all(result[0].get((coord,path.name))==(size,sha,path)
                        for coord,(size,sha,path) in cached.items()),
                    'joint cached SDK identity drift')
            print('PASS_FIXED_DEPENDENCIES_OFFLINE','robolectric-runtime',len(result[0]),flush=True)
            return result
        require(reason=='CACHE_MISS' and not limited(env),
                'joint cached SDK/runtime resolution failed: '+reason)
    sdk_rows={}
    sdk_manifests={}
    for scope,coord,task in zip(SDK_CONFIGS,SDKS,
            (':lib-common:prepareFixedSdk28',':lib-common:prepareFixedSdk36')):
        rows,manifest=sdk_lane(coord in cached,
            lambda label,offline:attempt(root,env,scope+'-'+label,offline,deadline,task),
            lambda:sdk_inventory(root,env,scope,coord),lambda:limited(env),scope)
        require(not (set(sdk_rows)&set(rows)),'duplicate standalone SDK identity')
        if coord in cached:
            require(next(iter(rows.values()))==cached[coord],
                    'previous verified SDK bytes/path changed '+scope)
        sdk_rows.update(rows)
        sdk_manifests[scope]=manifest
        print('PASS_FIXED_SDK_STANDALONE_OFFLINE',scope,coord,flush=True)
    runtime=resolve(root,env,'robolectric-runtime-only',(ROBO,NATIVE,JUNIT,PLUGINAPI),
                    task=':lib-common:prepareFixedRuntimeOnly',actual=True,
                    prefer_offline=True,deadline=deadline)
    rc,reason=attempt(root,env,'robolectric-runtime-joint-offline',True,deadline,ACTUAL_TASK)
    require(rc==0,'joint fixed Robolectric offline replay failed: '+reason)
    joint=actual_inventory(root,env,expected)
    data=json.loads((root/'resolved.json').read_text(encoding='utf-8'))
    require(not (set(runtime[0])&set(sdk_rows)) and
            joint[0]=={**runtime[0],**sdk_rows} and joint[1]==runtime[1],
            'joint actual graph or SDK bytes differ from isolated offline lanes')
    for scope,manifest in sdk_manifests.items():
        require(data['consumers'][scope]==manifest['consumers'][scope] and
                [row for row in data['rows'] if row['configuration']==scope]==manifest['rows'],
                'joint actual SDK selected variant differs from standalone '+scope)
    print('PASS_FIXED_DEPENDENCIES_OFFLINE','robolectric-runtime',len(joint[0]),flush=True)
    print('PASS_FIXED_ROBOLECTRIC_SPLIT_SDK_RUNTIME_JOINT_OFFLINE',len(sdk_rows),
          len(runtime[0]),flush=True)
    return joint


def prepare_robolectric(src,env,owned,cache_only=False):
    # An explicitly selected cache-only full run may not request either big
    # instrumented SDK JAR from the network. If missing, the mandatory test
    # gate remains red, but independent media work can proceed.
    cache_identity_selftest()
    scoped_closure_selftest()
    sdk_lane_selftest()
    cached=cached_sdk_inputs(env,allow_missing=not cache_only)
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
        if cache_only:
            rows,graph=resolve(root,env,'robolectric-runtime',(ROBO,NATIVE,JUNIT,PLUGINAPI,*SDKS),
                               task=ACTUAL_TASK,actual=True,offline_only=True)
        else:
            rows,graph=prepare_split_robolectric(root,env,cached)
        if cache_only:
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
        for coord in (ROBO,NATIVE,JUNIT,PLUGINAPI):
            key=next(k for k in rows if k[0]==coord)
            size,sha,path=rows[key]
            runtime[coord]={'name':key[1],'bytes':size,'sha256':sha,
                            'cache_sha1':digest(path,'sha1'),'cache_directory':path.parent.name}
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
                digest(p)==row['sha256']==published_digest(coord),'local SDK identity drift')
    runtime=json.loads((sdk.parent/'robolectric-runtime.json').read_text(encoding='utf-8'))
    require(set(runtime)=={ROBO,NATIVE,JUNIT,PLUGINAPI},'fixed runtime manifest closure')
    cache=Path(env.get('GRADLE_USER_HOME',str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'
    for coord,row in runtime.items():
        group,artifact,version=coord.split(':')
        require(row['name']==artifact+'-'+version+'.jar' and
                row['cache_directory']==gradle_sha1_directory(row['cache_sha1']) and
                row['sha256']==published_digest(coord),'runtime artifact metadata drift')
        path=cache/group/artifact/version/row['cache_directory']/row['name']
        require(verify_cache_file(path,cache,coord,{version},published_digest(coord))==
                (row['bytes'],row['sha256'],path) and digest(path,'sha1')==row['cache_sha1'],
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
    _,actual=actual_inventory(root,test_env,(ROBO,NATIVE,JUNIT,PLUGINAPI),include_sdks=False)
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
        if (artifact.file.canonicalFile.parentFile.name != sha1.replaceFirst('^0+', ''))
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
