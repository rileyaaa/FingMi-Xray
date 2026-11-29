#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Warm and replay the real release HostTest consumers, not a detached graph."""
import copy
import json
from pathlib import Path
import re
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
# Independent release checksums; the artifacts are obtained only through
# the existing fixed Media3 repositories (Maven Central / Google Maven).
# Sources and fixed commit/blob identities are in the dependency record.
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
if (!modules.containsKey(owner.path) || owner.projectDir.canonicalFile !=
        rootProject.file('libraries/' + modules[owner.path]).canonicalFile) {
    throw new GradleException('unexpected host-test consumer')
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
def collectInputs = {
    def test = owner.tasks.named('testReleaseUnitTest', Test).get()
    if (test.path != owner.path + ':testReleaseUnitTest' ||
        !test.extensions.getByType(JacocoTaskExtension).enabled) {
        throw new GradleException('actual release test/coverage model absent')
    }
    def consumers = [:]
    def rows = []
    def edges = [:]
    ['releaseUnitTestCompileClasspath','releaseUnitTestRuntimeClasspath','jacocoAgent'].each { name ->
        def conf = owner.configurations.getByName(name)
        if (!conf.canBeResolved) throw new GradleException('non-resolvable actual test configuration ' + name)
        consumers[name] = attrs(conf.attributes)
        def view = conf.incoming.artifactView {
            componentFilter { id -> id instanceof ModuleComponentIdentifier }
        }
        view.artifacts.artifacts.each { artifact ->
            def file = artifact.file.canonicalFile
            if (!file.isFile()) throw new GradleException('missing actual external artifact')
            rows.add([configuration: name, coordinate: identity(artifact.id.componentIdentifier),
                      file: file.path, variant: artifact.variant.displayName,
                      attributes: attrs(artifact.variant.attributes), bytes: file.length(), sha256: sha256(file)])
        }
        edges[name] = conf.incoming.resolutionResult.allDependencies.collect { dep ->
            if (!(dep instanceof ResolvedDependencyResult)) {
                throw new GradleException('unresolved actual test dependency ' + dep.requested.displayName, dep.failure)
            }
            [from: identity(dep.from.id), requested: dep.requested.displayName,
             selected: identity(dep.selected.id), variant: dep.resolvedVariant.displayName,
             constraint: dep.constraint]
        }.sort { JsonOutput.toJson(it) }
    }
    [module: owner.path.substring(1), task: test.path, coverage: true, consumers: consumers,
     rows: rows.sort { JsonOutput.toJson(it) }, edges: edges]
}
owner.extensions.extraProperties.set('fingmiCollectHostTestClosure', collectInputs)
owner.tasks.register('fingmiPrepareHostTestClosure') {
    doLast {
        rootProject.file('resolved.json').text = JsonOutput.toJson([(owner.path.substring(1)): collectInputs()])
    }
}
if (owner.path == ':lib-exoplayer') {
    rootProject.tasks.register('fingmiPrepareBothHostTestClosures') {
        doLast {
            def reports = [:]
            modules.keySet().sort().each { name ->
                def ext = rootProject.project(name).extensions.extraProperties
                if (!ext.has('fingmiCollectHostTestClosure')) throw new GradleException('missing real test model ' + name)
                reports[name.substring(1)] = ext.get('fingmiCollectHostTestClosure').call()
            }
            rootProject.file('resolved.json').text = JsonOutput.toJson(reports)
        }
    }
}
owner.tasks.withType(Test).configureEach {
    if (name == 'testReleaseUnitTest') {
        doFirst {
            def expected = new JsonSlurper().parse(rootProject.file('fingmi-host-test-closure-' + owner.path.substring(1) + '.json'))
            if (expected != collectInputs()) throw new GradleException('actual host-test graph or artifact bytes drift')
            println('FIXED_HOST_TEST_CLOSURE_ACTUAL_TASK ' + path)
        }
    }
}
"""


def require(ok, why):
    if not ok:
        raise RuntimeError('fixed host-test closure: ' + why)


def manifest(root, module):
    require(module in MODULES, 'unexpected module')
    return root / ('fingmi-host-test-closure-' + module + '.json')


def wanted(module):
    return tuple(c for c in PINS if module == 'lib-ui' or not c.startswith('androidx.concurrent:'))


def validate_shape(raw, module, deps):
    require(isinstance(raw, dict) and set(raw) == {'module', 'task', 'coverage', 'consumers', 'rows', 'edges'}
            and raw['module'] == module and raw['task'] == ':' + module + ':testReleaseUnitTest'
            and raw['coverage'] is True, 'actual release task identity or coverage drift')
    require(set(raw['consumers']) == set(raw['edges']) == set(CONFIGS), 'actual configuration set drift')
    keys = {name: [] for name in CONFIGS}
    selected = {}
    for name in CONFIGS:
        require(isinstance(raw['consumers'][name], dict) and isinstance(raw['edges'][name], list)
                and raw['edges'][name], 'actual dependency edges absent ' + name)
        for edge in raw['edges'][name]:
            require(set(edge) == {'from', 'requested', 'selected', 'variant', 'constraint'}
                    and all(isinstance(edge[k], str) and edge[k] for k in ('from', 'requested', 'selected', 'variant'))
                    and isinstance(edge['constraint'], bool), 'dependency edge shape drift')
        selected[name] = {edge['selected'] for edge in raw['edges'][name]}
    for row in raw['rows']:
        require(set(row) == {'configuration', 'coordinate', 'file', 'variant', 'attributes', 'bytes', 'sha256'}
                and row['configuration'] in keys and isinstance(row['attributes'], dict)
                and isinstance(row['variant'], str) and row['variant']
                and type(row['bytes']) is int and row['bytes'] > 0
                and re.fullmatch('[0-9a-f]{64}', row['sha256']), 'artifact identity shape drift')
        name = row['configuration']
        require(row['coordinate'] in selected[name], 'artifact not selected by actual graph')
        keys[name].append((row['coordinate'], Path(row['file']).name))
    for name, entries in keys.items():
        require(entries and len(entries) == len(set(entries)), 'missing or ambiguous artifacts ' + name)
    deps['fixed_dependency_closure'](keys[RUNTIME], wanted(module), module + ':runtime', report=False)
    deps['fixed_dependency_closure'](keys[AGENT], (AGENT_COORD,), module + ':agent', exact=True, report=False)


def validate(raw, module, root, env, deps):
    validate_shape(raw, module, deps)
    # Reuse the already verified fixed SDK/Robolectric/Guava/cache identity
    # implementation, on these actual two configurations of this module.
    graph = {'consumers': {name: raw['consumers'][name] for name in (COMPILE, RUNTIME)},
             'rows': [row for row in raw['rows'] if row['configuration'] != AGENT]}
    with tempfile.TemporaryDirectory(prefix='host-test-graph-', dir=root) as tmp:
        directory = Path(tmp)
        (directory / 'resolved.json').write_text(json.dumps(graph), encoding='utf-8')
        rows, _ = deps['actual_inventory'](directory, env,
            (deps['ROBO'], deps['NATIVE'], deps['JUNIT'], deps['PLUGINAPI']), include_sdks=False)
    cache = Path(env.get('GRADLE_USER_HOME', str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'
    for row in raw['rows']:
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
    module = 'lib-ui'
    raw = {'module': module, 'task': ':' + module + ':testReleaseUnitTest', 'coverage': True,
           'consumers': {name: {} for name in CONFIGS}, 'edges': {name: [] for name in CONFIGS}, 'rows': []}
    for name, coords in ((COMPILE, (deps['JUNIT'],)), (RUNTIME, wanted(module)), (AGENT, (AGENT_COORD,))):
        for coord in coords:
            _, artifact, version = coord.split(':')
            raw['edges'][name].append({'from': 'project :' + module, 'requested': coord,
                'selected': coord, 'variant': 'test', 'constraint': False})
            raw['rows'].append({'configuration': name, 'coordinate': coord,
                'file': '/cache/' + artifact + '-' + version + '.jar', 'variant': 'test', 'attributes': {},
                'bytes': 1, 'sha256': 'a'*64})
    validate_shape(raw, module, deps)
    mutations = (lambda x: x.update(coverage=False), lambda x: x.update(task=':wrong:testReleaseUnitTest'),
        lambda x: x['consumers'].pop(RUNTIME), lambda x: x['edges'].update({RUNTIME: []}),
        lambda x: x['rows'].pop(1), lambda x: x['rows'].append(x['rows'][1]),
        lambda x: x['rows'][1].update(sha256='wrong'), lambda x: x['rows'][1].update(coordinate='wrong:gav:1'),
        lambda x: x['rows'].pop(), lambda x: x['rows'][-1].update(file='/cache/wrong.jar'))
    for mutate in mutations:
        bad = copy.deepcopy(raw)
        mutate(bad)
        try:
            validate_shape(bad, module, deps)
        except RuntimeError:
            continue
        raise RuntimeError('host-test closure negative case accepted')
    print('PASS_HOST_TEST_CLOSURE_SHAPE_SELFTEST', 1, len(mutations), flush=True)


def prepare(root, env, deadline, deps, modules):
    modules = tuple(modules)
    require(len(modules) in (1, 2) and len(set(modules)) == len(modules) and set(modules) <= set(MODULES),
            'unexpected preparation module set')
    selftest(deps)
    script = root / SCRIPT_NAME
    if script.exists():
        require(script.is_file() and not script.is_symlink() and script.read_text(encoding='utf-8') == SCRIPT,
                'host-test probe script drift')
    else:
        with script.open('x', encoding='utf-8') as out:
            out.write(SCRIPT)
    for module in modules:
        require(not manifest(root, module).exists(), 'duplicate closure preparation')
        gradle = root/'libraries'/MODULES[module]/'build.gradle.kts'
        require(APPLY not in gradle.read_text(encoding='utf-8'), 'duplicate closure probe application')
        with gradle.open('a', encoding='utf-8') as out:
            out.write('\n' + APPLY + '\n')
    task = ':' + ALL_TASK if len(modules) == 2 else ':' + modules[0] + ':' + TASK
    label = 'actual-host-test-closure-' + ('both' if len(modules) == 2 else modules[0])
    def read():
        raw = json.loads((root/'resolved.json').read_text(encoding='utf-8'))
        require(isinstance(raw, dict) and set(raw) == set(modules), 'actual report module set drift')
        for module in modules:
            validate(raw[module], module, root, env, deps)
        return raw
    rc, reason = deps['attempt'](root, env, label+'-cache', True, deadline, task)
    if rc == 0:
        result = read()
    else:
        require(reason == 'CACHE_MISS' and not deps['limited'](env), 'normal repository unavailable: ' + reason)
        rc, reason = deps['attempt'](root, env, label+'-prepare', False, deadline, task)
        if rc and reason == 'TRANSIENT_CENTRAL' and not deps['limited'](env):
            require(deadline-time.monotonic() > 35, 'insufficient gateway retry budget')
            print('FIXED_HOST_TEST_CLOSURE_RETRY_ONCE_CENTRAL_502_504_WAIT_30S', flush=True)
            time.sleep(30)
            require(not deps['limited'](env), 'rate limit before retry')
            rc, reason = deps['attempt'](root, env, label+'-retry', False, deadline, task)
        require(rc == 0, 'normal repository preparation failed: ' + reason)
        online = read()
        rc, reason = deps['attempt'](root, env, label+'-offline-verify', True, deadline, task)
        require(rc == 0, 'actual closure offline replay failed: ' + reason)
        result = read()
        require(result == online, 'online/offline dependency graph or artifact bytes drift')
    for module in modules:
        raw = result[module]
        with manifest(root, module).open('x', encoding='utf-8') as out:
            json.dump(raw, out, sort_keys=True)
        # Emit complete selected external artifact and dependency-edge inventory
        # without absolute runner paths; runner-local manifest is used by Test.
        public = dict(raw, rows=[dict(row, file=Path(row['file']).name) for row in raw['rows']])
        rendered = json.dumps(public, sort_keys=True, ensure_ascii=True)
        require(len(rendered) < 1024*1024, 'closure evidence cap')
        print('FIXED_HOST_TEST_CLOSURE_EVIDENCE', rendered, flush=True)
        print('PASS_FIXED_HOST_TEST_CLOSURE_OFFLINE', module, len(raw['rows']),
              sum(len(e) for e in raw['edges'].values()), flush=True)
    print('PASS_FIXED_HOST_TEST_CLOSURES_PREPARED', ','.join(modules), flush=True)


def verify(root, env, deps, module, log=None):
    path = manifest(root, module)
    script = root / SCRIPT_NAME
    require(path.is_file() and not path.is_symlink() and script.is_file() and not script.is_symlink()
            and script.read_text(encoding='utf-8') == SCRIPT
            and (root/'libraries'/MODULES[module]/'build.gradle.kts').read_text(encoding='utf-8').count(APPLY) == 1,
            'prepared actual test closure wiring absent or drift')
    validate(json.loads(path.read_text(encoding='utf-8')), module, root, env, deps)
    if log is not None:
        require(log.read_text(encoding='utf-8').splitlines().count(MARKER + ':' + module + ':testReleaseUnitTest') == 1,
                'actual test task did not revalidate its prepared dependency closure')
