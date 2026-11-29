#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Warm and replay the real release HostTest consumers, not a detached graph."""
import copy
import hashlib
import json
from pathlib import Path
import re
import runpy
import tempfile
import time

MODULES = {'lib-exoplayer': 'exoplayer', 'lib-ui': 'ui'}
COMPILE = 'releaseUnitTestCompileClasspath'
RUNTIME = 'releaseUnitTestRuntimeClasspath'
AGENT = 'jacocoAgent'
CONFIGS = (COMPILE, RUNTIME, AGENT)
SCRIPT_NAME = 'fingmi-fixed-host-test-closure.gradle'
APPLY = 'apply(from = rootProject.file("' + SCRIPT_NAME + '"))'
TASK = 'fingmiPrepareHostTestClosure'
ALL_TASK = 'fingmiPrepareBothHostTestClosures'
MARKER = 'FIXED_HOST_TEST_CLOSURE_ACTUAL_TASK '
PARTIAL = 'fingmi-host-test-partial.json'
IDENTITY = '279941cd33e10630814f7b3d8b15eb161c52ad15'
# Independently recorded release checksums; original Media3 repositories only.
PINS = {
    'com.hierynomus:asn-one:0.6.0': 'e4f70fd92849b52240048b8ebace0c9a17d3bb7b9c882b3c7778cec3458495f5',
    'org.slf4j:slf4j-api:2.0.9': '0818930dc8d7debb403204611691da58e49d42c50b6ffcfdce02dadb7c3c2b6c',
    'net.engio:mbassador:1.3.0': 'f065031a490c88c9b20d34f3c9c4eb6e0dffe329c090788c383574e1ac7c6bba',
    'androidx.concurrent:concurrent-futures:1.0.0': '5595a40e278a7b39fa78a09490e3d7f3faa95c7b01447148bd38b5ade0605c35',
}
AGENT_COORD = 'org.jacoco:org.jacoco.agent:0.8.13'
AGENT_SHA = '9db3c9d5d74fa870b261b64a3082412e1bd6e22e9fa98f4737b1bff8af9cc64d'
SCRIPT = """import groovy.json.JsonOutput
import groovy.json.JsonSlurper
import org.gradle.api.artifacts.component.ModuleComponentIdentifier
import org.gradle.api.artifacts.result.ResolvedDependencyResult
import org.gradle.api.tasks.testing.Test
import org.gradle.testing.jacoco.plugins.JacocoTaskExtension
import java.security.MessageDigest

def owner = project
def modules = [':lib-exoplayer':'exoplayer', ':lib-ui':'ui']
if (gradle.gradleVersion != '9.1.0' || !modules.containsKey(owner.path) || owner.projectDir.canonicalFile !=
        rootProject.file('libraries/' + modules[owner.path]).canonicalFile) {
    throw new GradleException('unexpected fixed Gradle host-test consumer')
}
def attrs = { container ->
    new TreeMap(container.keySet().collectEntries { attr ->
        [(attr.name): String.valueOf(container.getAttribute(attr))]
    })
}
def sha256 = { file ->
    def md = MessageDigest.getInstance('SHA-256')
    file.withInputStream { stream ->
        byte[] buffer = new byte[65536]
        int n
        while ((n = stream.read(buffer)) != -1) md.update(buffer, 0, n)
    }
    md.digest().encodeHex().toString()
}
def identity = { id ->
    id instanceof ModuleComponentIdentifier ? id.group + ':' + id.module + ':' + id.version : id.displayName
}
// Fixed Gradle 9.1 implementation evidence: the visitor deduplicates by
// ComponentArtifactIdentifier.equals, not file name. Capture the equality
// fields of the two known module identifier forms, without changing resolution.
def artifactIdentity = { id ->
    def kind = id.getClass().getName()
    def row = [kind: kind, display: id.displayName, filename: null, ivy: null]
    if (kind == 'org.gradle.internal.component.external.model.DefaultModuleComponentArtifactIdentifier') {
        def name = id.getName()
        row.filename = id.getFileName()
        row.ivy = [name: name.getName(), type: name.getType(), extension: name.getExtension(), classifier: name.getClassifier()]
    } else if (kind in ['org.gradle.internal.component.external.model.ModuleComponentFileArtifactIdentifier',
                       'org.gradle.internal.component.local.model.ComponentFileArtifactIdentifier']) {
        row.filename = id.getFileName()
    }
    row
}
def collectInputs = { boolean diagnostic ->
    def test = owner.tasks.named('testReleaseUnitTest', Test).get()
    if (test.path != owner.path + ':testReleaseUnitTest' ||
        !test.extensions.getByType(JacocoTaskExtension).enabled) {
        throw new GradleException('actual release test/coverage model absent')
    }
    def consumers = [:]
    def rows = []
    def edges = [:]
    def failures = []
    ['releaseUnitTestCompileClasspath','releaseUnitTestRuntimeClasspath','jacocoAgent'].each { name ->
        def conf = owner.configurations.getByName(name)
        if (!conf.canBeResolved) throw new GradleException('non-resolvable actual test configuration ' + name)
        consumers[name] = attrs(conf.attributes)
        def view = conf.incoming.artifactView {
            componentFilter { id -> id instanceof ModuleComponentIdentifier }
            if (diagnostic) lenient(true)
        }
        def artifacts = view.artifacts
        artifacts.artifacts.each { artifact ->
            def file = artifact.file.absoluteFile
            if (!file.isFile() || file != file.canonicalFile) throw new GradleException('missing or noncanonical actual external artifact')
            rows.add([configuration: name, coordinate: identity(artifact.id.componentIdentifier),
                      file: file.path, variant: artifact.variant.displayName,
                      attributes: attrs(artifact.variant.attributes), bytes: file.length(), sha256: sha256(file),
                      artifact: artifactIdentity(artifact.id), variant_owner: identity(artifact.variant.owner),
                      capabilities: artifact.variant.capabilities.collect { cap ->
                          [group: cap.group, name: cap.name, version: cap.version]
                      }.sort { JsonOutput.toJson(it) }])
        }
        if (diagnostic) {
            artifacts.failures.each { failure ->
                failures.add([configuration: name, type: failure.getClass().getName(), message: failure.message ?: ''])
            }
        }
        edges[name] = []
        conf.incoming.resolutionResult.allDependencies.each { dep ->
            if (!(dep instanceof ResolvedDependencyResult)) {
                if (!diagnostic) throw new GradleException('unresolved actual test dependency ' + dep.requested.displayName, dep.failure)
                failures.add([configuration: name, type: 'unresolved-dependency', message: dep.requested.displayName])
            } else {
                edges[name].add([from: identity(dep.from.id), requested: dep.requested.displayName,
                    selected: identity(dep.selected.id), variant: dep.resolvedVariant.displayName, constraint: dep.constraint])
            }
        }
        edges[name].sort { JsonOutput.toJson(it) }
    }
    [module: owner.path.substring(1), task: test.path, coverage: true, consumers: consumers,
     rows: rows.sort { JsonOutput.toJson(it) }, edges: edges, failures: failures]
}
owner.extensions.extraProperties.set('fingmiCollectHostTestClosure', collectInputs)
def reportsFor = { paths, diagnostic ->
    def reports = [:]
    paths.each { name ->
        def ext = rootProject.project(name).extensions.extraProperties
        if (!ext.has('fingmiCollectHostTestClosure')) throw new GradleException('missing real test model ' + name)
        reports[name.substring(1)] = ext.get('fingmiCollectHostTestClosure').call(diagnostic)
    }
    reports
}
def writeReports = { paths ->
    try {
        rootProject.file('resolved.json').text = JsonOutput.toJson(reportsFor(paths, false))
    } catch (Exception original) {
        // A lenient view is used only for evidence after the original strict
        // offline invocation has already failed. Never accept it as a closure,
        // never run it online, and rethrow the original strict failure.
        if (gradle.startParameter.offline) {
            try {
                rootProject.file('fingmi-host-test-partial.json').text = JsonOutput.toJson(reportsFor(paths, true))
            } catch (Exception diagnosticFailure) {
                println('HOST_TEST_OFFLINE_PARTIAL_UNAVAILABLE ' + diagnosticFailure.getClass().getName())
            }
        }
        throw original
    }
}
owner.tasks.register('fingmiPrepareHostTestClosure') {
    doLast { writeReports([owner.path]) }
}
if (owner.path == ':lib-exoplayer') {
    rootProject.tasks.register('fingmiPrepareBothHostTestClosures') {
        doLast { writeReports(modules.keySet().sort()) }
    }
}
owner.tasks.withType(Test).configureEach {
    if (name == 'testReleaseUnitTest') {
        doFirst {
            def expected = new JsonSlurper().parse(rootProject.file('fingmi-host-test-closure-' + owner.path.substring(1) + '.json'))
            if (expected != collectInputs(false)) throw new GradleException('actual host-test graph or artifact bytes drift')
            // Actual task classpath is a separate projection. A transformed
            // AAR API/classes JAR or project output is not a published JAR.
            def cache = gradle.gradleUserHomeDir.canonicalFile.toPath().resolve('caches')
            def projectRoot = rootProject.projectDir.canonicalFile.toPath()
            def files = classpath.files.toList()
            def entries = files.take(256).collect { f ->
                def p = f.canonicalFile.toPath()
                def kind = 'other-task-input'
                def label = f.name
                if (p.startsWith(cache.resolve('modules-2/files-2.1'))) {
                    kind = 'published'; label = cache.relativize(p).toString()
                } else if (p.startsWith(cache.resolve('9.1.0/transforms'))) {
                    kind = 'transform'; label = cache.relativize(p).toString()
                } else if (p.startsWith(projectRoot)) {
                    kind = 'project'; label = projectRoot.relativize(p).toString()
                }
                [kind: kind, path: label, directory: f.isDirectory(), present: f.exists()]
            }
            println('HOST_TEST_ACTUAL_TASK_CLASSPATH ' + JsonOutput.toJson([task: path, count: files.size(), entries: entries]))
            println('FIXED_HOST_TEST_CLOSURE_ACTUAL_TASK ' + path)
        }
    }
}
"""


def require(ok, why):
    if not ok:
        raise RuntimeError('fixed host-test closure: ' + why)


def identity_helper(deps):
    path = deps['fixed'](Path(__file__).resolve().parent, 'host-test-artifact-identity.py', IDENTITY)
    return runpy.run_path(str(path))


def manifest(root, module):
    require(module in MODULES, 'unexpected module')
    return root / ('fingmi-host-test-closure-' + module + '.json')


def wanted(module):
    return tuple(c for c in PINS if module == 'lib-ui' or not c.startswith('androidx.concurrent:'))


def cache_root(env):
    return Path(env.get('GRADLE_USER_HOME', str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'


def validate_shape(raw, module, deps, cache, identity):
    require(isinstance(raw, dict) and set(raw) == {'module','task','coverage','consumers','rows','edges','failures'}
            and raw['module'] == module and raw['task'] == ':' + module + ':testReleaseUnitTest'
            and raw['coverage'] is True and raw['failures'] == [], 'actual release task identity, coverage or resolution drift')
    require(set(raw['consumers']) == set(raw['edges']) == set(CONFIGS), 'actual configuration set drift')
    selected = {}
    for name in CONFIGS:
        require(isinstance(raw['consumers'][name], dict) and isinstance(raw['edges'][name], list)
                and raw['edges'][name], 'actual dependency edges absent ' + module + ':' + name)
        for edge in raw['edges'][name]:
            require(set(edge) == {'from','requested','selected','variant','constraint'}
                    and all(isinstance(edge[k], str) and edge[k] for k in ('from','requested','selected','variant'))
                    and isinstance(edge['constraint'], bool), 'dependency edge shape drift')
        selected[name] = {edge['selected'] for edge in raw['edges'][name]}
    physical = identity['physical_rows'](raw['rows'], cache, module, selected)
    keys = {name: [] for name in CONFIGS}
    for row in physical:
        keys[row['configuration']].append((row['coordinate'], Path(row['file']).name))
    deps['fixed_dependency_closure'](keys[RUNTIME], wanted(module), module + ':runtime', report=False)
    deps['fixed_dependency_closure'](keys[AGENT], (AGENT_COORD,), module + ':agent', exact=True, report=False)
    return physical


def validate(raw, module, root, env, deps):
    cache = cache_root(env)
    physical = validate_shape(raw, module, deps, cache, identity_helper(deps))
    # Only the old physical-cache checker receives the exact physical projection.
    # All logical rows/IDs/variants remain in the report and exact replay below.
    graph = {'consumers': {name: raw['consumers'][name] for name in (COMPILE, RUNTIME)},
             'rows': [row for row in physical if row['configuration'] != AGENT]}
    with tempfile.TemporaryDirectory(prefix='host-test-graph-', dir=root) as tmp:
        directory = Path(tmp)
        (directory/'resolved.json').write_text(json.dumps(graph), encoding='utf-8')
        rows, _ = deps['actual_inventory'](directory, env,
            (deps['ROBO'], deps['NATIVE'], deps['JUNIT'], deps['PLUGINAPI']), include_sdks=False)
    for row in physical:
        coord = row['coordinate']
        path = Path(row['file'])
        if row['configuration'] == AGENT or coord in PINS:
            pin = AGENT_SHA if row['configuration'] == AGENT else PINS[coord]
            value = deps['verify_cache_file'](path, cache, coord, {coord.split(':')[2]}, pin)
        else:
            value = rows[(coord, path.name)]
        require(value == (row['bytes'], row['sha256'], path), 'same-run cache bytes drift ' + coord)
        if coord == 'net.engio:mbassador:1.3.0':
            require(deps['digest'](path, 'sha1') == 'df00b81f8efe0bfd7d0fdd63da988e2223d16a03',
                    'independent mbassador SHA-1 drift')


def selftest(deps):
    identity = identity_helper(deps)
    identity['selftest']()
    module = 'lib-ui'
    with tempfile.TemporaryDirectory(prefix='host-test-shape-') as tmp:
        cache = Path(tmp)/'modules-2/files-2.1'
        raw = {'module':module,'task':':'+module+':testReleaseUnitTest','coverage':True,
               'consumers':{name:{} for name in CONFIGS},'edges':{name:[] for name in CONFIGS},'rows':[],'failures':[]}
        for name, coords in ((COMPILE,(deps['JUNIT'],)),(RUNTIME,wanted(module)),(AGENT,(AGENT_COORD,))):
            for coord in coords:
                group, artifact, version = coord.split(':')
                filename = artifact + '-' + version + '.jar'
                data = coord.encode()
                path = cache/group/artifact/version/hashlib.sha1(data).hexdigest().lstrip('0')/filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                raw['edges'][name].append({'from':'project :'+module,'requested':coord,'selected':coord,'variant':'test','constraint':False})
                raw['rows'].append({'configuration':name,'coordinate':coord,'file':str(path),'variant':'test',
                    'attributes':{'artifactType':'jar'},'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),
                    'artifact':{'kind':identity['FILE_ID'],'display':filename+' ('+coord+')','filename':filename,'ivy':None},
                    'variant_owner':coord,'capabilities':[]})
        validate_shape(raw, module, deps, cache, identity)
        mutations = (lambda x: x.update(coverage=False), lambda x: x.update(task=':wrong:testReleaseUnitTest'),
            lambda x: x['consumers'].pop(RUNTIME), lambda x: x['edges'].update({RUNTIME:[]}),
            lambda x: x['rows'].pop(1), lambda x: x['rows'].append(x['rows'][1]),
            lambda x: x['rows'][1].update(sha256='wrong'), lambda x: x['rows'][1].update(coordinate='wrong:gav:1'),
            lambda x: x['rows'].pop(), lambda x: x['rows'][-1].update(file='/cache/wrong.jar'),
            lambda x: x['failures'].append({'type':'unresolved'}))
        for mutate in mutations:
            bad = copy.deepcopy(raw)
            mutate(bad)
            try:
                validate_shape(bad, module, deps, cache, identity)
            except RuntimeError:
                continue
            raise RuntimeError('host-test closure negative case accepted')
    print('PASS_HOST_TEST_CLOSURE_SHAPE_SELFTEST', 1, len(mutations), flush=True)


def load_report(path, modules):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size < 4*1024*1024,
            'actual report missing or oversized')
    raw = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(raw, dict) and set(raw) == set(modules), 'actual report module set drift')
    return raw


def emit_report(raw, phase, root, env):
    # Preserve both full logical identity rows and their cache-relative paths
    # BEFORE validation, even if the next check rejects a collision.
    cache = cache_root(env)
    for module, data in sorted(raw.items()):
        public = copy.deepcopy(data)
        for row in public['rows']:
            p = Path(row['file'])
            row['file'] = ('cache/' + p.relative_to(cache).as_posix() if p.is_relative_to(cache)
                           else 'project/' + p.relative_to(root).as_posix() if p.is_relative_to(root)
                           else 'other/' + p.name)
        for failure in public['failures']:
            message = failure.pop('message', '')
            failure['coordinates'] = sorted(set(re.findall(r'\b[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+:[A-Za-z0-9_.+-]+\b', message)))[:20]
            failure['offline_cache_miss'] = bool(re.search(r'No cached|offline mode', message, re.I))
        rendered = json.dumps(public, sort_keys=True, ensure_ascii=True)
        rendered = rendered.replace(str(root), '<project>').replace(str(Path.home()), '<home>')
        require(len(rendered) < 1024*1024, 'closure evidence cap')
        print('FIXED_HOST_TEST_CLOSURE_EVIDENCE', phase, module, rendered, flush=True)


def compare_partial(partial, online):
    # Partial diagnostic data cannot satisfy a gate. Only require that any
    # shared exact Gradle ID keeps the same file and bytes when completed.
    def index(data):
        result = {}
        for row in data['rows']:
            key = (row['configuration'], row['coordinate'], json.dumps(row['artifact'], sort_keys=True))
            value = (row['file'], row['bytes'], row['sha256'])
            require(key not in result or result[key] == value, 'partial logical identity ambiguity')
            result[key] = value
        return result
    for module in sorted(online):
        before, after = index(partial[module]), index(online[module])
        common = set(before) & set(after)
        require(all(before[k] == after[k] for k in common), 'partial-to-complete shared artifact bytes drift ' + module)
        print('HOST_TEST_PARTIAL_TO_COMPLETE', module, 'shared', len(common),
              'partial_only', len(set(before)-set(after)), 'complete_only', len(set(after)-set(before)), flush=True)


def prepare(root, env, deadline, deps, modules):
    modules = tuple(modules)
    require(len(modules) in (1,2) and len(set(modules)) == len(modules) and set(modules) <= set(MODULES),
            'unexpected preparation module set')
    selftest(deps)
    script = root/SCRIPT_NAME
    if script.exists():
        require(script.is_file() and not script.is_symlink() and script.read_text(encoding='utf-8') == SCRIPT,
                'host-test probe script drift')
    else:
        with script.open('x', encoding='utf-8') as out:
            out.write(SCRIPT)
    for module in modules:
        require(not manifest(root,module).exists(), 'duplicate closure preparation')
        gradle = root/'libraries'/MODULES[module]/'build.gradle.kts'
        require(APPLY not in gradle.read_text(encoding='utf-8'), 'duplicate closure probe application')
        with gradle.open('a', encoding='utf-8') as out:
            out.write('\n'+APPLY+'\n')
    task = ':'+ALL_TASK if len(modules)==2 else ':'+modules[0]+':'+TASK
    label = 'actual-host-test-closure-'+('both' if len(modules)==2 else modules[0])
    def attempt(phase, offline):
        path = root/PARTIAL
        if path.exists():
            require(path.is_file() and not path.is_symlink(), 'partial report collision')
            path.unlink()
        rc, reason = deps['attempt'](root, env, label+'-'+phase, offline, deadline, task)
        partial = None
        if rc and offline and path.is_file():
            partial = load_report(path, modules)
            emit_report(partial, phase+'-PARTIAL_NOT_A_PASS', root, env)
        return rc, reason, partial
    def read(phase):
        raw = load_report(root/'resolved.json', modules)
        emit_report(raw, phase, root, env)
        for module in modules:
            validate(raw[module], module, root, env, deps)
        return raw
    rc, reason, partial = attempt('cache', True)
    if rc == 0:
        result = read('cache-offline')
    else:
        require(reason == 'CACHE_MISS' and not deps['limited'](env), 'normal repository unavailable: '+reason)
        rc, reason, _ = attempt('prepare', False)
        if rc and reason == 'TRANSIENT_CENTRAL' and not deps['limited'](env):
            require(deadline-time.monotonic()>35, 'insufficient gateway retry budget')
            print('FIXED_HOST_TEST_CLOSURE_RETRY_ONCE_CENTRAL_502_504_WAIT_30S', flush=True)
            time.sleep(30)
            require(not deps['limited'](env), 'rate limit before retry')
            rc, reason, _ = attempt('retry', False)
        require(rc == 0, 'normal repository preparation failed: '+reason)
        online = read('online')
        if partial is not None:
            compare_partial(partial, online)
        rc, reason, _ = attempt('offline-verify', True)
        require(rc == 0, 'actual closure offline replay failed: '+reason)
        result = read('offline-replay')
        require(result == online, 'online/offline logical IDs, selected graph or artifact bytes drift')
    for module in modules:
        raw = result[module]
        with manifest(root,module).open('x', encoding='utf-8') as out:
            json.dump(raw, out, sort_keys=True)
        print('PASS_FIXED_HOST_TEST_CLOSURE_OFFLINE', module, len(raw['rows']),
              sum(len(e) for e in raw['edges'].values()), flush=True)
    print('PASS_FIXED_HOST_TEST_CLOSURES_PREPARED', ','.join(modules), flush=True)


def verify(root, env, deps, module, log=None):
    path = manifest(root,module)
    script = root/SCRIPT_NAME
    require(path.is_file() and not path.is_symlink() and script.is_file() and not script.is_symlink()
            and script.read_text(encoding='utf-8') == SCRIPT
            and (root/'libraries'/MODULES[module]/'build.gradle.kts').read_text(encoding='utf-8').count(APPLY) == 1,
            'prepared actual test closure wiring absent or drift')
    validate(json.loads(path.read_text(encoding='utf-8')), module, root, env, deps)
    if log is not None:
        require(log.read_text(encoding='utf-8').splitlines().count(MARKER+':'+module+':testReleaseUnitTest') == 1,
                'actual test task did not revalidate its prepared dependency closure')
