#!/usr/bin/env python3
"""Bounded, grammar-checked failure context from actual child stdout/stderr."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

BYTE_LIMIT, LINE_LIMIT = 4096, 40  # per phase, including receipt bullet overhead
RAW_LINE_LIMIT, ROW_LIMIT = 8192, 192
NAME = r'[A-Za-z_][A-Za-z0-9_]{0,47}'
QUAL = NAME + r'(?:[.$]' + NAME + r'){0,12}'
SOURCE = (r'app/src/(?:main|leanback|mobile)/java/com/fongmi/android/tv/'
          r'(?:' + NAME + r'/){0,12}' + NAME + r'\.java')
CONTEXT = r'(?:symbol|location): (?:class|interface|enum|package|variable|method) ' + QUAL
TASK = r'(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}){1,8}'
COORD = r'(?:[A-Za-z][A-Za-z0-9_.-]{0,95}):[A-Za-z][A-Za-z0-9_.-]{0,63}:[0-9][A-Za-z0-9_.-]{0,39}'
UBUNTU = r'https://(?:archive|security)\.ubuntu\.com/ubuntu'
SUITE = r'noble(?:-security|-updates|-backports)?'
SELECT = 'Could not wait for server fd - select (11: Resource temporarily unavailable)'
EXCEPTION = r'(?:RuntimeError|ValueError|AssertionError|FileNotFoundError|TimeoutError|(?:[a-z][a-z0-9_]*\.){0,8}(?:[A-Za-z][A-Za-z0-9_]{0,47})?Exception|subprocess\.CalledProcessError|subprocess\.TimeoutExpired)'
GATE = r'[A-Z][A-Z0-9_]{1,95}'
# This exact output grammar is also intended for independent inline validation
# in both frozen workflow filtering endpoints, if separately authorized.
BODY = re.compile(r'(?:' + '|'.join([
    r'exit=[0-9]{1,3} source=CHILD_STDOUT_STDERR', r'END omitted=[0-9]{1,9}',
    r'FAILURE: Build failed with an exception\.', r'\* What went wrong:', r'BUILD FAILED(?: in [0-9hms ]{1,24})?',
    r'Execution failed for task \'' + TASK + r'\'\.',
    r'Could not resolve all (?:files|dependencies) for configuration \'' + TASK + r'\'\.',
    r'Could not (?:resolve|find) ' + COORD + r'\.?',
    r'Could not (?:GET|HEAD) \[Maven Central URL withheld\]\. Received status code 429 from server: Too Many Requests',
    r'Err:[0-9]{1,3} ' + UBUNTU + ' ' + SUITE + r' InRelease', re.escape(SELECT),
    r'[WE]: Failed to fetch ' + UBUNTU + r'/dists/' + SUITE + r'/InRelease ' + re.escape(SELECT),
    SOURCE + r':[1-9][0-9]{0,5}: error: (?:cannot find symbol|package ' + QUAL + r' does not exist|method does not override or implement a method from a supertype|\[message withheld\])(?: \| ' + CONTEXT + r'){0,2}',
    r'FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP org\.robolectric:pluginapi:4\.16 (?:sha1|sha256) [1-5][0-9]{2}',
    r'FIXED_DEPENDENCY_CHECKSUM_PIN_FALLBACK org\.robolectric:pluginapi:4\.16 (?:sha1|sha256) 404',
    r'FULL_CANDIDATE_NOT_RUN_FIXED_TEST_DEPENDENCIES_UNAVAILABLE',
    r'MANDATORY_ROBOLECTRIC_TEST_DEPENDENCY_GATE_UNCLOSED',
    r'FIXED_DEPENDENCY_RESULT robolectric-runtime-only-(?:cache|prepare|retry|offline-verify) [0-9]{1,3} (?:PASS|CACHE_MISS|RATE_LIMIT|TRANSIENT_CENTRAL|OTHER_FAILURE|VARIANT_MISMATCH|TIMEOUT)',
    r'ROBOLECTRIC_DEPENDENCY_PREPARATION_EXIT [0-9]{1,3}',
    r'RuntimeError: native step failed: [a-z0-9][a-z0-9-]{0,95}',
    r'RuntimeError: MPV disc stream: blob drift libraries/mpvplayer/build\.gradle\.kts',
    r'RuntimeError: full candidate: scoped ISO/SDR independent source gates unclosed',
    r'RuntimeError: full candidate: HOST_JAVAC_SCOPE_GATES_FAILED \[gate list omitted\]',
    r'(?:Caused by: )?' + EXCEPTION + r': \[message withheld\]',
    r'(?:HOST_JAVAC_SCOPE|FULL_CANDIDATE)_GATE_(?:FAILED|PASS|PASSED) ' + GATE,
    r'(?:HOST_JAVAC_SCOPE|FULL_CANDIDATE)_GATE_NOT_RUN (?:HOST_ACTUAL_COMPILE|HOST_UNSIGNED_CANDIDATE) ' + GATE,
]) + r')')
SENSITIVE = re.compile(r'github_pat_|gh[pousr]_|(?:AKIA|ASIA)[A-Z0-9]{16}|eyJ[A-Za-z0-9_]{12}|(?:password|passwd|credential|secret|bearer|token)[_=-]|[A-Za-z0-9]{48,}', re.I)


def valid_body(body):
    return (isinstance(body, str) and 0 < len(body) <= 768 and body.isascii()
            and BODY.fullmatch(body) is not None and SENSITIVE.search(body) is None)


class Collector:
    def __init__(self, source_root):
        self.root = Path(source_root).resolve()
        self.rows, self.index, self.omitted = {}, 0, 0
        self.pending, self.context_budget = None, 0

    def source_ok(self, path):
        try:
            item = (self.root / path).resolve(strict=True)
            return item.is_relative_to(self.root) and item.is_file()
        except (OSError, RuntimeError):
            return False

    def add(self, body, priority=1):
        if not valid_body(body):
            return
        if body in self.rows:
            return
        rank = (priority, self.index)
        if len(self.rows) >= ROW_LIMIT:
            worst = max(self.rows, key=self.rows.get)
            self.omitted += 1
            if rank >= self.rows[worst]:
                return
            del self.rows[worst]
        self.rows[body] = rank

    def flush_java(self):
        if self.pending:
            self.add(' | '.join(self.pending), 0)
        self.pending = None

    def feed(self, raw):
        self.index += 1
        line = re.sub(r'\x1b\[[0-9;]*m', '', raw).strip()
        if len(line) > RAW_LINE_LIMIT:
            self.omitted += 1
            self.flush_java()
            return
        # Normalize real step terminal/deadline evidence into the already
        # frozen native-step label grammar. Never copy arbitrary messages.
        m = re.fullmatch(r'NATIVE_STEP_EXIT ([a-z0-9][a-z0-9-]{0,70}) 124 [0-9]{1,6}(?:\.[0-9])?', line)
        if m:
            self.flush_java()
            self.add('RuntimeError: native step failed: ' + m[1] + '-exit-124', -3)
            return
        m = re.fullmatch(r'RuntimeError: native build deadline before ([a-z0-9][a-z0-9-]{0,70})', line)
        if m:
            self.flush_java()
            self.add('RuntimeError: native step failed: ' + m[1] + '-deadline-before-launch', -3)
            return
        if self.pending:
            m = re.fullmatch(r'(symbol|location):\s+(class|interface|enum|package|variable|method)\s+(' + QUAL + r')(?:\(\))?', line)
            self.context_budget -= 1
            if m and len(self.pending) < 3:
                context = m[1] + ': ' + m[2] + ' ' + m[3]
                if valid_body(self.pending[0] + ' | ' + context):
                    self.pending.append(context)
                if len(self.pending) == 3:
                    self.flush_java()
                return
            if self.context_budget <= 0 or ': error: ' in line or line.startswith('HOST_JAVAC_DIAGNOSTIC '):
                self.flush_java()
        m = re.fullmatch(r'(?:.*[/\\])?(' + SOURCE + r'):([1-9][0-9]{0,5}): error: (.+)', line)
        if m and self.source_ok(m[1]):
            base = m[1] + ':' + m[2] + ': error: '
            self.pending = [base + (m[3] if valid_body(base + m[3]) else '[message withheld]')]
            self.context_budget = 5
            return
        if line.startswith('HOST_JAVAC_DIAGNOSTIC '):
            try:
                row = json.loads(line[len('HOST_JAVAC_DIAGNOSTIC '):])
                path, n, category = (row[k] for k in ('path', 'line', 'category'))
                if not isinstance(path, str) or not re.fullmatch(SOURCE, path) or not self.source_ok(path) or type(n) is not int or not 0 < n <= 999999:
                    return
                if category == 'missing-symbol':
                    message = 'cannot find symbol'
                elif category == 'missing-package' and isinstance(row.get('package'), str) and re.fullmatch(QUAL, row['package']):
                    message = 'package ' + row['package'] + ' does not exist'
                else:
                    return
                body = f'{path}:{n}: error: {message}'
                if isinstance(row.get('details'), list):
                    for context in row['details'][:2]:
                        if isinstance(context, str) and re.fullmatch(CONTEXT, context) and valid_body(body + ' | ' + context):
                            body += ' | ' + context
                self.add(body, 0)
            except (ValueError, TypeError, KeyError, RecursionError):
                pass
            return
        # Known root causes retain their actual text, after removing only unsafe fields.
        line = re.sub(r'^>\s+', '', line)
        line = re.sub(r'\s+\[IP: [0-9a-fA-F:.]+ [0-9]{1,5}\]$', '', line)
        line = re.sub(r'(/InRelease)\s+(Could not wait)', r'\1 \2', line)
        if re.fullmatch(r"Could not (?:GET|HEAD) 'https://repo\.maven\.apache\.org/maven2/[^'\s]+'\. Received status code 429 from server: Too Many Requests", line):
            line = re.sub(r"'https://repo\.maven\.apache\.org/maven2/[^'\s]+'", '[Maven Central URL withheld]', line)
        if re.fullmatch(r'RuntimeError: MPV disc stream: blob drift (?:[^\s]*/)?libraries/mpvplayer/build\.gradle\.kts', line):
            line = 'RuntimeError: MPV disc stream: blob drift libraries/mpvplayer/build.gradle.kts'
        if re.fullmatch(r'RuntimeError: full candidate: HOST_JAVAC_SCOPE_GATES_FAILED ' + GATE + r'(?:,' + GATE + r')*', line):
            line = 'RuntimeError: full candidate: HOST_JAVAC_SCOPE_GATES_FAILED [gate list omitted]'
        if valid_body(line) and not line.startswith(('exit=', 'END omitted=')) and not re.match(SOURCE + ':', line):
            if line.startswith(('FULL_CANDIDATE_NOT_RUN_FIXED_TEST_DEPENDENCIES_UNAVAILABLE',
                                'MANDATORY_ROBOLECTRIC_TEST_DEPENDENCY_GATE_UNCLOSED',
                                'FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP ',
                                'ROBOLECTRIC_DEPENDENCY_PREPARATION_EXIT ')):
                priority = -3
            elif re.fullmatch(r'(?:HOST_JAVAC_SCOPE|FULL_CANDIDATE)_GATE_(?:FAILED|PASS|PASSED|NOT_RUN) (?:HOST_ACTUAL_COMPILE|HOST_UNSIGNED_CANDIDATE)(?: ' + GATE + ')?', line):
                priority = -2
            elif line.startswith(('FAILURE:', 'BUILD FAILED')) or re.match(r'(?:HOST_JAVAC_SCOPE|FULL_CANDIDATE)_GATE_FAILED ', line):
                priority = -1
            elif re.match(r'(?:HOST_JAVAC_SCOPE|FULL_CANDIDATE)_GATE_PASS(?:ED)? ', line):
                priority = 3
            else:
                priority = 0
            self.add(line, priority)
            return
        m = re.match(r'((?:Caused by: )?' + EXCEPTION + r'):', line)
        if m:
            self.add(m[1] + ': [message withheld]', 2)

    def report(self, phase, exit_code):
        self.flush_java()
        prefix = 'CI_DIAG ' + phase + ' '
        lines = [prefix + f'exit={exit_code} source=CHILD_STDOUT_STDERR']
        # Reserve a footer and count Markdown bullet overhead, not just stdout.
        used = len(lines[0]) + 3
        omitted = self.omitted
        for body in sorted(self.rows, key=self.rows.get):
            line = prefix + body
            if len(lines) >= LINE_LIMIT - 1 or used + len(line) + 3 + 64 > BYTE_LIMIT:
                omitted += 1
                continue
            lines.append(line)
            used += len(line) + 3
        lines.append(prefix + f'END omitted={min(omitted, 999999999)}')
        return '\n'.join(lines) + '\n'


def save_sidecar(phase, report):
    """Only a bounded, already sanitized phase report; no raw log copy."""
    if phase not in ('recovery', 'node'):
        return
    directory = Path(os.environ['FINGMI_CI_LOG_DIR'])
    root = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if directory.is_symlink() or directory.resolve(strict=True).parent != root or not re.fullmatch(r'fingmi-ci-log\.[A-Za-z0-9]+', directory.name):
        return
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        out = os.open('ci-diagnostics-' + phase + '.txt', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        with os.fdopen(out, 'wb') as stream:
            stream.write(report.encode('ascii'))
    finally:
        os.close(fd)


def relay(command, source_root, phase):
    """Preserve the original combined output and exit status; never rerun a child."""
    if phase not in ('recovery', 'node'):
        raise ValueError('invalid diagnostic phase')
    collector = Collector(source_root)
    pending = bytearray()
    oversized = False
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        while chunk := child.stdout.read1(65536):
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
            for part in chunk.splitlines(keepends=True):
                # splitlines also recognizes CR. Only LF delimits a diagnostic.
                ended = part.endswith(b'\n')
                if not oversized:
                    if len(pending) + len(part) <= RAW_LINE_LIMIT:
                        pending.extend(part)
                    else:
                        pending.clear()
                        oversized = True
                        collector.omitted += 1
                if ended:
                    if not oversized:
                        try:
                            collector.feed(pending.decode('utf-8', 'replace'))
                        except Exception:
                            collector.omitted += 1
                    pending.clear()
                    oversized = False
        if pending and not oversized:
            try:
                collector.feed(pending.decode('utf-8', 'replace'))
            except Exception:
                collector.omitted += 1
        rc = child.wait()
    code = rc if rc >= 0 else 128 - rc
    if rc:
        try:
            report = collector.report(phase, code)
            # Leading LF prevents an unterminated child line hiding the prefix.
            print('\n' + report, end='', flush=True)
            try:
                save_sidecar(phase, report)
            except (OSError, KeyError, ValueError, RuntimeError):
                pass
        except Exception:
            pass
    return code


def run_build(entry, argv):
    child = [sys.executable, '-u', '-c',
             'import runpy,sys; from pathlib import Path; sys.argv=sys.argv[1:]; '
             'sys.path[0]=str(Path(sys.argv[0]).resolve().parent); runpy.run_path(sys.argv[0])["main"]()',
             str(entry), *argv]
    return relay(child, argv[0], argv[2])


if __name__ == '__main__':
    raise SystemExit('Library; run tests/test_ci_diagnostics.py for offline checks')
