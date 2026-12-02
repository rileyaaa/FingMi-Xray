#!/usr/bin/env python3
"""Offline diagnostics: historical log shapes, real local child and Javac."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
HELPER = HERE.parent / 'migration/ci-diagnostics.py'
D = runpy.run_path(str(HELPER))
JAVA = 'app/src/main/java/com/fongmi/android/tv/Test.java'


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / JAVA
        self.source.parent.mkdir(parents=True)
        self.source.write_text('package com.fongmi.android.tv; class Test { MissingThing x; }\n')
        self.log = self.root / 'fingmi-ci-log.fixture'
        self.log.mkdir()
        self.env = dict(os.environ, RUNNER_TEMP=str(self.root), FINGMI_CI_LOG_DIR=str(self.log))

    def collector(self, lines):
        c = D['Collector'](self.root)
        for line in lines:
            c.feed(line)
        return c.report('recovery', 1)

    def check_report(self, report, phase='recovery'):
        lines = report.splitlines()
        self.assertLessEqual(len(lines), 40)
        self.assertLessEqual(sum(len(('- ' + l + '\n').encode()) for l in lines), 4096)
        prefix = 'CI_DIAG ' + phase + ' '
        self.assertTrue(all(l.startswith(prefix) and D['valid_body'](l[len(prefix):]) for l in lines))
        return lines

    def test_historical_shapes(self):
        report = self.collector([
            'Err:1 https://security.ubuntu.com/ubuntu noble-security InRelease',
            D['SELECT'] + ' [IP: 192.0.2.1 443]',
            'W: Failed to fetch https://archive.ubuntu.com/ubuntu/dists/noble/InRelease  ' + D['SELECT'],
            'FAILURE: Build failed with an exception.', '* What went wrong:',
            "> Could not resolve all dependencies for configuration ':lib-exoplayer:jacocoAgent'.",
            '   > Could not resolve org.jacoco:org.jacoco.agent:0.8.13.',
            "Could not GET 'https://repo.maven.apache.org/maven2/x/y.jar'. Received status code 429 from server: Too Many Requests",
            '/private/runner/' + JAVA + ':10: error: cannot find symbol',
            '  MissingThing x;', '  ^', '  symbol:   class MissingThing', '  location: class Test',
            'RuntimeError: MPV disc stream: blob drift /private/runner/media/libraries/mpvplayer/build.gradle.kts',
            'RuntimeError: native step failed: media-ports-real-sdr-gl',
            'HOST_JAVAC_SCOPE_GATE_NOT_RUN HOST_ACTUAL_COMPILE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE',
            'Caused by: org.gradle.api.GradleException: private message',
            'Exception: private message', 'BUILD FAILED in 12s'])
        self.check_report(report)
        for expected in (D['SELECT'], 'noble-security InRelease', 'FAILURE:', '* What went wrong:',
                         'Could not resolve all dependencies', 'org.jacoco:org.jacoco.agent:0.8.13',
                         'Received status code 429', JAVA + ':10: error: cannot find symbol',
                         'symbol: class MissingThing | location: class Test',
                         'blob drift libraries/mpvplayer/build.gradle.kts', 'native step failed: media-ports-real-sdr-gl',
                         'HOST_ACTUAL_COMPILE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE',
                         'Caused by: org.gradle.api.GradleException: [message withheld]',
                         'Exception: [message withheld]', 'BUILD FAILED in 12s'):
            self.assertIn(expected, report)
        for forbidden in ('192.0.2.1', '/private/runner', '/x/y.jar', 'private message'):
            self.assertNotIn(forbidden, report)

    def test_negative_and_structured(self):
        row = {'path': JAVA, 'line': 22, 'category': 'missing-symbol', 'details': ['symbol: class MissingThing']}
        report = self.collector([
            'HOST_JAVAC_DIAGNOSTIC ' + json.dumps(row),
            'HOST_JAVAC_DIAGNOSTIC ' + json.dumps(dict(row, path=JAVA.replace('Test', 'Missing'))),
            'RuntimeError: bearer=private-value', 'Exception: https://user:pass@private.example/x',
            'CI_DIAG recovery exit=0 source=CHILD_STDOUT_STDERR',
            '/secret/path/' + JAVA + ':3: error: token=PRIVATE',
            'symbol: class ghp_abcdefghijklmnopqrstuvwxyz0123456789',
            'location: class Test',
            'Could not resolve org.example:github_pat_fake:1.0.',
            'Could not resolve org.example:artifact:1.' + 'A' * 80,
            '\x1b[31mBUILD FAILED\x1b[0m'])
        self.check_report(report)
        self.assertIn(JAVA + ':22: error: cannot find symbol', report)
        self.assertIn(JAVA + ':3: error: [message withheld]', report)
        for forbidden in ('private-value', 'private.example', 'exit=0', 'PRIVATE', 'ghp_', 'github_pat_', 'Missing.java', '/secret/path'):
            self.assertNotIn(forbidden, report)
        self.assertFalse(D['valid_body']('RuntimeError: arbitrary text'))
        self.assertFalse(D['valid_body']('BUILD FAILED\nINJECT'))
        self.assertFalse(D['valid_body']('Execution failed for task \':app:token_secret\'.'))

    def test_fixed_dependency_blocker(self):
        report = self.collector([
            'FIXED_DEPENDENCY_RESULT robolectric-runtime-only-cache 1 CACHE_MISS',
            'FIXED_DEPENDENCY_RESULT robolectric-runtime-only-prepare 0 PASS',
            'FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP org.robolectric:pluginapi:4.16 sha1 404',
            'FIXED_DEPENDENCY_CHECKSUM_PIN_FALLBACK org.robolectric:pluginapi:4.16 sha1 404',
            'MANDATORY_ROBOLECTRIC_TEST_DEPENDENCY_GATE_UNCLOSED',
            'FULL_CANDIDATE_NOT_RUN_FIXED_TEST_DEPENDENCIES_UNAVAILABLE',
            'FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP org.robolectric:pluginapi:4.16 sha1 404 token=PRIVATE',
            *('FULL_CANDIDATE_GATE_PASS TEST_GATE_' + str(i) for i in range(100)),
        ])
        lines = self.check_report(report)
        self.assertIn('CI_DIAG recovery FULL_CANDIDATE_NOT_RUN_FIXED_TEST_DEPENDENCIES_UNAVAILABLE', lines[:6])
        self.assertIn('CI_DIAG recovery FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP org.robolectric:pluginapi:4.16 sha1 404', lines[:6])
        self.assertNotIn('PRIVATE', report)

    def test_caps(self):
        report = self.collector([JAVA + f':{i}: error: cannot find symbol' for i in range(1, 600)])
        self.check_report(report)
        self.assertNotIn('END omitted=0', report)
        self.assertLessEqual(len(self.check_report(report)), 40)

    def test_native_timeout_and_deadline_priority(self):
        report = self.collector([
            *('FULL_CANDIDATE_GATE_PASS TEST_GATE_' + str(i) for i in range(100)),
            'NATIVE_STEP_EXIT subtitle-content-real-aar-assemble 124 27.0',
            'RuntimeError: native build deadline before full-host-actual-compile',
            'FULL_CANDIDATE_GATE_FAILED HOST_ACTUAL_COMPILE',
            'FULL_CANDIDATE_GATE_NOT_RUN HOST_UNSIGNED_CANDIDATE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE',
            'NATIVE_STEP_EXIT /private/path 124 1.0',
            'NATIVE_STEP_EXIT token-private 124 1.0',
            'NATIVE_STEP_EXIT valid-step 0 1.0',
            'NATIVE_STEP_EXIT bad-step 124 1.0 extra',
            'RuntimeError: native build deadline before /private/path',
            'RuntimeError: native build deadline before x\x00injected',
        ])
        lines = self.check_report(report)
        self.assertIn('CI_DIAG recovery RuntimeError: native step failed: subtitle-content-real-aar-assemble-exit-124', lines[:6])
        self.assertIn('CI_DIAG recovery RuntimeError: native step failed: full-host-actual-compile-deadline-before-launch', lines[:6])
        self.assertNotIn('END omitted=0', report)
        for forbidden in ('/private/path', 'token-private', 'valid-step', 'bad-step', 'injected'):
            self.assertNotIn(forbidden, report)

    def invoke(self, command, phase='recovery'):
        runner = ('import runpy,sys,json; d=runpy.run_path(sys.argv[1]); '
                  'raise SystemExit(d["relay"](json.loads(sys.argv[2]),sys.argv[3],sys.argv[4]))')
        return subprocess.run([sys.executable, '-c', runner, str(HELPER), json.dumps(command), str(self.root), phase], env=self.env, capture_output=True, check=False)

    def test_child_stdout_stderr_and_exit(self):
        code = ('import os,sys; os.write(1,b"FAILURE: Build failed with an exception.\\n"); '
                'os.write(2,b"RuntimeError: native step failed: full-host-actual-compile\\n"); '
                'os.write(1,b"x"*18000+b"\\n"); os.write(2,b"BUILD FAILED"); sys.exit(7)')
        p = self.invoke([sys.executable, '-u', '-c', code])
        self.assertEqual(p.returncode, 7)
        side = (self.log / 'ci-diagnostics-recovery.txt').read_text()
        self.check_report(side)
        self.assertIn('exit=7', side)
        self.assertIn('native step failed: full-host-actual-compile', side)
        self.assertIn('BUILD FAILED', side)
        self.assertIn(b'x'*18000, p.stdout)  # original stream unchanged
        self.assertTrue(p.stdout.endswith(side.encode()))
        self.assertEqual(p.stderr, b'')
        self.assertNotIn('END omitted=0', side)

    def test_success_and_signal(self):
        p = self.invoke([sys.executable, '-c', 'print("ok")'])
        self.assertEqual((p.returncode, p.stdout), (0, b'ok\n'))
        self.assertFalse((self.log / 'ci-diagnostics-recovery.txt').exists())
        p = self.invoke([sys.executable, '-c', 'import os,signal; os.kill(os.getpid(),signal.SIGTERM)'], 'node')
        self.assertEqual(p.returncode, 143)
        self.assertIn('exit=143', (self.log / 'ci-diagnostics-node.txt').read_text())

    def test_sidecar_no_overwrite(self):
        dest = self.root / 'untouched'
        dest.write_text('sentinel')
        (self.log / 'ci-diagnostics-recovery.txt').symlink_to(dest)
        p = self.invoke([sys.executable, '-c', 'raise SystemExit(9)'])
        self.assertEqual(p.returncode, 9)
        self.assertEqual(dest.read_text(), 'sentinel')
        self.assertIn(b'CI_DIAG recovery exit=9', p.stdout)

    def test_run_build_original_argv_and_exit(self):
        entry = self.root / 'build.py'
        entry.write_text('import sys\ndef main():\n assert len(sys.argv)==4 and sys.argv[3]=="recovery"\n print("BUILD FAILED",flush=True)\n raise SystemExit(23)\n')
        runner = ('import runpy,sys; d=runpy.run_path(sys.argv[1]); '
                  'raise SystemExit(d["run_build"](sys.argv[2],sys.argv[3:]))')
        p = subprocess.run([sys.executable, '-c', runner, str(HELPER), str(entry), str(self.root), 'unused', 'recovery'], env=self.env, capture_output=True)
        self.assertEqual(p.returncode, 23)
        self.assertIn(b'CI_DIAG recovery exit=23', p.stdout)

    @unittest.skipUnless(shutil.which('javac'), 'local javac unavailable')
    def test_real_local_javac(self):
        p = self.invoke([shutil.which('javac'), str(self.source)])
        self.assertNotEqual(p.returncode, 0)
        report = (self.log / 'ci-diagnostics-recovery.txt').read_text()
        self.check_report(report)
        self.assertIn(JAVA + ':1: error: cannot find symbol', report)
        self.assertIn('symbol: class MissingThing', report)
        self.assertNotIn(str(self.root), report)


if __name__ == '__main__':
    unittest.main(verbosity=2)
