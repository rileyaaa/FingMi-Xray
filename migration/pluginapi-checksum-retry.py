#!/usr/bin/env python3
"""Bounded same-origin retry of the fixed pluginapi release sidecars only."""
import email.utils
import math
import re
import time
import urllib.error
import urllib.request

COORDINATE = 'org.robolectric:pluginapi:4.16'
BASE = 'https://repo.maven.apache.org/maven2/org/robolectric/pluginapi/4.16/pluginapi-4.16.jar.'
REQUEST_TIMEOUT = 15
MAX_WAIT = 60
REPLAY_RESERVE = 60


def retry_after_seconds(headers, now):
    values = headers.get_all('Retry-After', []) if headers is not None else []
    if not values:
        return None, 'NO_RETRY_AFTER'
    if len(values) != 1 or len(values[0]) > 128:
        return None, 'INVALID_RETRY_AFTER'
    value = values[0].strip()
    if re.fullmatch(r'[0-9]{1,10}', value):
        return max(1, int(value)), None
    try:
        date = email.utils.parsedate_to_datetime(value)
        if date.tzinfo is None:
            raise ValueError('timezone required')
        return max(1, math.ceil(date.timestamp() - now)), None
    except (ValueError, TypeError, OverflowError, OSError):
        return None, 'INVALID_RETRY_AFTER'


def read_sidecar(opener, algorithm, env, deadline, retry_available, limited, *,
                 monotonic=time.monotonic, now=time.time, sleep=time.sleep):
    if algorithm not in ('sha1', 'sha256'):
        raise RuntimeError('unexpected pluginapi sidecar algorithm')
    url = BASE + algorithm
    request = urllib.request.Request(url, headers={'User-Agent': 'FingMi-fixed-release-identity'})
    while True:
        if limited(env):
            raise RuntimeError('rate limit before original pluginapi checksum read')
        if deadline - monotonic() < REQUEST_TIMEOUT:
            raise RuntimeError('pluginapi checksum deadline before request')
        try:
            with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
                if response.geturl() != url or response.status != 200:
                    raise RuntimeError('published checksum endpoint drift')
                return response.read(257), retry_available
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and exc.geturl() == url:
                print('FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP', COORDINATE, algorithm, 404, flush=True)
                exc.close()
                return None, retry_available
            if exc.code != 429:
                raise
            print('FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP', COORDINATE, algorithm, 429, flush=True)
            delay, reason = retry_after_seconds(exc.headers, now())
            if exc.geturl() != url:
                reason = 'ENDPOINT_MISMATCH'
            elif not retry_available:
                reason = 'RETRY_EXHAUSTED'
            elif reason is None and delay > MAX_WAIT:
                reason = 'WAIT_CAP'
            elif reason is None and deadline - monotonic() < delay + 2 * REQUEST_TIMEOUT + REPLAY_RESERVE:
                reason = 'SHARED_BUDGET'
            exc.close()
            if reason is None:
                retry_available = False
                wake = monotonic() + delay
                print('FIXED_DEPENDENCY_CHECKSUM_RETRY_ONCE', COORDINATE, algorithm,
                      'wait_s=' + str(delay), flush=True)
                sleep(delay)
                if monotonic() < wake or limited(env) or deadline - monotonic() < 2 * REQUEST_TIMEOUT + REPLAY_RESERVE:
                    reason = 'RETRY_WINDOW_LOST'
                else:
                    continue
            env['FINGMI_GRADLE_OFFLINE'] = '1'
            print('FIXED_DEPENDENCY_CHECKSUM_DEFERRED', COORDINATE, algorithm, reason,
                  'retry_after_s=' + (str(delay) if delay is not None else 'UNKNOWN'), flush=True)
            print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)
            raise RuntimeError('pluginapi published checksum rate limited; offline replay not reached') from exc
