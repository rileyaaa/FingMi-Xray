#!/usr/bin/env python3
"""Injected HTTP/clock controls. No network access or real Gradle replay."""
import contextlib
import email.message
import email.utils
import io
from pathlib import Path
import runpy
import urllib.error

h = runpy.run_path(str(Path(__file__).with_name('pluginapi-checksum-retry.py')))
url = h['BASE'] + 'sha1'
now = 1800000000


def headers(*values):
    result = email.message.Message()
    for value in values:
        result['Retry-After'] = value
    return result


class Response:
    status = 200
    def geturl(self): return url
    def read(self, size): return b'0' * 40
    def __enter__(self): return self
    def __exit__(self, *args): return False


def check(rows, expected, *, budget=420, available=True, expected_sleeps=(), expected_reason=None,
          interrupt=False, unexpected_url=False):
    clock = [0]
    calls = []
    sleeps = []
    env = {}
    class Opener:
        def open(self, request, timeout):
            assert request.full_url == url and timeout == 15
            calls.append(request.full_url)
            row = rows[len(calls) - 1]
            if row is None:
                return Response()
            status, header = row
            raise urllib.error.HTTPError(url + ('.wrong' if unexpected_url else ''), status, 'fixture', header, io.BytesIO())
    def sleep(seconds):
        sleeps.append(seconds)
        if not interrupt:
            clock[0] += seconds
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        try:
            result = h['read_sidecar'](Opener(), 'sha1', env, budget, available,
                       lambda e: e.get('FINGMI_GRADLE_OFFLINE') == '1',
                       monotonic=lambda: clock[0], now=lambda: now, sleep=sleep)
        except urllib.error.HTTPError as exc:
            assert expected == exc.code and not env
        except RuntimeError as exc:
            assert expected == 'deferred' and 'offline replay not reached' in str(exc)
            assert env.get('FINGMI_GRADLE_OFFLINE') == '1'
            assert 'FIXED_DEPENDENCY_CHECKSUM_DEFERRED' in output.getvalue()
            assert expected_reason in output.getvalue()
        else:
            assert expected in ('pass', 'absent') and result == (b'0' * 40 if expected == 'pass' else None,
                                                               available and not sleeps) and not env
    assert sleeps == list(expected_sleeps), sleeps
    assert len(calls) == len(rows), (calls, rows)


check([None], 'pass')
check([(429, headers('7')), None], 'pass', expected_sleeps=(7,))
check([(429, headers(email.utils.formatdate(now + 20, usegmt=True))), None], 'pass', expected_sleeps=(20,))
check([(429, headers('0')), None], 'pass', expected_sleeps=(1,))
check([(429, headers())], 'deferred', expected_reason='NO_RETRY_AFTER')
check([(429, headers('bad'))], 'deferred', expected_reason='INVALID_RETRY_AFTER')
check([(429, headers('5', '5'))], 'deferred', expected_reason='INVALID_RETRY_AFTER')
check([(429, headers('61'))], 'deferred', expected_reason='WAIT_CAP')
check([(429, headers('10'))], 'deferred', budget=99, expected_reason='SHARED_BUDGET')
check([(429, headers('4')), (429, headers('8'))], 'deferred', expected_sleeps=(4,), expected_reason='RETRY_EXHAUSTED')
check([(429, headers('4'))], 'deferred', available=False, expected_reason='RETRY_EXHAUSTED')
check([(429, headers('4'))], 'deferred', interrupt=True, expected_sleeps=(4,), expected_reason='RETRY_WINDOW_LOST')
check([(429, headers('4'))], 'deferred', unexpected_url=True, expected_reason='ENDPOINT_MISMATCH')
check([(404, headers())], 'absent')
check([(429, headers('4')), (404, headers())], 'absent', expected_sleeps=(4,))
check([(404, headers())], 404, unexpected_url=True)
for status in (403, 503):
    check([(status, headers('4'))], status)
print('PASS_PLUGINAPI_RETRY_AFTER_CONTROLS 18 MOCK_HTTP_CLOCK_NO_NETWORK')
