#!/usr/bin/env python3
"""Source-only regression of the host-Javac scheduler; not an Android test."""
import ast
import hashlib
from pathlib import Path
import runpy
import tempfile

HELPER = '0b77503ce28de7b12ac2d250c905b4a09439a92a'


def require(ok, why):
    if not ok:
        raise RuntimeError('host-javac scope regression: ' + why)


def actual_graph(folder, policy):
    # Compile syntax only; no module import, downloads or product execution.
    scripts = ('build-full-candidate.py', 'build-native-producer.py',
               'build-native-consumers.py', 'build-libraries.py',
               'verify-iso-library.py', 'verify-exo-decoder-library.py',
               'verify-content-type-library.py', 'verify-java-media-effects.py')
    for name in scripts:
        path = folder / name
        compile(path.read_bytes(), str(path), 'exec')
    tree = ast.parse((folder / scripts[0]).read_bytes())
    function, = (node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name == '_continue_full')
    def assignment(name):
        value, = (node.value for node in function.body if isinstance(node, ast.Assign)
                  and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                  and node.targets[0].id == name)
        return value
    structural = ast.literal_eval(assignment('structural'))
    labels = tuple(ast.literal_eval(row.elts[0]) for row in assignment('gates').elts)
    prerequisites = {}
    for key, value in zip(assignment('prerequisites').keys, assignment('prerequisites').values):
        name = ast.literal_eval(key)
        if isinstance(value, ast.Name) and value.id == 'structural':
            prerequisites[name] = structural
        else:
            entries = []
            for node in value.elts:
                if isinstance(node, ast.Starred) and isinstance(node.value, ast.Name) and node.value.id == 'structural':
                    entries.extend(structural)
                else:
                    entries.append(ast.literal_eval(node))
            prerequisites[name] = tuple(entries)
    scoped = policy['plan'](labels, prerequisites)
    require(len(scoped) == 43 and len(prerequisites[policy['PACKAGE']]) == 63,
            'actual gate graph mismatch')
    print('PASS_HOST_JAVAC_SCOPE_ACTUAL_SOURCE_GRAPH_AND_PYTHON_SYNTAX', len(labels), len(scoped),
          len(policy['DEFERRED']), 'NO_GRADLE_EXECUTION', flush=True)


def verify(scratch, *, graph=True):
    folder = Path(__file__).resolve().parent
    helper = folder / 'host-javac-scope.py'
    data = helper.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() == HELPER, 'fixed helper blob')
    m = runpy.run_path(str(helper))
    if graph:
        actual_graph(folder, m)
    deferred, host, package, disc = (m[k] for k in ('DEFERRED', 'HOST', 'PACKAGE', 'DISC'))
    old, new = m['DISC_ORIGINAL'], m['DISC_SCOPED']
    labels = (new[0], new[1], *sorted(deferred - {package}),
              *('RETAINED_' + str(i) for i in range(39)), disc, host, package)
    pr = {disc: old, package: labels[:-1]}
    require(len(m['plan'](labels, pr)) == 43 and m['plan'](labels, pr)[disc] == new
            and pr[disc] == old and len(pr[package]) == 63, 'synthetic graph isolation')
    negatives = 0
    def reject(fn):
        nonlocal negatives
        try:
            fn()
        except RuntimeError:
            negatives += 1
        else:
            raise RuntimeError('negative fixture unexpectedly accepted')
    reject(lambda: m['plan'](labels[:-1], pr))
    reject(lambda: m['plan'](labels, dict(pr, **{package: pr[package][:-1]})))
    reject(lambda: m['plan'](labels, dict(pr, **{disc: new})))
    reject(lambda: m['plan'](labels, dict(pr, **{host: ('HOST_CONTENT_TYPE_ANDROID_JUNIT',)})))
    reject(lambda: m['plan'](labels, dict(pr, **{new[0]: (disc,)})))
    log = '> Task :app:compileLeanbackReleaseJavaWithJavac\n> Task :app:compileMobileReleaseJavaWithJavac\nBUILD SUCCESSFUL\n'
    m['compile_tasks_executed'](log)
    for suffix in (' UP-TO-DATE', ' FROM-CACHE', ' NO-SOURCE', ' FAILED'):
        reject(lambda: m['compile_tasks_executed'](log.replace('LeanbackReleaseJavaWithJavac\n',
                    'LeanbackReleaseJavaWithJavac' + suffix + '\n')))
    reject(lambda: m['compile_tasks_executed'](log.splitlines()[0]))
    reject(lambda: m['compile_tasks_executed'](log + log))
    with tempfile.TemporaryDirectory(prefix='host-javac-scope-regression-', dir=scratch) as td:
        root = Path(td).resolve()
        home, work = root / 'full-gradle-home', root / 'fingmi-native-media-test'
        home.mkdir(mode=0o700)
        work.mkdir()
        media = work / 'media'
        props = media / 'gradle/wrapper/gradle-wrapper.properties'
        props.parent.mkdir(parents=True)
        props.write_text('distributionUrl=https://services.gradle.org/distributions/gradle-9.1.0-all.zip\n'
                         'distributionSha256Sum=' + m['WRAPPER_SHA256'] + '\n', encoding='utf-8')
        (work / 'logs').mkdir()
        env = {'FINGMI_FULL_DEPENDENCY_RECOVERY': '1', 'GRADLE_USER_HOME': str(home), 'JAVA_HOME': '/jdk21'}
        calls = []
        def step(*args):
            calls.append(args)
        cmd = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache', '--max-workers=2',
               '-Dorg.gradle.java.home=/jdk21', '--offline', '--no-build-cache', ':lib-exoplayer:assembleRelease']
        with m['OwnedMediaGradle'](work, media, env, {'run_step': step}, 1000) as runner:
            runner.step('one', cmd, media, env, work / 'logs', 760, 90)
            require(calls[-1][1] == ['--daemon' if a == '--no-daemon' else a for a in cmd]
                    and cmd[2] == '--no-daemon', 'only daemon flag changes')
            runner.step('host', cmd, work, env, work / 'logs', 1000, 90)
            require(calls[-1][1] == cmd, 'foreign project command changed')
            reject(lambda: runner.step('foreign', cmd, media, dict(env, GRADLE_USER_HOME=str(root)), work / 'logs', 760, 90))
            runner.stop()
            runner.stop()
            require(sum(x[0] == 'host-javac-owned-media-daemon-stop' for x in calls) == 1, 'teardown count')
            reject(lambda: runner.step('closed', cmd, media, env, work / 'logs', 760, 90))
        require(len(calls) == 3, 'unexpected fake invocation')
        (home / 'init.d').mkdir()
        reject(lambda: m['OwnedMediaGradle'](work, media, env, {'run_step': step}, 1000))
    require(negatives == 14, 'negative inventory')
    print('PASS_HOST_JAVAC_SCOPE_LOCAL_POLICY_AND_COMMAND_CONTRACT', negatives,
          'NEGATIVES_SYNTHETIC_NO_GRADLE_ANDROID', flush=True)
