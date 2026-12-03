#!/usr/bin/env python3
"""Source-only regression of the host-Javac scheduler; not an Android test."""
import ast
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time

HELPER = 'b0de3043c1b4235c6a8a9e8fdb70f18279b8fd28'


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
    hdmv_graph_regressions(policy, labels, prerequisites, scoped)
    require(len(scoped) == 44 and len(prerequisites[policy['PACKAGE']]) == 64,
            'actual gate graph mismatch')
    print('PASS_HOST_JAVAC_SCOPE_ACTUAL_SOURCE_GRAPH_AND_PYTHON_SYNTAX', len(labels), len(scoped),
          len(policy['DEFERRED']), 'NO_GRADLE_EXECUTION', flush=True)


def hdmv_graph_regressions(policy, labels, prerequisites, scoped):
    # Exercise the actual graph shared by full and host-javac, not just a
    # synthetic graph. The scope projection cannot turn a deferred test green.
    hdmv, inputs, junit, package = (policy[k] for k in
        ('HDMV', 'HDMV_INPUTS', 'DECODER_JUNIT', 'PACKAGE'))
    original = dict(prerequisites)
    require(prerequisites[hdmv] == scoped[hdmv] == inputs
            and all(p in scoped for p in inputs)
            and junit in policy['DEFERRED'] and junit not in scoped
            and hdmv not in policy['DEFERRED'] and package not in scoped
            and {hdmv, junit, *inputs} <= set(prerequisites[package]),
            'HDMV actual graph evidence and full-package boundary')
    # The exact original failure, missing AAR prerequisites, unrelated input,
    # and altered selector-test dependency must all be rejected.
    negatives = (
        (hdmv, (inputs[0], junit, inputs[1]), 'HDMV structural dependency edge drift'),
        (hdmv, (inputs[1],), 'HDMV structural dependency edge drift'),
        (hdmv, (inputs[0],), 'HDMV structural dependency edge drift'),
        (hdmv, (inputs[0], 'HOST_MPV_DECODER_ADOPTION'), 'HDMV structural dependency edge drift'),
        (junit, (inputs[1],), 'Exo decoder JUnit dependency edge drift'),
        (package, tuple(p for p in prerequisites[package] if p != junit), 'full package prerequisites drift'),
        (package, tuple(p for p in prerequisites[package] if p != hdmv), 'full package prerequisites drift'),
    )
    for label, edges, reason in negatives:
        changed = dict(prerequisites, **{label: edges})
        try:
            policy['plan'](labels, changed)
        except RuntimeError as exc:
            require(str(exc) == 'host-javac scope: ' + reason, 'unrelated HDMV graph rejection')
        else:
            raise AssertionError('HDMV graph mutation accepted: ' + label)
    require(prerequisites == original and policy['plan'](labels, prerequisites) == scoped,
            'HDMV scope projection mutated the full graph')
    print('PASS_HDMV_SAME_RUN_AAR_DEPENDENCY_GRAPH', len(negatives),
          'NEGATIVES_FULL_JUNIT_AND_HDMV_MANDATORY_NO_GRADLE', flush=True)


def step_receipt_regressions(folder):
    # Execute the real wrapper with bounded local children, never Gradle.
    import contextlib
    import io
    import json
    import os
    import re
    import signal
    source = folder / 'build-native-producer.py'
    wanted = {'require', 'redacted_step_argv', 'step_receipt', 'run_step'}
    nodes = [node for node in ast.parse(source.read_bytes()).body
             if isinstance(node, ast.FunctionDef) and node.name in wanted]
    require(len(nodes) == len(wanted), 'native receipt functions')
    ns = dict(subprocess=subprocess, time=time, Path=Path, json=json,
              os=os, re=re, signal=signal)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), ns)
    redact, step = ns['redacted_step_argv'], ns['run_step']
    secret = 'synthetic-sensitive-argument'
    argv = ['bash', 'gradlew', ':lib-common:assembleRelease', '-Pkey=' + secret,
            '/fixture/' + secret, 'https://example.invalid/' + secret]
    require(redact(argv) == argv[:3] + ['<redacted>'] * 3,
            'receipt argv allowlist')
    require(len(redact(argv * 20)) == 64, 'receipt argv bound')
    with tempfile.TemporaryDirectory(prefix='native-receipts-') as tmp:
        work = Path(tmp)
        for label, code, timeout, expected, status in (
                ('fixture-ok', 'pass', 5, 0, 'EXITED'),
                ('fixture-nonzero', 'raise SystemExit(7)', 5, 7, 'EXITED'),
                ('fixture-timeout', 'import time; time.sleep(4)', 0.1, 124, 'TIMEOUT'),
                ('fixture-expired', 'pass', 5, None, 'NOT_STARTED_DEADLINE')):
            out = io.StringIO()
            failed = False
            with contextlib.redirect_stdout(out):
                try:
                    step(label, [sys.executable, '-c', code, secret], work,
                         dict(os.environ, RECEIPT_FIXTURE_SECRET=secret), work,
                         time.monotonic() + (-1 if expected is None else 10), timeout)
                except RuntimeError:
                    failed = True
            require(failed == (expected != 0), 'receipt preserves failure')
            records = [json.loads(line.split(' ', 1)[1])
                       for line in out.getvalue().splitlines()
                       if line.startswith('NATIVE_STEP_RECEIPT ')]
            require(len(records) == 1, 'one actual receipt')
            record = records[0]
            require(record['step'] == label and record['exit'] == expected
                    and record['status'] == status, 'actual receipt status')
            require(record['argv'][-2:] == ['<redacted>', '<redacted>']
                    and secret not in json.dumps(record)
                    and record['elapsed_s'] >= 0, 'receipt redaction and elapsed')
            require(record['timeout_s'] == (0 if expected is None else timeout),
                    'receipt effective timeout')
        # At the real launch boundary, insufficient time must not create a
        # log or run the child even if an earlier admission had passed.
        out = io.StringIO()
        marker = work / 'launched'
        command = [sys.executable, '-c',
                   'from pathlib import Path; Path(__import__("sys").argv[1]).touch()',
                   str(marker)]
        with contextlib.redirect_stdout(out):
            try:
                step('fixture-short-minimum', command, work, dict(os.environ), work,
                     time.monotonic() + 2, 5, minimum_timeout=3)
            except RuntimeError as exc:
                require(str(exc) == 'native build deadline before fixture-short-minimum',
                        'insufficient launch diagnostic')
            else:
                raise AssertionError('short minimum launched')
        records = [json.loads(line.split(' ', 1)[1])
                   for line in out.getvalue().splitlines() if line.startswith('NATIVE_STEP_RECEIPT ')]
        require(len(records) == 1 and records[0]['status'] == 'NOT_STARTED_INSUFFICIENT_BUDGET'
                and records[0]['exit'] is None and records[0]['timeout_s'] == 0
                and not marker.exists() and not (work / 'fixture-short-minimum.log').exists(),
                'short launch did not fail before process creation')
        step('fixture-adequate-minimum', command, work, dict(os.environ), work,
             time.monotonic() + 10, 5, minimum_timeout=3)
        require(marker.is_file(), 'adequate minimum did not run')
    print('PASS_NATIVE_STEP_MINIMUM_ADMISSION_REAL_CHILDREN_NO_GRADLE', flush=True)
    print('PASS_NATIVE_STEP_RECEIPTS_LOCAL_CHILDREN_NO_GRADLE', flush=True)


def budget_regressions(folder, policy):
    window = policy['full_native_window']
    require(window(100, 585) == (3865, 4390), 'observed 485s preparation')
    require(window(100, 670) == (3780, 4390), 'full admission clipped by job')
    require(window(100, 800) == (3650, 4390), 'slower preparation clips native only')
    require(window(100, 100) == (3900, 3940), 'fast preparation bounded by cap')
    require(window(100, 1000) == (3450, 4390), 'late preparation clips native only')
    for prep, observed_old_host in ((499.5, 848), (529.8, 638)):
        outer, end = window(100, 100 + prep)
        inner = end - (100 + prep)
        require(abs(outer - (4350 - prep)) < 1e-6
                and abs(inner - (4290 - prep)) < 1e-6,
                'observed preparation admission')
        require(60 + prep + outer + 90 <= 4500 and inner + 60 <= outer,
                'job and cleanup envelope')
        # Counterfactual only: same earlier work, new absolute deadline.
        # Must allow the observed host duration and all downstream floors.
        host_remaining = observed_old_host + inner - 3420
        require(host_remaining >= policy['FULL_RESERVE_SECONDS'],
                'observed host replay does not fit reserve')
    require(policy['HOST_APK_AUDIT_SECONDS'] == 120
            and policy['HOST_ASSEMBLY_CAP_SECONDS'] == 600
            and policy['HOST_ASSEMBLY_MIN_SECONDS'] == 510
            and policy['HOST_PACKAGE_RESERVE_SECONDS'] == 665
            and policy['HOST_AVIF_REBUILD_ALLOWANCE_SECONDS'] == 90
            and policy['FULL_RESERVE_SECONDS'] == 965,
            'explicit phase budget composition')
    compile_window = policy['host_compile_window']
    package_windows = policy['host_package_windows']
    assembly_window = policy['host_assembly_window']
    require(compile_window(2000, 1035) == 1335, 'exact host admission')
    require(package_windows(2000, 1335) == (1365, 1880), 'exact guard and assembly')
    require(assembly_window(2000, 1370) == 1880, 'exact assembly floor')
    require(1880 - 1365 == 515 and 2000 - 1880 == 120,
            'guard handoff and audit reserve')
    # One second short, and the actual failed run's 346s package window.
    for fn, args, label in (
            (compile_window, (2000, 1036), 'full-host-actual-compile'),
            (package_windows, (2000, 1336), 'unsigned-task-guard-negative-graph'),
            (assembly_window, (2000, 1371), 'full-host-unsigned-apks'),
            (assembly_window, (2000, 1534), 'full-host-unsigned-apks')):
        try:
            fn(*args)
        except RuntimeError as exc:
            require(str(exc) == 'native build deadline before ' + label,
                    'precise insufficient budget diagnostic')
        else:
            raise AssertionError('insufficient phase window accepted ' + label)
    print('PASS_FULL_HOST_HARD_PHASE_RESERVES_OBSERVED_WINDOWS_2_AND_NEGATIVES_4', flush=True)
    for started, now in ((100, 3900), (100, 99), (float('nan'), 100), (100, float('inf'))):
        try:
            window(started, now)
        except RuntimeError as exc:
            if (started, now) == (100, 3900):
                require(str(exc) == 'native build deadline before full-native-admission',
                        'admission diagnostic grammar')
        else:
            raise AssertionError('invalid/expired full admission accepted')
    # Exercise the exact native output wrapper with real, owned local children.
    # No producer import, native input, Gradle, Android or device is needed.
    source = folder / 'build-native-producer.py'
    parsed = ast.parse(source.read_bytes())
    wanted = {'require', 'budget_timeout', 'output'}
    nodes = [node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name in wanted]
    require(len(nodes) == len(wanted), 'budget regression source functions absent')
    ns = {'subprocess': subprocess, 'time': time}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), ns)
    bound, out = ns['budget_timeout'], ns['output']
    require(bound(None, 120, 'apk-verification') == 120, 'non-audit output cap')
    require(bound(time.monotonic() + 5, 0.25, 'apk-verification') == 0.25, 'audit local cap')
    require(0 < bound(time.monotonic() + 0.5, 120, 'apk-verification') <= 0.5, 'audit shared cap')
    for completed, expected in ((False, 'native build deadline before apk-verification'),
                                (True, 'native step failed: apk-verification-deadline-after-check')):
        try:
            bound(time.monotonic() - 1, 120, 'apk-verification', completed=completed)
        except RuntimeError as exc:
            require(str(exc) == expected, 'audit deadline diagnostic grammar')
        else:
            raise AssertionError('expired APK audit accepted')
    require(out([sys.executable, '-c', 'print("owned-budget-child")'], folder, {},
                deadline=time.monotonic() + 5) == 'owned-budget-child', 'real child output')
    try:
        out([sys.executable, '-c', 'import time; time.sleep(2)'], folder, {},
            deadline=time.monotonic() + 0.1)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError('real child escaped remaining APK audit deadline')
    print('PASS_FULL_NATIVE_ADMISSION_AND_APK_AUDIT_BUDGET_LOCAL_NO_GRADLE', flush=True)


def repository_init_regressions(folder, scratch):
    # Use the existing installer and exact policy bytes. Only run_step is a
    # recording boundary: these tests never execute Gradle or a real daemon.
    install = runpy.run_path(str(folder / 'build-libraries.py'))['install_repository_policy']
    source = folder / 'host-javac-scope.py'
    raw_policy = (folder / 'gradle-repositories.init.gradle').read_bytes()
    negatives = 0
    def reject(fn):
        nonlocal negatives
        try:
            fn()
        except RuntimeError as exc:
            require(str(exc).startswith('host-javac scope:'), 'unrelated init rejection')
            negatives += 1
        else:
            raise AssertionError('unexpected owned init acceptance')
    with tempfile.TemporaryDirectory(prefix='owned-init-contract-', dir=scratch) as td:
        root = Path(td).resolve()
        candidate = root / 'candidate'
        migration = candidate / 'migration'
        migration.mkdir(parents=True)
        (migration / source.name).write_bytes(source.read_bytes())
        origin = migration / 'gradle-repositories.init.gradle'
        origin.write_bytes(raw_policy)
        origin.chmod(0o644)
        scope = runpy.run_path(str(migration / source.name))
        home = root / 'full-gradle-home'
        home.mkdir(mode=0o700)
        work = root / 'fingmi-native-media-test'
        media = work / 'media'
        props = media / 'gradle/wrapper/gradle-wrapper.properties'
        props.parent.mkdir(parents=True)
        props.write_text('distributionUrl=https://services.gradle.org/distributions/gradle-9.1.0-all.zip\n'
                         'distributionSha256Sum=' + scope['WRAPPER_SHA256'] + '\n')
        (work / 'logs').mkdir()
        env = {'FINGMI_FULL_DEPENDENCY_RECOVERY': '1', 'GRADLE_USER_HOME': str(home),
               'JAVA_HOME': '/jdk21'}
        install(candidate, home, env, True)
        install(candidate, home, env, False)
        calls = []
        def step(*args):
            calls.append(args)
        def owned(full=False, context=None):
            return scope['OwnedMediaGradle'](work, media, env if context is None else context,
                                            {'run_step': step}, 1000, full=full)
        target = home / 'init.d/fingmi-repositories.init.gradle'
        cmd = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache', '--max-workers=2',
               '-Dorg.gradle.java.home=/jdk21', '--offline', '--no-build-cache', ':lib-exoplayer:assembleRelease']
        for full in (False, True):
            calls.clear()
            with owned(full) as runner:
                runner.step('owned-init', cmd, media, env, work / 'logs', 700, 90)
                require(calls[-1][1] == ['--daemon' if c == '--no-daemon' else c for c in cmd],
                        'init policy changed command or offline mode')
            require(len(calls) == 2 and calls[-1][1] == ['bash', 'gradlew', '--stop', '--offline']
                    and calls[-1][3]['FINGMI_REPOSITORY_POLICY_HOME'] == str(home),
                    'policy lost during owned stop')
        calls.clear()
        runner = owned(True)
        for name in ('init.gradle', 'init.gradle.kts'):
            path = home / name
            path.write_text('// unreviewed\n')
            reject(owned)
            path.unlink()
            path.symlink_to(root / 'absent')
            reject(owned)
            path.unlink()
        reject(lambda: owned(context={k: v for k, v in env.items() if k != 'FINGMI_REPOSITORY_POLICY_HOME'}))
        reject(lambda: owned(context=dict(env, FINGMI_REPOSITORY_POLICY_HOME=str(root))))
        extra = target.parent / 'other.gradle.kts'
        extra.write_text('// extra\n')
        reject(owned)
        extra.unlink()
        extra.mkdir()
        reject(owned)
        extra.rmdir()
        target.write_bytes(raw_policy + b'// drift\n')
        reject(owned)
        origin.write_bytes(target.read_bytes())
        reject(owned)
        origin.write_bytes(raw_policy)
        target.write_bytes(raw_policy)
        saved = root / 'saved-policy'
        target.rename(saved)
        reject(owned)
        target.symlink_to(saved)
        reject(owned)
        target.unlink()
        target.symlink_to(root / 'absent')
        reject(owned)
        target.unlink()
        import os
        os.link(saved, target)
        reject(owned)
        target.unlink()
        saved.rename(target)
        alias = root / 'saved-init-directory'
        target.parent.rename(alias)
        target.parent.symlink_to(alias, target_is_directory=True)
        reject(owned)
        target.parent.unlink()
        alias.rename(target.parent)
        for path, mode, restore in ((home, 0o755, 0o700), (target.parent, 0o755, 0o700),
                                    (target, 0o644, 0o600), (origin, 0o666, 0o644)):
            path.chmod(mode)
            reject(owned)
            path.chmod(restore)
        origin.rename(saved)
        reject(owned)
        origin.symlink_to(saved)
        reject(owned)
        origin.unlink()
        saved.rename(origin)
        target.rename(saved)
        renamed = target.parent / 'renamed.init.gradle'
        saved.rename(renamed)
        reject(owned)
        renamed.rename(target)
        target.write_bytes(raw_policy + b'// drift after construction\n')
        reject(lambda: runner.step('changed-init', cmd, media, env, work / 'logs', 700))
        require(not calls, 'changed policy reached producer')
        target.write_bytes(raw_policy)
        changed_env = {k: v for k, v in env.items() if k != 'FINGMI_REPOSITORY_POLICY_HOME'}
        target.rename(saved)
        target.parent.rmdir()
        reject(lambda: runner.step('dropped-policy', cmd, media, changed_env, work / 'logs', 700))
        target.parent.mkdir(mode=0o700)
        saved.rename(target)
        # Source origin is bound to the same candidate, even with correct bytes.
        foreign = runpy.run_path(str(source))
        reject(lambda: foreign['OwnedMediaGradle'](work, media, env, {'run_step': step}, 1000))
        runner.step('unchanged-init', cmd, media, env, work / 'logs', 700)
        target.write_bytes(raw_policy + b'// drift before stop\n')
        before = len(calls)
        reject(runner._stop_daemons)
        require(len(calls) == before, 'unsafe init executed on stop')
        target.write_bytes(raw_policy)
        runner.stop()
        require(calls[-1][1] == ['bash', 'gradlew', '--stop', '--offline'], 'valid stop failed')
    require(negatives == 26, 'owned init negative inventory ' + str(negatives))
    print('PASS_OWNED_REPOSITORY_INIT_CONTRACT', negatives, 'NEGATIVES_NO_GRADLE', flush=True)


def verify(scratch, *, graph=True):
    folder = Path(__file__).resolve().parent
    helper = folder / 'host-javac-scope.py'
    data = helper.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() == HELPER, 'fixed helper blob')
    m = runpy.run_path(str(helper))
    if graph:
        actual_graph(folder, m)
    budget_regressions(folder, m)
    step_receipt_regressions(folder)
    deferred, host, package, disc = (m[k] for k in ('DEFERRED', 'HOST', 'PACKAGE', 'DISC'))
    old, new = m['DISC_ORIGINAL'], m['DISC_SCOPED']
    hdmv, inputs, junit = (m[k] for k in ('HDMV', 'HDMV_INPUTS', 'DECODER_JUNIT'))
    labels = (new[0], new[1], *inputs, *sorted(deferred - {package}),
              *('RETAINED_' + str(i) for i in range(37)), hdmv, disc, host, package)
    pr = {disc: old, hdmv: inputs, junit: (inputs[0],), package: labels[:-1]}
    require(len(m['plan'](labels, pr)) == 44 and m['plan'](labels, pr)[disc] == new
            and pr[disc] == old and len(pr[package]) == 64, 'synthetic graph isolation')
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
        calls.clear()
        def full_step(*args):
            calls.append(args)
            if args[0] == 'failed-media':
                raise RuntimeError('original media failure')
        with m['OwnedMediaGradle'](work, media, env, {'run_step': full_step}, 1000, full=True) as runner:
            require(runner.reserve_seconds == 965, 'full host reserve')
            runner.step('full-media', cmd, media, env, work / 'logs', 700, 90)
            require(calls[-1][1] == ['--daemon' if a == '--no-daemon' else a for a in cmd],
                    'full only daemon flag changes')
            try:
                runner.step('failed-media', cmd, media, env, work / 'logs', 700, 90)
            except RuntimeError as exc:
                require(str(exc) == 'original media failure', 'media failure was masked')
            else:
                raise RuntimeError('media failure swallowed')
            require(calls[-1][0] == 'full-candidate-owned-media-daemon-stop'
                    and calls[-1][5:7] == (1000, 30), 'stop before rollback and reserved host deadline')
            runner.step('independent-media', cmd, media, env, work / 'logs', 700, 90)
            require(calls[-1][1] == cmd, 'failed daemon reused')
            runner.stop()
        require([x[0] for x in calls] == ['full-media', 'failed-media',
                'full-candidate-owned-media-daemon-stop', 'independent-media'], 'no retry or duplicate teardown')
        received = []
        def minimum_step(*args, **kwargs):
            received.append((args, kwargs))
        with m['OwnedMediaGradle'](work, media, env, {'run_step': minimum_step}, 2000, full=True) as runner:
            runner.step('full-host-unsigned-apks', cmd, work, env, work / 'logs',
                        1880, 600, minimum_timeout=510)
        require(len(received) == 1 and received[0][0][1] == cmd
                and received[0][0][5:7] == (1880, 600)
                and received[0][1] == {'minimum_timeout': 510}, 'host launch floor forwarded')
        calls.clear()
        def failed_stop(*args):
            calls.append(args)
            if args[0] in ('failed-media', 'full-candidate-owned-media-daemon-stop'):
                raise RuntimeError('injected failure')
        try:
            with m['OwnedMediaGradle'](work, media, env, {'run_step': failed_stop}, 1000, full=True) as runner:
                runner.step('failed-media', cmd, media, env, work / 'logs', 700, 90)
        except SystemExit as exc:
            require(exc.code == 1, 'unconfirmed teardown must abort')
        else:
            raise RuntimeError('unconfirmed teardown allowed continuation')
        require([x[0] for x in calls] == ['failed-media', 'full-candidate-owned-media-daemon-stop'],
                'teardown failure repeated')
        calls.clear()
        try:
            with m['OwnedMediaGradle'](work, media, env, {'run_step': failed_stop}, 1000, full=True) as runner:
                runner.step('full-media', cmd, media, env, work / 'logs', 700, 90)
                raise ValueError('original body failure')
        except ValueError as exc:
            require(str(exc) == 'original body failure', 'body failure masked by cleanup')
        else:
            raise RuntimeError('body failure swallowed')
        require([x[0] for x in calls] == ['full-media', 'full-candidate-owned-media-daemon-stop'],
                'unexpected abort cleanup invocations')
        print('PASS_FULL_OWNED_MEDIA_DAEMON_LOCAL_FAILURE_AND_RESERVE_POLICY_NO_GRADLE', flush=True)
        (home / 'init.d').mkdir()
        reject(lambda: m['OwnedMediaGradle'](work, media, env, {'run_step': step}, 1000))
    require(negatives == 14, 'negative inventory')
    print('PASS_HOST_JAVAC_SCOPE_LOCAL_POLICY_AND_COMMAND_CONTRACT', negatives,
          'NEGATIVES_SYNTHETIC_NO_GRADLE_ANDROID', flush=True)
    repository_init_regressions(folder, scratch)
