#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Resolve the actual AGP Test's fixed Gradle JaCoCo agent, not a detached graph.

Gradle v9.1.0 JacocoPlugin.java a1b48f489e43ef65bbdcde82a77a6394697f638c
defaults to 0.8.13 and wires jacocoAgent to JacocoAgentJar (79154ae8...).
The full native-media-gradle invocation used to populate this cache implicitly.
No change to coverage policy, Gradle/Maven repos, SDK, or the existing PCM lock.
"""
import json
from pathlib import Path
import runpy

COORD = 'org.jacoco:org.jacoco.agent:0.8.13'
NAME = 'org.jacoco.agent-0.8.13.jar'
# Independently matching fixed Gradle verification metadata:
# WorksApplications/Sudachi@434f31d8af6ef99eee97c57317e5f097dfdfe561
# 5cfb301fb8148e09f4138b62c9f68e30d3ede4d1
# eclipse-hara/hara-ddiclient@c52a490a0d1cd465d0835ad808130e983839d679
# 14b1d716c743bfc648bd70bdc2eba64ea2aaa68d
# checkout/checkout-sdk-java@1565cd4676c829def75935b05b2aa80d8aa41bb3
# 4cff12461aa17f543526cb037777e891d0e684dd
SHA = '9db3c9d5d74fa870b261b64a3082412e1bd6e22e9fa98f4737b1bff8af9cc64d'
POM_SHA = '6aeb947fdf3ccf5425c9dab8d683d6bbe30f0928c45a702e62558c6e55e644b7'
DEPS = 'b754e018473bfc1e6457ae5e6e1c2607a9aa1f51'
CLOSURE = '98212fc17f8eed08779a88886bc06f2dc51906b6'
MODULES = {'lib-exoplayer': 'exoplayer', 'lib-ui': 'ui'}
SCRIPT_NAME = 'fingmi-fixed-jacoco-agent.gradle'
APPLY = 'apply(from = rootProject.file("' + SCRIPT_NAME + '"))'
TASK = 'fingmiPrepareJacocoAgent'
SCRIPT = """import groovy.json.JsonOutput
import org.gradle.api.artifacts.component.ModuleComponentIdentifier
import org.gradle.api.tasks.testing.Test
import org.gradle.testing.jacoco.plugins.JacocoPluginExtension
import org.gradle.testing.jacoco.plugins.JacocoTaskExtension
import java.security.MessageDigest

def coordinate = 'org.jacoco:org.jacoco.agent:0.8.13'
def filename = 'org.jacoco.agent-0.8.13.jar'
def expectedSha = '9db3c9d5d74fa870b261b64a3082412e1bd6e22e9fa98f4737b1bff8af9cc64d'
def modules = [':lib-exoplayer':'exoplayer', ':lib-ui':'ui']
if (!modules.containsKey(project.path) ||
    projectDir.canonicalFile != rootProject.file('libraries/' + modules[project.path]).canonicalFile) {
    throw new GradleException('unexpected JaCoCo consumer module')
}
def actualAgent = {
    def tool = project.extensions.getByType(JacocoPluginExtension)
    if (tool.toolVersion != '0.8.13') throw new GradleException('JaCoCo tool version drift')
    def test = project.tasks.named('testReleaseUnitTest', Test).get()
    def coverage = test.extensions.getByType(JacocoTaskExtension)
    def configuration = project.configurations.getByName('jacocoAgent')
    if (!configuration.canBeResolved || test.path != project.path + ':testReleaseUnitTest') {
        throw new GradleException('actual release JaCoCo configuration absent')
    }
    def artifacts = configuration.incoming.artifacts.artifacts.toList()
    if (artifacts.size() != 1) throw new GradleException('JaCoCo artifact closure drift')
    def artifact = artifacts[0]
    def id = artifact.id.componentIdentifier
    if (!(id instanceof ModuleComponentIdentifier) ||
        id.group + ':' + id.module + ':' + id.version != coordinate ||
        artifact.file.name != filename || configuration.files != ([artifact.file] as Set)) {
        throw new GradleException('unexpected actual JaCoCo agent variant')
    }
    def digest = MessageDigest.getInstance('SHA-256')
    artifact.file.withInputStream { stream ->
        byte[] buffer = new byte[65536]
        int n
        while ((n = stream.read(buffer)) != -1) digest.update(buffer, 0, n)
    }
    def hash = digest.digest().encodeHex().toString()
    if (hash != expectedSha) throw new GradleException('fixed published JaCoCo agent SHA-256 mismatch')
    [coordinate: coordinate, file: artifact.file.canonicalPath, sha256: hash,
     enabled: coverage.enabled, task: test.path, configuration: project.path + ':jacocoAgent']
}
tasks.register('fingmiPrepareJacocoAgent') {
    doLast {
        def row = actualAgent()
        rootProject.file('resolved.json').text = JsonOutput.toJson([row])
        println('FIXED_JACOCO_ACTUAL_CONFIGURATION ' + row.configuration + ' ' + coordinate + ' ' + row.sha256)
    }
}
tasks.withType(Test).configureEach {
    if (name == 'testReleaseUnitTest') {
        doFirst {
            def row = actualAgent()
            if (row.task != path) throw new GradleException('actual JaCoCo test task mismatch')
            println('FIXED_JACOCO_ACTUAL_TEST_AGENT ' + path + ' ' + row.sha256)
        }
    }
}
"""


def require(ok, why):
    if not ok:
        raise RuntimeError('fixed JaCoCo agent: ' + why)


def helper(src, position):
    return runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py', DEPS)))


def closure_helper(src, position):
    return runpy.run_path(str(position['fixed'](src, 'migration/prepare-host-test-closure.py', CLOSURE)))


def prepare_host_test_closure(src, root, env, deadline, position, modules):
    deps = helper(src, position)
    deps['verify_sdk'](env)
    closure_helper(src, position)['prepare'](root, env, deadline, deps, modules)


def manifest(root, module):
    require(module in MODULES, 'unexpected module')
    return root / ('fingmi-jacoco-' + module + '.json')


def cache_identity(row, env, deps, module):
    require(isinstance(row, dict) and set(row) == {
        'coordinate', 'file', 'sha256', 'enabled', 'task', 'configuration'},
        'actual configuration report shape')
    require(row['coordinate'] == COORD and row['sha256'] == SHA
            and isinstance(row['enabled'], bool)
            and row['task'] == ':' + module + ':testReleaseUnitTest'
            and row['configuration'] == ':' + module + ':jacocoAgent',
            'actual test/configuration identity drift')
    path = Path(row['file'])
    cache = Path(env.get('GRADLE_USER_HOME', str(Path.home()/'.gradle'))).resolve()/'caches/modules-2/files-2.1'
    require(path.name == NAME, 'agent filename drift')
    size, sha, actual = deps['verify_cache_file'](path, cache, COORD, {'0.8.13'}, SHA)
    # Maven metadata must come from the original normal Gradle resolution.
    # The pinned POM, when present, must have the proper hash-directory and
    # published bytes too; do not create or alter any cache metadata.
    poms = sorted((cache/'org.jacoco'/'org.jacoco.agent'/'0.8.13').glob('*/org.jacoco.agent-0.8.13.pom'))
    require(len(poms) == 1, 'original fixed agent POM absent/ambiguous')
    pom = poms[0]
    require(pom.is_file() and pom.resolve() == pom
            and pom.parent.name == deps['gradle_sha1_directory'](deps['digest'](pom, 'sha1'))
            and deps['digest'](pom) == POM_SHA, 'published agent POM identity drift')
    return {'row': row, 'bytes': size, 'sha256': sha, 'cache_file': str(actual),
            'pom_sha256': POM_SHA}


def prepare(src, root, env, deadline, position, module):
    deps = helper(src, position)
    deps['verify_sdk'](env)
    closure = closure_helper(src, position)
    if closure['manifest'](root, module).exists():
        closure['verify'](root, env, deps, module)
    else:
        closure['prepare'](root, env, deadline, deps, (module,))
    dest = manifest(root, module)
    require(not dest.exists(), 'duplicate agent preparation')
    gradle = root / 'libraries' / MODULES[module] / 'build.gradle.kts'
    data = gradle.read_text(encoding='utf-8')
    require(APPLY not in data, 'duplicate actual agent probe')
    script = root / SCRIPT_NAME
    if script.exists():
        require(script.is_file() and not script.is_symlink()
                and script.read_text(encoding='utf-8') == SCRIPT, 'agent probe script drift')
    else:
        with script.open('x', encoding='utf-8') as out:
            out.write(SCRIPT)
    with gradle.open('a', encoding='utf-8') as out:
        out.write('\n' + APPLY + '\n')
    task = ':' + module + ':' + TASK
    label = 'actual-jacoco-' + module
    def read():
        rows = json.loads((root / 'resolved.json').read_text(encoding='utf-8'))
        require(isinstance(rows, list) and len(rows) == 1, 'actual agent closure')
        return cache_identity(rows[0], env, deps, module)
    rc, reason = deps['attempt'](root, env, label + '-cache', True, deadline, task)
    if rc == 0:
        result = read()
        print('FIXED_JACOCO_AGENT_ALREADY_CACHED', module, flush=True)
    else:
        require(reason == 'CACHE_MISS' and not deps['limited'](env),
                module + ' cannot prepare normal repository: ' + reason)
        # Existing resolver owns normal Maven retry/throttle semantics.
        # No second cache attempt, no retries for rate limit or other errors.
        rc, reason = deps['attempt'](root, env, label + '-prepare', False, deadline, task)
        if rc and reason == 'TRANSIENT_CENTRAL' and not deps['limited'](env):
            import time
            require(deadline - time.monotonic() > 35, 'insufficient gateway retry budget')
            print('FIXED_JACOCO_RETRY_ONCE_CENTRAL_502_504_WAIT_30S', module, flush=True)
            time.sleep(30)
            require(not deps['limited'](env), 'rate limit before retry')
            rc, reason = deps['attempt'](root, env, label + '-retry', False, deadline, task)
        require(rc == 0, module + ' original repository preparation failed: ' + reason)
        online = read()
        rc, reason = deps['attempt'](root, env, label + '-offline-verify', True, deadline, task)
        require(rc == 0, module + ' actual agent offline replay failed: ' + reason)
        result = read()
        require(result == online, 'online/offline actual agent bytes/model drift')
        print('PASS_FIXED_JACOCO_AGENT_NORMAL_ONLINE_THEN_OFFLINE', module, flush=True)
    with dest.open('x', encoding='utf-8') as out:
        json.dump(result, out, sort_keys=True)
    print('PASS_FIXED_ACTUAL_JACOCO_AGENT', module, COORD, result['bytes'], SHA, POM_SHA,
          'coverage_enabled=' + str(result['row']['enabled']), flush=True)


def verify(src, root, env, position, module, log=None):
    deps = helper(src, position)
    deps['verify_sdk'](env)
    closure_helper(src, position)['verify'](root, env, deps, module, log)
    path = manifest(root, module)
    require(path.is_file() and not path.is_symlink(), 'verified actual agent not prepared: ' + module)
    result = json.loads(path.read_text(encoding='utf-8'))
    require(cache_identity(result['row'], env, deps, module) == result,
            'same-run actual agent cache identity drift')
    script = root / SCRIPT_NAME
    require(script.is_file() and not script.is_symlink()
            and script.read_text(encoding='utf-8') == SCRIPT
            and (root/'libraries'/MODULES[module]/'build.gradle.kts').read_text(encoding='utf-8').count(APPLY) == 1,
            'actual agent probe wiring drift')
    if log is not None:
        marker = 'FIXED_JACOCO_ACTUAL_TEST_AGENT :' + module + ':testReleaseUnitTest ' + SHA
        require(log.read_text(encoding='utf-8').splitlines().count(marker) == 1,
                'actual test did not consume fixed agent configuration')

def run_test_step(producer, label, command, root, env, logs, deadline, timeout, module, classes):
    # The ordinary runner step remains authoritative. Emit the exact selected
    # XML reports on either outcome so a short Gradle console tail cannot hide
    # an executed assertion or the original SurfaceView NPE stack again.
    import xml.etree.ElementTree as ET
    try:
        producer['run_step'](label, command, root, env, logs, deadline, timeout)
    finally:
        for clazz in classes:
            reports = list((root/'libraries'/MODULES[module]).rglob('TEST-' + clazz + '.xml'))
            if len(reports) != 1:
                print('ACTUAL_SELECTED_JUNIT_XML_COUNT', module, clazz, len(reports), flush=True)
                continue
            try:
                path = reports[0]
                require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4*1024*1024,
                        'selected JUnit report size/type')
                report = ET.parse(path).getroot()
                cases = report.findall('testcase')
                print('ACTUAL_SELECTED_JUNIT_XML', module, clazz,
                      json.dumps({k: report.get(k) for k in ('tests','failures','errors','skipped')},
                                 sort_keys=True), flush=True)
                for case in cases:
                    failure = next((case.find(k) for k in ('failure','error','skipped')
                                    if case.find(k) is not None), None)
                    print('ACTUAL_SELECTED_JUNIT_CASE', clazz, case.get('name'),
                          failure.tag if failure is not None else 'pass', flush=True)
                    if failure is not None:
                        print('ACTUAL_SELECTED_JUNIT_FAILURE',
                              json.dumps({'class': clazz, 'case': case.get('name'),
                                          'message': (failure.get('message') or '')[:1200],
                                          'stack': (failure.text or '').splitlines()[:36]},
                                         ensure_ascii=True), flush=True)
                if clazz.endswith('.SurfaceFrameFixtureContractTest'):
                    for node in report.findall('.//system-out'):
                        lines = (node.text or '').splitlines()
                        for index, line in enumerate(lines):
                            if 'NullPointerException' in line:
                                print('ACTUAL_STOCK_SURFACE_FRAME_STACK',
                                      json.dumps(lines[index:index+32], ensure_ascii=True), flush=True)
                                break
            except Exception as exc:
                # Diagnostic only; the original run_step and exact XML gates
                # still fail closed. Never convert a report error to a pass.
                print('ACTUAL_SELECTED_JUNIT_REPORT_DIAGNOSTIC_ERROR', module, clazz,
                      type(exc).__name__, str(exc)[:400], flush=True)
