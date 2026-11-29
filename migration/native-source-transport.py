#!/usr/bin/env python3
"""Bounded, redacted diagnostics for the pinned native source transport.

No retry, alternate source, protocol downgrade, or raw child output.
Source identity, archive extraction, and license checks remain in the producer.
"""
import re
import subprocess


class SourceCommandFailure(RuntimeError):
    def __init__(self, stage, reason, returncode=None, http=None, redirects=None):
        self.stage = stage
        self.reason = reason
        self.returncode = returncode
        self.detail = 'stage={} reason={} exit={} http={} redirects={}'.format(
            stage, reason, returncode if returncode is not None else 'NA',
            http if http is not None else 'NA', redirects if redirects is not None else 'NA')
        super().__init__(self.detail)


def curl_failure(returncode, stderr):
    # Match only the known diagnostic, never echo the URL, header or stderr.
    if returncode == 1 and re.search(
            r'(?m)^curl: \(1\) Protocol "http" not supported or disabled in libcurl\s*$', stderr):
        return 'HTTP_REDIRECT_REJECTED'
    return {1: 'PROTOCOL_REJECTED', 6: 'DNS_FAILED', 7: 'CONNECT_FAILED',
            22: 'HTTP_ERROR', 28: 'TIMEOUT', 35: 'TLS_FAILED',
            47: 'REDIRECT_LIMIT', 51: 'TLS_FAILED', 58: 'TLS_FAILED',
            59: 'TLS_FAILED', 60: 'TLS_FAILED', 63: 'SIZE_LIMIT',
            77: 'TLS_FAILED', 90: 'TLS_FAILED', 91: 'TLS_FAILED'}.get(
                returncode, 'COMMAND_EXIT')


def download_archive(url, archive, limit, env):
    stage = 'ARCHIVE_DOWNLOAD'
    # --disable must be first: do not load a runner's curlrc. All source URLs
    # and redirects stay HTTPS-only, with the original TLS verification.
    command = ['curl', '--disable', '--fail', '--silent', '--show-error', '--location',
               '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '20',
               '--max-time', '240', '--max-filesize', str(limit),
               '--write-out', '%{http_code} %{num_redirects}\n',
               '--output', str(archive), url]
    if not url.startswith('https://'):
        raise SourceCommandFailure(stage, 'NON_HTTPS_SOURCE_REJECTED')
    try:
        result = subprocess.run(command, env=env, check=False, timeout=250,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding='utf-8', errors='replace')
    except subprocess.TimeoutExpired:
        raise SourceCommandFailure(stage, 'TIMEOUT') from None
    except OSError:
        raise SourceCommandFailure(stage, 'LAUNCH_FAILED') from None
    meta = re.fullmatch(r'([0-9]{3}) ([0-9]{1,3})\n?', result.stdout)
    http, redirects = (int(meta[1]), int(meta[2])) if meta else (None, None)
    if result.returncode:
        raise SourceCommandFailure(stage, curl_failure(result.returncode, result.stderr),
                                   result.returncode, http, redirects)
    if not meta or not 200 <= http < 300:
        raise SourceCommandFailure(stage, 'RESPONSE_METADATA_REJECTED',
                                   result.returncode, http, redirects)
    return http, redirects


def selftest():
    from unittest.mock import patch

    url = 'https://example.invalid/fixed.tar.xz'
    cases = [
        (0, '200 0\n', '', None),
        (1, '302 1\n', 'curl: (1) Protocol "http" not supported or disabled in libcurl\n',
         'HTTP_REDIRECT_REJECTED'),
        (6, '000 0\n', 'curl: (6) arbitrary sensitive diagnostic', 'DNS_FAILED'),
        (22, '404 0\n', 'arbitrary sensitive diagnostic', 'HTTP_ERROR'),
        (60, '000 0\n', 'arbitrary sensitive diagnostic', 'TLS_FAILED'),
        (28, '000 0\n', '', 'TIMEOUT'),
        (0, '302 1\n', '', 'RESPONSE_METADATA_REJECTED'),
        (0, 'arbitrary sensitive diagnostic', '', 'RESPONSE_METADATA_REJECTED'),
    ]
    for rc, stdout, stderr, expected in cases:
        with patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess(
                [], rc, stdout, stderr)) as run:
            try:
                result = download_archive(url, 'fixed.tar', 90460, {})
            except SourceCommandFailure as exc:
                if expected != exc.reason or exc.returncode != rc or 'sensitive' in str(exc):
                    raise RuntimeError('source transport failure selftest mismatch') from None
            else:
                if expected is not None or result != (200, 0):
                    raise RuntimeError('source transport success selftest mismatch')
            args, kwargs = run.call_args
            command = args[0]
            if (run.call_count != 1 or command[:2] != ['curl', '--disable'] or
                    command[command.index('--proto') + 1] != '=https' or
                    command[command.index('--proto-redir') + 1] != '=https' or
                    '--retry' in command or '--insecure' in command or '-k' in command or
                    kwargs['timeout'] != 250 or kwargs['stderr'] != subprocess.PIPE):
                raise RuntimeError('source transport command selftest mismatch')
    with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired([], 250)):
        try:
            download_archive(url, 'fixed.tar', 90460, {})
        except SourceCommandFailure as exc:
            if exc.reason != 'TIMEOUT' or exc.returncode is not None:
                raise RuntimeError('source transport timeout selftest mismatch') from None
        else:
            raise RuntimeError('source transport timeout accepted')
    with patch.object(subprocess, 'run') as run:
        try:
            download_archive('http://example.invalid/fixed.tar.xz', 'fixed.tar', 90460, {})
        except SourceCommandFailure as exc:
            if exc.reason != 'NON_HTTPS_SOURCE_REJECTED' or run.called:
                raise RuntimeError('source transport protocol selftest mismatch') from None
        else:
            raise RuntimeError('non-HTTPS source accepted')
    print('PASS_NATIVE_SOURCE_TRANSPORT_SELFTEST', len(cases) + 2, flush=True)


if __name__ == '__main__':
    selftest()
