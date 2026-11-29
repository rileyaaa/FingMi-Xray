#!/usr/bin/env python3
"""Verify the fixed TV host source, reviewed port and actual local candidate.

Read-only local Git objects; no source substitution, fetch, signing or packaging.
"""
import hashlib
import json
from pathlib import Path
import subprocess

TV = 'd3a0b84b24cf6628d72a4dbc2be453875b005536'
TV_TREE = '82953e314d3009f039bb220db05ca537e0eadc92'
PLAN = '84313f28efc294ef2661c9d1bd0f146e10babc33'
PORTS = {
    'app/build.gradle': ('4db9cae3dcf725ee039bcfe8307dd320039d2f83',
                         '2b23d58023175cddb475758fa75d2f3adaaa0a8c',
                         "    implementation project(':catvod')",
                         "    implementation project(':catvod')\n    implementation project(':xray')\n    implementation project(':tv-recovery')"),
    'settings.gradle': ('2676642e1bf14dda12ecf06aca1321b0a05a6fa3',
                        '5b2c701a7d96c4651ea6d5b6f755d71af291e555',
                        "include ':thunder'\nrootProject.name = \"TV\"",
                        "include ':thunder'\ninclude ':libxray'\ninclude ':xray'\ninclude ':tv-recovery'\nrootProject.name = \"TV\""),
}
FIXED = {
    'runtime/build.gradle': 'ec26527b2e102c84fe26a4db40913d2c99d90491',
    'runtime/settings.gradle': 'f2f052ac9114ec52a6516b24e1c296c8cd934e36',
    'gradle/libs.versions.toml': 'ffe897ef8fb96cc9e722893100d404fa66b186ce',
    'buildSrc/build.gradle': '0d5de26e1f9be6036f1d170ba31b17ea93bd89fc',
    'buildSrc/settings.gradle': 'e9c7ce8ffca0b92d0b942d3a7ba63f45ad9ab236',
}
FIXED.update({'buildSrc/src/main/groovy/com/fongmi/gradle/' + name + '.groovy': sha
              for name, sha in {
    'AbiApkPackaging': '3bc5f446c770d26de0091010aa201338692feb57',
    'MpvNativeLibraries': '726d9dd79b9daee0b968c8a83eea510383f040f1',
    'PreparePythonAarTask': '281b54ded05fdf11d0289d3e2a042fc8b9db89c2',
    'PrepareRuntimeIconTask': 'b6c7d949188cde93d0ddcc87264c98856a215419',
    'PrepareRuntimeTask': '29dee59ab4b2054e72a6cc48b975a33404bfd684',
    'PythonAppAssetsTask': 'a66cc9da919735318b270a456ee13d6404f40e0d',
    'VerifyMpvNativeTask': '2c7f1d37590c0430320f1dc77b0f9062fcbef13d',
    'VerifyPythonWheelsTask': '2f05573710df929d19e7ea0a5dcc86fdeaee6a54',
}.items()})


def require(ok, label):
    if not ok:
        raise RuntimeError('host input: ' + label)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()


def check_blob(data, expected, label):
    require(blob(data) == expected, label)


def expected_row(path):
    base, result, old, new = PORTS[path]
    return dict(path=path, base=base, result=result, edits=[[old, new]],
                provenance=dict(repository='FongMi/TV', ref=TV, source=base))


def replay(path, raw, actual, plan):
    base, result, old, new = PORTS[path]
    check_blob(raw, base, 'UPSTREAM_BLOB_DRIFT ' + path)
    rows = [row for row in plan['rows'] if row['path'] == path]
    require(rows == [expected_row(path)] and not any(row['path'] == path for row in plan['host_rows']),
            'REVIEWED_PORT_ROW_DRIFT ' + path)
    a, b = old.encode(), new.encode()
    require(raw.count(a) == 1, 'PORT_ANCHOR_DRIFT ' + path)
    patched = raw.replace(a, b, 1)
    check_blob(patched, result, 'REPLAY_BLOB_DRIFT ' + path)
    check_blob(actual, result, 'CANDIDATE_BLOB_DRIFT ' + path)
    require(actual == patched, 'CANDIDATE_REPLAY_MISMATCH ' + path)
    return patched


def load_plan(data):
    check_blob(data, PLAN, 'PORT_PLAN_BLOB_DRIFT')
    plan = json.loads(data)
    require(plan['schema'] == 1 and plan['upstream'] == TV and
            len(plan['rows']) == 14 and len(plan['host_rows']) == 51,
            'PORT_PLAN_IDENTITY_DRIFT')
    return plan


def selftest(originals, candidates, plan, plan_data=None):
    count = 0
    for path in PORTS:
        raw, actual = originals[path], candidates[path]
        replay(path, raw, actual, plan)
        count += 1
        # Use the real reviewed row and original bytes; each mutation must
        # fail its own intended layer, not merely some unrelated assertion.
        row = expected_row(path)
        changed = dict(row, edits=[[row['edits'][0][0], row['edits'][0][1] + '\n// drift']])
        for base, ported, rows, host_rows, reason in (
            (raw + b'\n', actual, [row], [], 'UPSTREAM_BLOB_DRIFT'),
            (raw, raw, [row], [], 'CANDIDATE_BLOB_DRIFT'),
            (raw, actual + b'\n', [row], [], 'CANDIDATE_BLOB_DRIFT'),
            (raw, actual, [changed], [], 'REVIEWED_PORT_ROW_DRIFT'),
            (raw, actual, [row, row], [], 'REVIEWED_PORT_ROW_DRIFT'),
            (raw, actual, [row], [row], 'REVIEWED_PORT_ROW_DRIFT'),
        ):
            try:
                replay(path, base, ported, dict(rows=rows, host_rows=host_rows))
            except RuntimeError as exc:
                require(str(exc) == 'host input: ' + reason + ' ' + path, 'SELFTEST_WRONG_REJECTION')
            else:
                raise RuntimeError('host input: SELFTEST_MUTANT_ACCEPTED ' + path)
            count += 1
    if plan_data is not None:
        load_plan(plan_data)
        count += 1
        try:
            load_plan(plan_data + b'\n')
        except RuntimeError as exc:
            require(str(exc) == 'host input: PORT_PLAN_BLOB_DRIFT', 'SELFTEST_WRONG_PLAN_REJECTION')
        else:
            raise RuntimeError('host input: SELFTEST_PLAN_MUTANT_ACCEPTED')
        count += 1
    print('PASS_NATIVE_HOST_INPUT_SELFTEST', count, flush=True)


def verify(src, env, test=False):
    src = src.resolve()

    def git(*args):
        return subprocess.check_output(['git', '--no-replace-objects', '-C', str(src), *args],
                                       env=env, stderr=subprocess.PIPE, timeout=30)

    def git_file(ref, path, sha):
        row = git('ls-tree', ref, '--', path)
        require(row == ('100644 blob ' + sha + '\t' + path + '\n').encode(),
                'GIT_TREE_ENTRY_DRIFT ' + ref + ' ' + path)
        data = git('show', ref + ':' + path)
        check_blob(data, sha, 'GIT_OBJECT_DRIFT ' + path)
        return data

    def candidate_file(path, sha):
        tracked = git_file('HEAD', path, sha)
        target = src / path
        require(target.is_file() and target.resolve() == target, 'WORKTREE_PATH_DRIFT ' + path)
        data = target.read_bytes()
        check_blob(data, sha, 'WORKTREE_BLOB_DRIFT ' + path)
        require(data == tracked, 'WORKTREE_OBJECT_MISMATCH ' + path)
        return data

    require(Path(git('rev-parse', '--show-toplevel').decode().strip()).resolve() == src,
            'CANDIDATE_ROOT_DRIFT')
    require(git('rev-parse', TV + '^{tree}').decode().strip() == TV_TREE, 'UPSTREAM_TREE_DRIFT')
    if env.get('GITHUB_SHA'):
        require(git('rev-parse', 'HEAD^').decode().strip() == env['GITHUB_SHA'], 'LOCAL_CANDIDATE_PARENT_DRIFT')
    plan_data = candidate_file('migration/recovery-port.json', PLAN)
    plan = load_plan(plan_data)
    lock_file = src / 'UPSTREAM.lock.json'
    require(lock_file.is_file() and lock_file.resolve() == lock_file and
            lock_file.read_bytes() == git('show', 'HEAD:UPSTREAM.lock.json'), 'LOCK_WORKTREE_DRIFT')
    lock = json.loads(lock_file.read_bytes())
    require(lock['upstream']['commit'] == TV and lock['upstream']['tree'] == TV_TREE and
            lock['host_port']['plan_blob'] == PLAN, 'UPSTREAM_OR_PORT_LOCK_DRIFT')
    originals, candidates = {}, {}
    for path, (base, result, _, _) in PORTS.items():
        originals[path] = git_file(TV, path, base)
        candidates[path] = candidate_file(path, result)
        replay(path, originals[path], candidates[path], plan)
        print('PASS_NATIVE_HOST_PORT_REPLAY', path, base, result, flush=True)
    for path, sha in FIXED.items():
        original = git_file(TV, path, sha)
        require(candidate_file(path, sha) == original, 'UNPORTED_HOST_INPUT_DRIFT ' + path)
    # A changed buildSrc source inventory must not be silently omitted by the
    # isolated task harness, which compiles the exact upstream build logic.
    actual = {p.relative_to(src).as_posix() for p in (src / 'buildSrc').rglob('*')
              if p.is_file() or p.is_symlink()}
    require(actual == {p for p in FIXED if p.startswith('buildSrc/')}, 'BUILDSRC_INVENTORY_DRIFT')
    if test:
        selftest(originals, candidates, plan, plan_data)
    print('PASS_NATIVE_HOST_INPUT_IDENTITY', TV, PLAN, len(PORTS), len(FIXED), flush=True)
    return {**candidates, **{path: (src / path).read_bytes() for path in FIXED}}
