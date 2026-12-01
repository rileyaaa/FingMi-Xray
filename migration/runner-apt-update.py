#!/usr/bin/env python3
"""Bounded recovery of the existing signed Noble index acquisition only."""
import os
from pathlib import Path
import re
import subprocess
import time

RELEASES = {
    'archive.ubuntu.com_ubuntu_dists_noble_InRelease',
    'archive.ubuntu.com_ubuntu_dists_noble-updates_InRelease',
    'security.ubuntu.com_ubuntu_dists_noble-security_InRelease',
}
FETCH = re.compile(
    r'[EW]: Failed to fetch https://(?:archive\.ubuntu\.com/ubuntu/dists/(?:noble|noble-updates)'
    r'|security\.ubuntu\.com/ubuntu/dists/noble-security)/InRelease\s+'
    r'Could not wait for server fd - select \(11: Resource temporarily unavailable\)'
    r'(?: \[IP: [0-9a-fA-F:.]+ 443\])?')
SUMMARY = 'Some index files failed to download. They have been ignored, or old ones used instead.'


def transient(output):
    # Retry only the exact completed transport failure seen on these origins.
    # Mixed diagnostics (signature, expiry, hash, HTTP, TLS, other origins)
    # deliberately fail closed, even if an EAGAIN also occurred.
    hits = 0
    for line in output.splitlines():
        if not line.startswith(('E:', 'W:')):
            continue
        if FETCH.fullmatch(line):
            hits += 1
        elif line in ('E: ' + SUMMARY, 'W: ' + SUMMARY):
            continue
        elif (line.startswith('W: Download is performed unsandboxed as root as file ') and
              line.endswith("couldn't be accessed by user '_apt'. - pkgAcquire::Run (13: Permission denied)")):
            continue  # Existing APT warning, not a retry reason or sandbox change.
        else:
            return False
    return hits > 0


def update_signed_indexes(args, lists, env=None):
    """Same command/source/trust, maximum two completed attempts in 150 s.

    No retries of package installation, solver, verification or timed-out
    subprocesses. Only caller-owned, freshly created APT lists are consumed.
    """
    lists = Path(lists)
    if (args[:3] != ['/usr/bin/sudo', '-n', '/usr/bin/apt-get'] or
            'Dir::State::lists=' + str(lists) not in args or
            'APT::Update::Error-Mode=any' not in args or
            not lists.is_dir() or lists.resolve() != lists):
        raise RuntimeError('signed APT update input drift')
    command = [*args, 'update']
    clean = dict(os.environ if env is None else env, LANG='C.UTF-8', LC_ALL='C.UTF-8')
    deadline = time.monotonic() + 150
    for attempt in (1, 2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError('signed APT update budget exhausted')
        result = subprocess.run(command, env=clean, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                encoding='utf-8', errors='replace', timeout=remaining)
        output = result.stdout
        print(output, end='' if output.endswith('\n') else '\n', flush=True)
        print('RUNNER_SIGNED_APT_UPDATE_EXIT', attempt, result.returncode, flush=True)
        if result.returncode == 0:
            if (any(line.startswith(('Err:', 'E:', 'W: Failed to fetch', 'W: ' + SUMMARY))
                    for line in output.splitlines()) or time.monotonic() >= deadline):
                raise RuntimeError('signed APT update partial success rejected')
            releases = list(lists.glob('*_InRelease'))
            if ({p.name for p in releases} != RELEASES or
                    not all(p.is_file() and not p.is_symlink() and p.stat().st_size > 0
                            for p in releases)):
                raise RuntimeError('signed APT update incomplete release inventory')
            print('PASS_RUNNER_SIGNED_APT_UPDATE', attempt, flush=True)
            return
        if (attempt == 1 and result.returncode == 100 and transient(output) and
                deadline - time.monotonic() >= 30):
            print('RUNNER_SIGNED_APT_TRANSIENT_RETRY', 'EAGAIN', flush=True)
            time.sleep(1)
            continue
        raise subprocess.CalledProcessError(result.returncode, command)
