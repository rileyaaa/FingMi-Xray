#!/usr/bin/env python3
"""Failure context for the real candidate job log; not a receipt or a gate.

Only bounded, recognized diagnostics are emitted. Unrecognized message bodies,
absolute path prefixes, arbitrary URLs, command arguments and environment
values are never copied into this summary.
"""
import json
import os
from pathlib import Path
import re
import stat

LOG_LIMIT = 16 * 1024 * 1024
# Recovery and node may both fail. Their combined summaries fit 8 KiB/80 lines.
BYTE_LIMIT = 4096
LINE_LIMIT = 40
IDENT = r'[A-Za-z_][A-Za-z0-9_]*(?:[.$][A-Za-z_][A-Za-z0-9_]*)*'
SOURCE = (r'app/src/(?:main|leanback|mobile)/java/com/fongmi/android/tv/'
          r'(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.java')
UBUNTU = r'https://(?:archive|security)\.ubuntu\.com/ubuntu'
SUITE = r'noble(?:-security|-updates|-backports)?'
SELECT = 'Could not wait for server fd - select (11: Resource temporarily unavailable)'
EXCEPTION = (r'(?:RuntimeError|ValueError|AssertionError|FileNotFoundError|'
             r'TimeoutError|subprocess\.CalledProcessError|subprocess\.TimeoutExpired|'
             r'Exception|java\.lang\.Exception)')
GATE = r'[A-Z][A-Z0-9_]{1,95}'


def snapshot():
    root = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    directory = Path(os.environ['FINGMI_CI_LOG_DIR'])
    if (directory.is_symlink() or directory.resolve(strict=True).parent != root
            or not re.fullmatch(r'fingmi-ci-log\.[A-Za-z0-9]+', directory.name)):
        raise ValueError('unexpected log directory')
    fd = os.open(directory / 'ac-run.log',
                 os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('not a regular log')
        data = stream.read(LOG_LIMIT + 1)
    capped = len(data) >= LOG_LIMIT
    # The frozen sink is still running and buffers file writes. Do not claim
    # that this snapshot includes its last bytes. Ignore a partial final line.
    complete = data[:LOG_LIMIT].rpartition(b'\n')[0]
    return complete.decode('utf-8', errors='replace').splitlines(), capped


def identifier(value):
    return (isinstance(value, str) and len(value) <= 160
            and re.fullmatch(IDENT, value) is not None)


def details(value):
    if not isinstance(value, list):
        return []
    result = []
    for item in value[:8]:
        if not isinstance(item, str) or len(item) > 200:
            continue
        m = re.fullmatch(r'(symbol|location):\s+(class|interface|enum|package|variable)\s+(' + IDENT + r')', item)
        if m and identifier(m[3]):
            result.append(m[1] + ': ' + m[2] + ' ' + m[3])
    return result


def collect(lines, phase, source_ok):
    entries = {}
    active = False
    found = False
    raw_context = -10

    def add(priority, index, message):
        # Only callers below construct messages. Never use arbitrary lines.
        entries.setdefault(message, (priority, index, message))

    for i, raw in enumerate(lines):
        line = re.sub(r'\x1b\[[0-9;]*m', '', raw).strip()
        if line in ('FINGMI_CI_PHASE stage', 'FINGMI_CI_PHASE recovery', 'FINGMI_CI_PHASE node'):
            active = line == 'FINGMI_CI_PHASE ' + phase
            found = found or active
            raw_context = -10
            continue
        if not active or len(line) > 8192 or line.startswith('CI_DIAG '):
            continue
        if line in ('FAILURE: Build failed with an exception.', 'BUILD FAILED'):
            add(-1, i, line)
            continue
        m = re.fullmatch(r'Err:[0-9]{1,3} (' + UBUNTU + r') (' + SUITE + r') InRelease', line)
        if m:
            add(0, i, line)
            continue
        m = re.fullmatch(r'(' + re.escape(SELECT) + r')(?: \[IP: [0-9a-fA-F:.]+ [0-9]{1,5}\])?', line)
        if m:
            add(0, i, m[1])
            continue
        m = re.fullmatch(r'([WE]: Failed to fetch ' + UBUNTU + r'/dists/' + SUITE +
                         r'/InRelease)\s+(' + re.escape(SELECT) + r')(?: \[IP: [0-9a-fA-F:.]+ [0-9]{1,5}\])?', line)
        if m:
            add(0, i, m[1] + ' ' + m[2])
            continue

        m = re.fullmatch(r'(?:.*[/\\])?(' + SOURCE + r'):([0-9]{1,6}): error: (.+)', line)
        if m and source_ok(m[1]):
            msg = m[3]
            safe_package = re.fullmatch(r'package (' + IDENT + r') does not exist', msg)
            if msg in ('cannot find symbol', 'method does not override or implement a method from a supertype') or (
                    safe_package and identifier(safe_package[1])):
                add(0, i, m[1] + ':' + m[2] + ': error: ' + msg)
            else:
                add(0, i, m[1] + ':' + m[2] + ': error: [unrecognized message withheld]')
            raw_context = i
            continue
        if i - raw_context <= 4:
            context = details([line])
            if context:
                add(1, i, 'javac context: ' + context[0])
                continue
        if line.startswith('HOST_JAVAC_DIAGNOSTIC '):
            try:
                item = json.loads(line[len('HOST_JAVAC_DIAGNOSTIC '):])
            except (ValueError, RecursionError):
                continue
            if not isinstance(item, dict):
                continue
            path, number, category = (item.get(k) for k in ('path', 'line', 'category'))
            if (not isinstance(path, str) or not re.fullmatch(SOURCE, path) or
                    not source_ok(path) or type(number) is not int or not 0 < number <= 999999
                    or category not in ('missing-symbol', 'missing-package')):
                continue
            context = details(item.get('details'))
            package = item.get('package')
            if category == 'missing-package' and identifier(package):
                context.insert(0, 'package: ' + package)
            add(0, i, 'HOST_JAVAC_DIAGNOSTIC ' + path + ':' + str(number) +
                ' ' + category + ((' | ' + ' | '.join(context)) if context else ''))
            continue

        m = re.fullmatch(r'(?:HOST_JAVAC_SCOPE_GATE_FAILED|FULL_CANDIDATE_GATE_FAILED|'
                         r'MEDIA_PORTS_INDEPENDENT_GATE_FAILED|INDEPENDENT_GATE_FAILED) ' + GATE, line)
        if m:
            add(0, i, line)
            continue
        m = re.fullmatch(r'(?:HOST_JAVAC_SCOPE_GATE_NOT_RUN|FULL_CANDIDATE_GATE_NOT_RUN) '
                         r'(?:HOST_ACTUAL_COMPILE|HOST_UNSIGNED_CANDIDATE) ' + GATE, line)
        if m:
            add(-2, i, line)
            continue
        m = re.fullmatch(r'(?:HOST_JAVAC_SCOPE_GATE_PASSED|FULL_CANDIDATE_GATE_PASSED) '
                         r'(?:HOST_ACTUAL_COMPILE|HOST_UNSIGNED_CANDIDATE)', line)
        if m:
            add(-2, i, line)
            continue
        m = re.fullmatch(r'(RuntimeError: full candidate: HOST_JAVAC_SCOPE_GATES_FAILED) ' +
                         GATE + r'(?:,' + GATE + r')*', line)
        if m:
            # Keep the actual exception prefix, not an invented terminal state.
            add(1, i, m[1] + ' [gate list omitted]')
            continue
        m = re.fullmatch(r'(' + EXCEPTION + r'):.*', line)
        if m:
            add(2, i, m[1] + ': [message withheld]')
    return sorted(entries.values()), found


def bounded(entries, header):
    # Prioritize actual root errors and the real compile/not-run states.
    prefix = 'CI_DIAG '
    chosen = [prefix + header]
    total = len((chosen[0] + '\n').encode('utf-8'))
    footer = prefix + 'END snapshot only; omitted entries are not passes'
    reserve = len((footer + '\n').encode('utf-8'))
    for _, _, message in entries:
        row = prefix + message
        size = len((row + '\n').encode('utf-8'))
        if len(chosen) + 1 >= LINE_LIMIT or total + size + reserve > BYTE_LIMIT:
            continue
        chosen.append(row)
        total += size
    chosen.append(footer)
    return '\n'.join(chosen) + '\n'


def emit(phase, source_root, error):
    if phase not in ('recovery', 'node'):
        return
    # Source paths must also exist in the checked candidate, not just match
    # the shape of a public Java source path.
    source_root = source_root.resolve(strict=True)
    def source_ok(path):
        try:
            item = (source_root / path).resolve(strict=True)
            return item.is_relative_to(source_root) and item.is_file()
        except (OSError, RuntimeError):
            return False

    kind = type(error).__name__
    if kind not in ('SystemExit', 'RuntimeError', 'ValueError', 'AssertionError',
                    'CalledProcessError', 'TimeoutExpired', 'FileNotFoundError', 'TimeoutError'):
        kind = 'Exception'
    status = ''
    if isinstance(error, SystemExit) and type(error.code) is int:
        status = ' exit=' + str(error.code)
    elif kind == 'CalledProcessError' and type(error.returncode) is int:
        status = ' exit=' + str(error.returncode)
    try:
        lines, capped = snapshot()
        entries, found = collect(lines, phase, source_ok)
        state = 'CAP_REACHED' if capped else 'LIVE_BUFFERED'
        if not found:
            state = 'PHASE_NOT_VISIBLE'
    except (OSError, KeyError, ValueError, RuntimeError):
        entries, state = [], 'UNAVAILABLE'
    header = (phase + ' top=' + kind + status + ' source=' + state +
              ' recognized=' + str(len(entries)) + ' JOB_LOG_ONLY_RECEIPT_UNCHANGED')
    print(bounded(entries, header), end='', flush=True)


def selftest():
    lines = ['FINGMI_CI_PHASE stage', 'RuntimeError: stage-secret',
             'FINGMI_CI_PHASE recovery',
             'Err:1 https://security.ubuntu.com/ubuntu noble-security InRelease',
             SELECT + ' [IP: 192.0.2.1 443]',
             'W: Failed to fetch https://archive.ubuntu.com/ubuntu/dists/noble/InRelease  ' + SELECT,
             'FAILURE: Build failed with an exception.',
             '/home/private/work/app/src/main/java/com/fongmi/android/tv/Test.java:10: error: cannot find symbol',
             'symbol: class DiscMenuController', 'location: class Test',
             'RuntimeError: token=secret-fixture',
             'HOST_JAVAC_SCOPE_GATE_NOT_RUN HOST_ACTUAL_COMPILE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE',
             'FINGMI_CI_PHASE node', 'RuntimeError: node-secret']
    entries, found = collect(lines, 'recovery', lambda p: p.endswith('/Test.java'))
    report = bounded(entries, 'recovery fixture')
    assert found and SELECT in report and 'error: cannot find symbol' in report
    assert 'symbol: class DiscMenuController' in report and 'HOST_ACTUAL_COMPILE' in report
    assert 'FAILURE: Build failed with an exception.' in report
    assert all(x not in report for x in ('private/work', '192.0.2.1', 'secret-fixture',
                                          'stage-secret', 'node-secret'))
    large = bounded([(0, i, 'x' * 120 + str(i)) for i in range(200)], 'fixture')
    assert len(large.encode('utf-8')) <= BYTE_LIMIT and len(large.splitlines()) <= LINE_LIMIT


if __name__ == '__main__':
    selftest()
    print('CI_DIAG_SELFTEST_OK')
