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


def archive_command(url, archive, limit, *, write_out='%{http_code} %{num_redirects}\n'):
    # Shared exact public GET contract. Only diagnostic write-out differs.
    # --disable must be first: do not load a runner's curlrc. All source URLs
    # and redirects stay HTTPS-only, with the original TLS verification.
    return ['curl', '--disable', '--fail', '--silent', '--show-error', '--location',
            '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '20',
            '--max-time', '240', '--max-filesize', str(limit),
            '--write-out', write_out, '--output', str(archive), url]


def download_archive(url, archive, limit, env):
    stage = 'ARCHIVE_DOWNLOAD'
    command = archive_command(url, archive, limit)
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



# This is only the scoped, one-shot runner diagnostic; production GETs above
# keep their original output grammar. Never print raw URLs, headers or stderr.
def probe_mbedtls(src, parent):
    import hashlib
    import json
    from pathlib import Path
    import runpy
    import tempfile
    from urllib.parse import urlsplit

    src, parent = Path(src).resolve(), Path(parent).resolve()
    producer_path = src / 'migration/build-native-producer.py'
    data = producer_path.read_bytes()
    if (not producer_path.is_file() or producer_path.is_symlink() or
            hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() !=
            '22b44cbaec42bfb81c847fc105786a7b7c8c0d5d'):
        raise RuntimeError('fixed producer identity drift')
    producer = runpy.run_path(str(producer_path))
    plan = producer['read_plan'](src)
    rows = [row for row in plan['dependencies'] if row['name'] == 'mbedtls']
    expected_url = ('https://github.com/Mbed-TLS/mbedtls/releases/download/'
                    'mbedtls-3.6.7/mbedtls-3.6.7.tar.bz2')
    expected_hash = 'a7e8bcbec0e6f761b4af24f25677626b35f762f68eef79c08677a363212d11f6'
    if (len(rows) != 1 or rows[0]['kind'] != 'archive' or
            rows[0]['url'] != expected_url or rows[0]['bytes'] != 5473689 or
            rows[0]['hash_algorithm'] != 'sha256' or rows[0]['hash'] != expected_hash):
        raise RuntimeError('fixed mbedtls archive identity drift')
    row = rows[0]
    env = producer['clean_env']()
    # Captured in memory only. All fields below are reduced to a fixed
    # vocabulary or numeric values before logging. Never use a signed URL
    # as a second request or persist the downloaded archive.
    write_out = ('%{http_code} %{num_redirects} %{http_connect} %{ssl_verify_result}\n'
                 '%{url_effective}\n%header{server}\n%header{via}\n'
                 '%header{x-github-request-id}\n%header{x-ms-error-code}\n'
                 '%header{retry-after}\n')
    result = dict(asset_id=464469768, source='GITHUB_OFFICIAL_RELEASE',
                  attempts=1, http=None, redirects=None, http_connect=None,
                  tls_verify_result=None, final_host='UNKNOWN',
                  endpoint_owner='UNKNOWN', server_hint='UNKNOWN',
                  via_present=None, github_request_id_present=None,
                  azure_error='UNKNOWN', retry_after_present=None,
                  exit=None, reason='NOT_RUN', bytes=None, sha256=None,
                  identity_match=False, full_build='NOT_RUN')
    with tempfile.TemporaryDirectory(prefix='fingmi-mbedtls-probe-', dir=parent) as tmp:
        archive = Path(tmp) / 'mbedtls.tar.bz2'
        cmd = archive_command(row['url'], archive, row['bytes'], write_out=write_out)
        try:
            response = subprocess.run(cmd, env=env, check=False, timeout=250,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, encoding='utf-8', errors='replace')
        except subprocess.TimeoutExpired:
            result['reason'] = 'TIMEOUT'
        except OSError:
            result['reason'] = 'LAUNCH_FAILED'
        else:
            result['exit'] = response.returncode
            result['reason'] = (curl_failure(response.returncode, response.stderr)
                                if response.returncode else 'RESPONSE_METADATA_REJECTED')
            fields = response.stdout.split('\n')
            meta = re.fullmatch(r'([0-9]{3}) ([0-9]{1,3}) ([0-9]{3}) ([0-9]{1,10})',
                                fields[0])
            if meta and len(fields) == 8 and fields[-1] == '':
                http, redirects, connect, tls = map(int, meta.groups())
                result.update(http=http, redirects=redirects, http_connect=connect,
                              tls_verify_result=tls)
                # Endpoint owner is a hostname attribution, not proof of
                # which origin or intermediary generated the HTTP response.
                hosts = {'github.com': 'GITHUB_RELEASE_FRONTEND',
                         'release-assets.githubusercontent.com': 'GITHUB_RELEASE_ASSETS',
                         'objects.githubusercontent.com': 'GITHUB_OBJECTS',
                         'github-releases.githubusercontent.com': 'GITHUB_RELEASES'}
                try:
                    parsed = urlsplit(fields[1])
                    host = parsed.hostname
                    if parsed.scheme == 'https' and parsed.username is None and parsed.password is None:
                        result['final_host'] = host if host in hosts else 'OTHER_REDACTED'
                        result['endpoint_owner'] = hosts.get(host, 'UNATTRIBUTED')
                except ValueError:
                    pass
                server = fields[2].strip().lower()
                if server == 'github.com':
                    result['server_hint'] = 'GITHUB'
                elif server.startswith('windows-azure-blob/'):
                    result['server_hint'] = 'AZURE_BLOB'
                elif server in ('envoy', 'nginx', 'varnish', 'cloudflare'):
                    result['server_hint'] = server.upper()
                elif server:
                    result['server_hint'] = 'OTHER_REDACTED'
                result['via_present'] = bool(fields[3].strip())
                result['github_request_id_present'] = bool(fields[4].strip())
                code = fields[5].strip()
                azure_codes = {'AuthenticationFailed', 'AuthorizationFailure',
                               'AuthorizationPermissionMismatch', 'PublicAccessNotPermitted',
                               'BlobNotFound', 'ResourceNotFound', 'ServerBusy',
                               'OperationTimedOut', 'InternalError'}
                result['azure_error'] = code if code in azure_codes else (
                    'OTHER_REDACTED' if code else 'ABSENT')
                result['retry_after_present'] = bool(fields[6].strip())
                if connect in (401, 403, 407, 429, 451) or http in (401, 403, 407, 429, 451):
                    result['reason'] = 'HTTP_RESTRICTION_OR_RATE_LIMIT'
                elif code in ('AuthenticationFailed', 'AuthorizationFailure',
                              'AuthorizationPermissionMismatch', 'PublicAccessNotPermitted'):
                    result['reason'] = 'RESPONSE_ACCESS_ERROR_HINT'
                elif http == 618:
                    result['reason'] = 'HTTP_618_UNCLASSIFIED'
                elif response.returncode == 0 and http == 200 and tls == 0:
                    if not archive.is_file() or archive.is_symlink():
                        result['reason'] = 'ARCHIVE_ABSENT'
                    else:
                        size = archive.stat().st_size
                        result['bytes'] = size
                        if size == row['bytes']:
                            result['sha256'] = producer['digest'](archive, 'sha256')
                            result['identity_match'] = result['sha256'] == expected_hash
                        result['reason'] = ('EXACT_RELEASE_MATCH' if result['identity_match']
                                            else 'ARCHIVE_SIZE_OR_SHA256_MISMATCH')
    print('MBEDTLS_ARCHIVE_PROBE_RESULT', json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['identity_match'] else 1

if __name__ == '__main__':
    import sys
    if len(sys.argv) == 4 and sys.argv[1] == '--probe-mbedtls':
        try:
            sys.exit(probe_mbedtls(sys.argv[2], sys.argv[3]))
        except Exception as exc:
            # Do not print exception values that could contain a URL or header.
            print('MBEDTLS_ARCHIVE_PROBE_SETUP_FAILED', type(exc).__name__, flush=True)
            sys.exit(1)
    elif len(sys.argv) == 1:
        selftest()
    else:
        sys.exit('invalid native source transport invocation')
