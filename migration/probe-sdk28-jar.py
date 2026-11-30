#!/usr/bin/env python3
"""One normal fixed SDK28 JAR request; no cache seeding or alternate origin."""
import hashlib
import http.client
import os
from pathlib import Path
import runpy
import ssl
import sys
import time
import urllib.error
import urllib.request

BASE = 'cd7f3e59249073bba178cafb77a564b47c1790d9'
COORD = 'org.robolectric:android-all-instrumented:9-robolectric-4913185-2-i7'


def request_jar(row, opener):
    coord, origin, _, expected, size = row
    group, artifact, version = coord.split(':')
    url = origin + group.replace('.', '/') + '/' + artifact + '/' + version + '/' + artifact + '-' + version + '.jar'
    info = dict(coordinate=coord, url=url, http=None, bytes=0, expected_bytes=size, expected_sha256=expected)
    request = urllib.request.Request(url, headers={'User-Agent': 'FingMi-fixed-dependency-probe/1', 'Accept-Encoding': 'identity'})
    deadline = time.monotonic() + 100
    digest = hashlib.sha256()
    try:
        with opener.open(request, timeout=12) as response:
            info['http'] = response.status
            info['content_length'] = response.headers.get('Content-Length')
            if response.status != 200:
                return dict(info, result='HTTP_' + str(response.status))
            if (response.headers.get('Content-Encoding', 'identity').lower() != 'identity'
                    or response.headers.get('Content-Range') is not None
                    or info['content_length'] not in (None, str(size))):
                return dict(info, result='UNEXPECTED_REPRESENTATION')
            while True:
                if time.monotonic() > deadline:
                    return dict(info, result='TIME_LIMIT')
                block = response.read(min(1024 * 1024, size + 1 - info['bytes']))
                if not block:
                    break
                info['bytes'] += len(block)
                if info['bytes'] > size:
                    return dict(info, result='BODY_LIMIT')
                digest.update(block)
            info['sha256'] = digest.hexdigest()
            return dict(info, result='PIN_MATCH' if info['bytes'] == size and info['sha256'] == expected else 'JAR_PIN_MISMATCH')
    except urllib.error.HTTPError as exc:
        info['http'] = exc.code
        exc.close()
        return dict(info, result='HTTP_' + str(info['http']))
    except (OSError, urllib.error.URLError, http.client.HTTPException, ValueError) as exc:
        return dict(info, result='NETWORK_ERROR', error_type=type(getattr(exc, 'reason', exc)).__name__)


def main():
    if len(sys.argv) != 3:
        raise RuntimeError('usage: probe-sdk28-jar.py <candidate> <owned-parent>')
    src, parent = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    helper = src / 'migration/probe-fixed-dependencies.py'
    raw = helper.read_bytes()
    if not parent.is_dir() or helper.resolve() != helper or hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() != BASE:
        raise RuntimeError('fixed dependency verifier identity drift')
    base = runpy.run_path(str(helper))
    row, = (r for r in base['ROWS'] if r[0] == COORD)
    if row[1] != base['CENTRAL'] or row[3:] != ('dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7', 106130412):
        raise RuntimeError('fixed SDK28 pin drift')
    home = Path(os.environ.get('GRADLE_USER_HOME', str(Path.home() / '.gradle'))).resolve()
    cache = home / 'caches/modules-2/files-2.1'
    base['cache_file'](cache, row, 'pom')
    base['cache_file'](cache, row, 'jar')
    opener = urllib.request.build_opener(base['NoRedirect'](), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    result = request_jar(row, opener)
    base['emit']('DEPENDENCY_SDK28_JAR', **result)
    base['emit']('DEPENDENCY_SDK28_TERMINAL', artifact_pin_match=result['result'] == 'PIN_MATCH',
                 full_recovery_proven=False, full_build='NOT_RUN', cache_written=False, apk='NOT_RUN')
    return 0 if result['result'] == 'PIN_MATCH' else 1


if __name__ == '__main__':
    sys.exit(main())
