#!/usr/bin/env python3
"""Mocked command boundary regression: no sudo, network or real APT."""
import contextlib
import io
from pathlib import Path
import runpy
import subprocess
import tempfile
from unittest.mock import patch

helper = Path(__file__).resolve().with_name('runner-apt-update.py')
api = runpy.run_path(str(helper))
update = api['update_signed_indexes']
ERROR = ('E: Failed to fetch https://archive.ubuntu.com/ubuntu/dists/noble/InRelease  '
         'Could not wait for server fd - select (11: Resource temporarily unavailable) '
         '[IP: 91.189.92.22 443]\nE: ' + api['SUMMARY'] + '\n')
WARN = ("W: Download is performed unsandboxed as root as file '/tmp/test/lists/partial/index' "
        "couldn't be accessed by user '_apt'. - pkgAcquire::Run (13: Permission denied)\n")


def case(label, rows, calls, expected=None, *, complete=True, clock=None):
    with tempfile.TemporaryDirectory() as tmp:
        lists = Path(tmp).resolve()
        args = ['/usr/bin/sudo', '-n', '/usr/bin/apt-get', '-o',
                'Dir::State::lists=' + str(lists), '-o', 'APT::Update::Error-Mode=any']
        if complete:
            for name in api['RELEASES']:
                (lists / name).write_text('fixture only')
        events = iter(rows)
        def run(command, **kw):
            assert command == args + ['update']
            assert kw['env']['LC_ALL'] == 'C.UTF-8'
            assert 0 < kw['timeout'] <= 150
            row = next(events)
            if isinstance(row, Exception):
                raise row
            return subprocess.CompletedProcess(command, *row)
        with patch.object(api['subprocess'], 'run', side_effect=run) as mocked, \
                patch.object(api['time'], 'sleep') as sleep, \
                patch.object(api['time'], 'monotonic', side_effect=clock or (lambda: 100)), \
                contextlib.redirect_stdout(io.StringIO()):
            try:
                update(args, lists, {})
            except (RuntimeError, subprocess.SubprocessError) as exc:
                assert expected is not None and isinstance(exc, expected), (label, exc)
            else:
                assert expected is None, label
            assert mocked.call_count == calls, label
            assert sleep.call_count == calls - 1, label
    print('PASS', label)


case('first-success', [(0, 'Hit:1 noble\n')], 1)
case('eagain-recovered', [(100, WARN + ERROR), (0, 'Hit:1 noble\n')], 2)
case('eagain-still-fails', [(100, ERROR), (100, ERROR)], 2, subprocess.CalledProcessError)
case('signature-fail', [(100, ERROR + 'E: repository is not signed\n')], 1, subprocess.CalledProcessError)
case('hash-fail', [(100, ERROR + 'E: Hash Sum mismatch\n')], 1, subprocess.CalledProcessError)
case('tls-fail', [(100, ERROR + 'E: Certificate verification failed\n')], 1, subprocess.CalledProcessError)
case('rate-limit', [(100, ERROR + 'E: 429 Too Many Requests\n')], 1, subprocess.CalledProcessError)
case('other-origin', [(100, ERROR.replace('archive.ubuntu.com', 'example.invalid'))], 1, subprocess.CalledProcessError)
case('wrong-exit', [(1, ERROR)], 1, subprocess.CalledProcessError)
case('partial-zero-exit', [(0, ERROR)], 1, RuntimeError)
case('missing-release', [(0, 'Hit:1 noble\n')], 1, RuntimeError, complete=False)
case('subprocess-timeout', [subprocess.TimeoutExpired('apt', 150)], 1, subprocess.TimeoutExpired)
case('budget-low', [(100, ERROR)], 1, subprocess.CalledProcessError, clock=[100, 100, 221])
print('PASS_RUNNER_APT_UPDATE_LOCAL_FIXTURES 13 NO_REAL_APT')
