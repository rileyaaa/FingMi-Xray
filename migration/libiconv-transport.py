#!/usr/bin/env python3
"""A narrowly scoped, hash-locked recovery for the GNU libiconv 1.19 archive."""
import contextlib
import hashlib
from io import StringIO
from pathlib import Path
import re
import subprocess
import tempfile
import time

PRIMARY = 'https://ftp.gnu.org/gnu/libiconv/libiconv-1.19.tar.gz'
MIRROR = 'https://www.mirrorservice.org/sites/ftp.gnu.org/gnu/libiconv/libiconv-1.19.tar.gz'
SIZE = 5921103
SHA512 = ('1e8150f9bca907579330cd9c44ebbee46a260271fbe8f50d5ee24a39ef29c8d254'
          '505e85c3409324f7440596da711a8bd49e89f848a6be0cb3238a58c24aaecd')
SHA256 = '88dd96a8c0464eca144fc791ae60cd31cd8ee78321e67397e25fc095c4a19aa6'
META = re.compile(r'([0-9]{3}) ([0-9]{1,3}) ([0-9]{3}) ([0-9]{1,10}) ([0-9]{1,12})\n?')
WRITE_OUT = '%{http_code} %{num_redirects} %{http_connect} %{ssl_verify_result} %{size_download}\n'


def require(ok, reason):
    if not ok:
        raise RuntimeError('libiconv transport: ' + reason)


def fetch(row, archive, env, transport, deadline=None):
    require((row['name'], row['kind'], row['url'], row['fallback_url'], row['bytes'],
             row['hash_algorithm'], row['hash'], row['sha256']) ==
            ('libiconv', 'archive', PRIMARY, MIRROR, SIZE, 'sha512', SHA512, SHA256),
            'pinned manifest drift')
    return _fetch(archive, env, transport, SIZE, SHA512, SHA256, deadline)


def _fetch(archive, env, transport, size, sha512, sha256, deadline=None, *,
           clock=time.monotonic, sleep=time.sleep, run=subprocess.run):
    archive = Path(archive)
    require(not archive.exists() and not archive.is_symlink(), 'destination exists')
    stop = clock() + 200
    if deadline is not None:
        stop = min(stop, deadline)
    failure = transport['SourceCommandFailure']
    stage = 'ARCHIVE_DOWNLOAD'
    for index, (origin, url) in enumerate((('GNU_PRIMARY', PRIMARY), ('GNU_PINNED_MIRROR', MIRROR))):
        remaining = stop - clock()
        if remaining <= 1:
            raise failure(stage, 'TIMEOUT')
        seconds = min(90, int(remaining - 1))
        if seconds < 1:
            raise failure(stage, 'TIMEOUT')
        with tempfile.TemporaryDirectory(prefix='libiconv-transfer-', dir=archive.parent) as tmp:
            part = Path(tmp) / 'source.tar.gz'
            command = transport['archive_command'](url, part, size, write_out=WRITE_OUT)
            command[command.index('--max-time') + 1] = str(seconds)
            try:
                response = run(command, env=env, check=False, timeout=min(seconds + 5, remaining),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               encoding='utf-8', errors='replace')
            except subprocess.TimeoutExpired:
                # No verified response metadata: do not infer a retryable timeout.
                raise failure(stage, 'TIMEOUT') from None
            except OSError:
                raise failure(stage, 'LAUNCH_FAILED') from None
            meta = META.fullmatch(response.stdout)
            http, redirects, connect, tls, received = map(int, meta.groups()) if meta else (None,) * 5
            print('NATIVE_LIBICONV_TRANSFER', origin, 'attempt=' + str(index + 1),
                  'exit=' + str(response.returncode), 'http=' + str(http),
                  'redirects=' + str(redirects), 'proxy_http=' + str(connect),
                  'tls_verify=' + str(tls), 'bytes=' + str(received), flush=True)
            if clock() >= stop:
                raise failure(stage, 'TIMEOUT', response.returncode, http, redirects)
            if response.returncode:
                reason = transport['curl_failure'](response.returncode, response.stderr)
                retryable = (index == 0 and response.returncode == 28 and reason == 'TIMEOUT' and
                             http == 0 and redirects == 0 and connect in (0, 200) and tls == 0 and
                             received == 0 and not part.is_symlink() and
                             (not part.exists() or (part.is_file() and part.stat().st_size == 0)))
                if not retryable:
                    raise failure(stage, reason, response.returncode, http, redirects)
            else:
                if not meta or http != 200 or connect not in (0, 200) or tls != 0:
                    raise failure(stage, 'RESPONSE_METADATA_REJECTED', response.returncode, http, redirects)
                require(part.is_file() and not part.is_symlink() and part.resolve() == part and
                        part.stat().st_size == size == received, 'source archive size drift')
                with part.open('rb') as stream:
                    actual512 = hashlib.file_digest(stream, 'sha512').hexdigest()
                with part.open('rb') as stream:
                    actual256 = hashlib.file_digest(stream, 'sha256').hexdigest()
                require(actual512 == sha512 and actual256 == sha256, 'source archive hash drift')
                if clock() >= stop:
                    raise failure(stage, 'TIMEOUT', response.returncode, http, redirects)
                require(not archive.exists() and not archive.is_symlink(), 'destination changed')
                part.rename(archive)
                print('PASS_NATIVE_LIBICONV_DUAL_HASH', origin, size, actual512, actual256, flush=True)
                return http, redirects
        # The failed attempt's private directory and any partial file are gone.
        if stop - clock() <= 3:
            raise failure(stage, 'TIMEOUT', 28, 0, 0)
        print('NATIVE_LIBICONV_RECOVERY PRE_RESPONSE_TIMEOUT ONE_PINNED_MIRROR', flush=True)
        sleep(2)
    raise AssertionError('unreachable libiconv transport state')


def selftest(transport):
    payload = b'fixed fixture archive bytes'
    size = len(payload)
    h512 = hashlib.sha512(payload).hexdigest()
    h256 = hashlib.sha256(payload).hexdigest()
    ok = (0, f'200 0 000 0 {size}\n', payload, 1)
    timeout = (28, '000 0 000 0 0\n', b'', 20)
    cases = [
        ('primary', [ok], True, 1, 200, h512, h256),
        ('recover', [timeout, ok], True, 2, 200, h512, h256),
        ('both-timeout', [timeout, timeout], False, 2, 200, h512, h256),
        ('http-429', [(22, '429 0 000 0 0\n', b'', 1)], False, 1, 200, h512, h256),
        ('http-403', [(22, '403 0 000 0 0\n', b'', 1)], False, 1, 200, h512, h256),
        ('tls', [(60, '000 0 000 20 0\n', b'', 1)], False, 1, 200, h512, h256),
        ('http-redirect', [(1, '302 1 000 0 0\n', b'', 1)], False, 1, 200, h512, h256),
        ('proxy-rejected', [(28, '000 0 403 0 0\n', b'', 1)], False, 1, 200, h512, h256),
        ('after-redirect', [(28, '000 1 000 0 0\n', b'', 1)], False, 1, 200, h512, h256),
        ('partial', [(28, '200 0 000 0 1\n', b'x', 1)], False, 1, 200, h512, h256),
        ('partial-inconsistent', [(28, '000 0 000 0 0\n', b'x', 1)], False, 1, 200, h512, h256),
        ('malformed-metadata', [(28, 'secret value', b'', 1)], False, 1, 200, h512, h256),
        ('sha512-drift', [ok], False, 1, 200, '0' * 128, h256),
        ('sha256-drift', [ok], False, 1, 200, h512, '0' * 64),
        ('size-drift', [(0, '200 0 000 0 1\n', b'x', 1)], False, 1, 200, h512, h256),
        ('mirror-hash-drift', [timeout, (0, f'200 0 000 0 {size}\n', b'x' * size, 1)], False, 2, 200, h512, h256),
        ('outer-deadline', [timeout], False, 1, 22, h512, h256),
        ('no-budget', [], False, 0, 0, h512, h256),
        ('python-timeout', [None], False, 1, 200, h512, h256),
    ]
    for name, responses, accepted, count, budget, pin512, pin256 in cases:
        now = [0.0]
        calls = []
        with tempfile.TemporaryDirectory(prefix='libiconv-contract-') as tmp:
            root = Path(tmp).resolve()
            target = root / 'archive.tar'
            def run(command, **kwargs):
                index = len(calls)
                calls.append(command)
                assert index < len(responses), 'unexpected mirror attempt'
                assert command[:2] == ['curl', '--disable'] and command[-1] == (PRIMARY, MIRROR)[index]
                assert command[command.index('--proto') + 1] == '=https'
                assert command[command.index('--proto-redir') + 1] == '=https'
                assert command[command.index('--connect-timeout') + 1] == '20'
                assert 1 <= int(command[command.index('--max-time') + 1]) <= 90
                assert int(command[command.index('--max-filesize') + 1]) == size
                assert '--retry' not in command and '--insecure' not in command and '-k' not in command
                assert kwargs['timeout'] <= min(95, budget - now[0])
                part = Path(command[command.index('--output') + 1])
                assert part.parent.parent == root and not part.exists()
                if index:
                    previous = Path(calls[0][calls[0].index('--output') + 1])
                    assert not previous.parent.exists() and previous.parent != part.parent
                record = responses[index]
                if record is None:
                    raise subprocess.TimeoutExpired(command, kwargs['timeout'])
                rc, meta, body, elapsed = record
                now[0] += elapsed
                part.write_bytes(body)
                return subprocess.CompletedProcess(command, rc, meta, 'untrusted stderr secret value')
            log = StringIO()
            with contextlib.redirect_stdout(log):
                try:
                    result = _fetch(target, {}, transport, size, pin512, pin256, budget,
                                    clock=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds), run=run)
                except RuntimeError:
                    assert not accepted, name
                else:
                    assert accepted and result == (200, 0) and target.read_bytes() == payload, name
            assert len(calls) == count and 'secret value' not in log.getvalue(), name
            assert set(root.iterdir()) == ({target} if accepted else set()), name
    print('PASS_LIBICONV_BOUNDED_TRANSPORT_FIXTURES 2 positive 17 negative NO_NETWORK', flush=True)
