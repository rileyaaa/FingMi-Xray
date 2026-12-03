#!/usr/bin/env python3
"""Independent host Javac scope; never grants full-candidate credit."""
import hashlib
import math
import os
from pathlib import Path
import stat
import time

DEFERRED = frozenset({
    'MPV_UNSIGNED_APK', 'AUDIO_EFFECTS_ADOPTION',
    'ISO_URI_SDR_SOURCE_ADOPTION', 'ISO_SUBTITLE_ADOPTION',
    'SECONDARY_TEXT_ANDROID_JUNIT', 'LIBASS_SESSION_ANDROID_JUNIT',
    'HOST_UI_ANDROID_JUNIT', 'HOST_TRACK_SELECTION_ANDROID_JUNIT',
    'HOST_VIDEO_TRANSFORM_ANDROID_JUNIT', 'HOST_VOD_SOURCE_ANDROID_JUNIT',
    'HOST_SUBTITLE_CONTENT_ANDROID_JUNIT', 'HOST_SUBTITLE_TRANSCRIPT_ANDROID_JUNIT',
    'HOST_CONTENT_TYPE_ANDROID_JUNIT', 'HOST_EMBEDDED_TRANSCRIPT_ANDROID_JUNIT',
    'HOST_LIBASS_ROUTE_ANDROID_JUNIT', 'HOST_SUBTITLE_OFFSET_ANDROID_JUNIT',
    'HOST_ORDINARY_CUE_ANDROID_JUNIT', 'HOST_LIBASS_VIEW_ANDROID_JUNIT',
    'HOST_ISO_DISC_PREPARATION_ANDROID_JUNIT', 'HOST_EXO_DECODER_ANDROID_JUNIT',
    'HOST_UNSIGNED_CANDIDATE',
})
HOST = 'HOST_ACTUAL_COMPILE'
PACKAGE = 'HOST_UNSIGNED_CANDIDATE'
DISC = 'HOST_MPV_DISC_STREAM_ADOPTION'
DISC_ORIGINAL = ('HOST_MPV_GEOMETRY_ADOPTION', 'ISO_SUBTITLE_ADOPTION')
DISC_SCOPED = ('HOST_MPV_GEOMETRY_ADOPTION', 'ISO_SUBTITLE_AAR_REPRODUCTION')
HDMV = 'HOST_EXO_HDMV_TRANSPORT_ADOPTION'
HDMV_INPUTS = ('HOST_EXO_DECODER_ADOPTION', 'HOST_ANDROID_LIBASS_ADOPTION')
DECODER_JUNIT = 'HOST_EXO_DECODER_ANDROID_JUNIT'
RESERVE_SECONDS = 240
# 46971549193 / 46984134275: host projection, AVIF and actual Javac
# took 161.4 / 166.4s; task guard 6.0 / 6.4s; successful assemble
# took 344.176s and the later 346s window timed out. Preserve the
# existing audit allowance, and reserve 510s for actual assemble (+48%).
HOST_COMPILE_ALLOWANCE_SECONDS = 210
# Additional distinct rebuild admission; the existing host compile and
# package reserves stay intact. The previous slow run had 187s prehost slack.
HOST_AVIF_REBUILD_ALLOWANCE_SECONDS = 90
HOST_GUARD_ALLOWANCE_SECONDS = 30
HOST_ASSEMBLY_HANDOFF_SECONDS = 5
HOST_ASSEMBLY_MIN_SECONDS = 510
HOST_ASSEMBLY_CAP_SECONDS = 600
HOST_APK_AUDIT_SECONDS = 120
HOST_PACKAGE_RESERVE_SECONDS = (HOST_GUARD_ALLOWANCE_SECONDS + HOST_ASSEMBLY_HANDOFF_SECONDS
                                + HOST_ASSEMBLY_MIN_SECONDS + HOST_APK_AUDIT_SECONDS)
FULL_RESERVE_SECONDS = (HOST_COMPILE_ALLOWANCE_SECONDS + HOST_AVIF_REBUILD_ALLOWANCE_SECONDS
                        + HOST_PACKAGE_RESERVE_SECONDS)
CANDIDATE_JOB_SECONDS = 4500
STAGE_ALLOWANCE_SECONDS = 60
NODE_TAIL_ALLOWANCE_SECONDS = 90
NATIVE_CLEANUP_ALLOWANCE_SECONDS = 60
# Preparation was 499.5 / 529.8s. Even unusually fast preparation
# cannot grant more than this bounded outer lane (450s planning envelope).
# For normal/slower runs the actual preparation clips it further.
NATIVE_OUTER_LIMIT_SECONDS = (CANDIDATE_JOB_SECONDS - STAGE_ALLOWANCE_SECONDS
                              - NODE_TAIL_ALLOWANCE_SECONDS - 450)
NATIVE_LIMIT_SECONDS = NATIVE_OUTER_LIMIT_SECONDS - NATIVE_CLEANUP_ALLOWANCE_SECONDS
WRAPPER_SHA256 = 'b84e04fa845fecba48551f425957641074fcc00a88a84d2aae5808743b35fc85'


def require(ok, why):
    if not ok:
        raise RuntimeError('host-javac scope: ' + why)


def full_native_window(recovery_started, now):
    """Admission budget from the actual recovery entry, not a new job timeout."""
    require(math.isfinite(recovery_started) and math.isfinite(now)
            and now >= recovery_started, 'invalid recovery monotonic clock')
    recovery_limit = CANDIDATE_JOB_SECONDS - STAGE_ALLOWANCE_SECONDS - NODE_TAIL_ALLOWANCE_SECONDS
    outer = min(NATIVE_OUTER_LIMIT_SECONDS, recovery_limit - (now - recovery_started))
    deadline = min(now + NATIVE_LIMIT_SECONDS, now + outer - NATIVE_CLEANUP_ALLOWANCE_SECONDS)
    if deadline - now <= FULL_RESERVE_SECONDS:
        raise RuntimeError('native build deadline before full-native-admission')
    return outer, deadline


def require_phase_window(label, deadline, now, minimum):
    require(math.isfinite(deadline) and math.isfinite(now), 'invalid host monotonic clock')
    remaining = math.floor(deadline - now)
    print('FULL_HOST_PHASE_ADMISSION', label, 'remaining_s', remaining,
          'minimum_s', minimum, flush=True)
    if remaining < minimum:
        print('FULL_HOST_PHASE_BUDGET_REJECTED', label, 'remaining_s', remaining,
              'minimum_s', minimum, flush=True)
        raise RuntimeError('native build deadline before ' + label)
    return remaining


def host_compile_window(deadline, now):
    """Full qualified host only: no projection/Javac may borrow package time."""
    require_phase_window('full-host-actual-compile', deadline, now, FULL_RESERVE_SECONDS)
    return deadline - HOST_PACKAGE_RESERVE_SECONDS


def host_package_windows(deadline, now):
    """Reserve actual assemble and audit before starting the negative graph."""
    require_phase_window('unsigned-task-guard-negative-graph', deadline, now,
                         HOST_PACKAGE_RESERVE_SECONDS)
    assembly_deadline = deadline - HOST_APK_AUDIT_SECONDS
    guard_deadline = assembly_deadline - HOST_ASSEMBLY_MIN_SECONDS - HOST_ASSEMBLY_HANDOFF_SECONDS
    return guard_deadline, assembly_deadline


def host_assembly_window(deadline, now):
    """Check again after guard execution; launch wrapper enforces the same floor."""
    assembly_deadline = deadline - HOST_APK_AUDIT_SECONDS
    require_phase_window('full-host-unsigned-apks', assembly_deadline, now,
                         HOST_ASSEMBLY_MIN_SECONDS)
    return assembly_deadline


def plan(labels, prerequisites):
    """Check the original full graph; build a separate diagnostic projection."""
    labels = tuple(labels)
    require(len(labels) == len(set(labels)) == 65 and labels[-2:] == (HOST, PACKAGE),
            'full gate inventory/order drift')
    require(set(prerequisites) <= set(labels) and DEFERRED <= set(labels), 'unknown gate')
    require(set(prerequisites[PACKAGE]) == set(labels) - {PACKAGE}, 'full package prerequisites drift')
    require(prerequisites[DISC] == DISC_ORIGINAL, 'ISO dependency edge drift')
    # HDMV consumes the real reviewed AARs, not the selector test receipt.
    # Both the adoption and selector JUnit remain mandatory for full packaging.
    require(HDMV in labels and HDMV not in DEFERRED and DECODER_JUNIT in DEFERRED
            and prerequisites.get(HDMV) == HDMV_INPUTS, 'HDMV structural dependency edge drift')
    require(prerequisites.get(DECODER_JUNIT) == (HDMV_INPUTS[0],),
            'Exo decoder JUnit dependency edge drift')
    scoped = {}
    visited = set()
    for label in labels:
        before = tuple(prerequisites.get(label, ()))
        require(set(before) <= visited, 'forward or missing prerequisite ' + label)
        visited.add(label)
        if label in DEFERRED:
            continue
        needed = DISC_SCOPED if label == DISC else before
        require(not DEFERRED.intersection(needed), 'unreviewed deferred dependency ' + label)
        scoped[label] = needed
    require(len(scoped) == 44 and HOST in scoped and PACKAGE not in scoped, 'scoped gate inventory')
    return scoped


def compile_tasks_executed(log):
    lines = log.splitlines()
    for flavor in ('Leanback', 'Mobile'):
        task = '> Task :app:compile' + flavor + 'ReleaseJavaWithJavac'
        found = [line for line in lines if line == task or line.startswith(task + ' ')]
        require(found == [task], 'actual task execution not established ' + flavor)


REPOSITORY_POLICY_BLOB = 'feb5861c870f35a37844ea6c1643a9219a0d455f'


def repository_policy_bytes(path, *, installed=False):
    """Read a regular, single-link owned file without following its final link."""
    try:
        require(path.is_absolute() and path.resolve() == path, 'repository policy file location')
        before = path.lstat()
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
                and before.st_nlink == 1 and 0 < before.st_size <= 16384
                and not (stat.S_IMODE(before.st_mode) & 0o022)
                and (not installed or stat.S_IMODE(before.st_mode) == 0o600),
                'repository policy file identity')
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
            opened = os.fstat(stream.fileno())
            require((opened.st_dev, opened.st_ino, opened.st_mode, opened.st_nlink,
                     opened.st_uid, opened.st_size) ==
                    (before.st_dev, before.st_ino, before.st_mode, before.st_nlink,
                     before.st_uid, before.st_size), 'repository policy file changed')
            data = stream.read(16385)
        require(len(data) == before.st_size, 'repository policy file changed')
        return data
    except OSError as exc:
        raise RuntimeError('host-javac scope: repository policy file unavailable') from exc


def verify_repository_init(home, env):
    # Retain the no-init contract unless the ordinary installer explicitly
    # identified this very run's private home. No user-global exception.
    require(all(not os.path.lexists(home / name) for name in ('init.gradle', 'init.gradle.kts')),
            'unexpected user init scripts')
    folder = home / 'init.d'
    marker = env.get('FINGMI_REPOSITORY_POLICY_HOME')
    if marker is None:
        require(not os.path.lexists(folder), 'unexpected user init scripts')
        return
    require(marker == str(home), 'repository policy home marker drift')
    # The frozen entry passes its candidate tree to the native continuation.
    # Bind the source to that same run, not an arbitrary caller-supplied path.
    source = Path(__file__).with_name('gradle-repositories.init.gradle')
    require(source == home.parent / 'candidate/migration/gradle-repositories.init.gradle',
            'repository policy source outside owned candidate')
    try:
        info = folder.lstat()
        require(stat.S_ISDIR(info.st_mode) and folder.resolve() == folder
                and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
                'repository policy directory identity')
        target = folder / 'fingmi-repositories.init.gradle'
        require(list(folder.iterdir()) == [target], 'unexpected user init scripts')
    except OSError as exc:
        raise RuntimeError('host-javac scope: repository policy directory unavailable') from exc
    original = repository_policy_bytes(source)
    require(hashlib.sha1(b'blob %d\0' % len(original) + original).hexdigest() == REPOSITORY_POLICY_BLOB,
            'repository policy source identity')
    require(repository_policy_bytes(target, installed=True) == original,
            'repository policy installed identity')


class OwnedMediaGradle:
    """Reuse only this run's normal owned Media3 daemon, not build outputs."""
    def __init__(self, work, root, env, producer, deadline, *, full=False):
        self.root = root
        self.work = work
        self.env = dict(env)
        self.producer = producer
        self.deadline = deadline
        self.home = work.parent / 'full-gradle-home'
        self.used = False
        self.closed = False
        self.disabled = False
        self.reserve_seconds = FULL_RESERVE_SECONDS if full else RESERVE_SECONDS
        self.prefix = 'FULL_CANDIDATE' if full else 'HOST_JAVAC_SCOPE'
        self.stop_label = 'full-candidate-owned-media-daemon-stop' if full else 'host-javac-owned-media-daemon-stop'
        self.check(env)
        require(root == work / 'media' and root.resolve() == root and root.is_dir(), 'owned media root')
        props = (root / 'gradle/wrapper/gradle-wrapper.properties').read_text(encoding='utf-8')
        require('gradle-9.1.0-all.zip' in props and
                props.splitlines().count('distributionSha256Sum=' + WRAPPER_SHA256) == 1,
                'fixed Media3 wrapper identity')

    def check(self, env):
        require(env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1' and
                env.get('GRADLE_USER_HOME') == str(self.home) and self.home.is_dir() and
                self.home.resolve() == self.home and self.home.stat().st_uid == os.getuid() and
                stat.S_IMODE(self.home.stat().st_mode) == 0o700, 'owned Gradle home required')
        require(env.get('FINGMI_REPOSITORY_POLICY_HOME') ==
                self.env.get('FINGMI_REPOSITORY_POLICY_HOME'), 'repository policy context changed')
        verify_repository_init(self.home, env)

    def step(self, label, command, cwd, env, logs, deadline, timeout=900, *, minimum_timeout=0):
        command = list(command)
        reused = False
        if cwd == self.root and command[:2] == ['bash', 'gradlew']:
            self.check(env)
            require(not self.closed, 'media command after daemon teardown')
            if (not self.disabled and command.count('--no-daemon') == 1 and
                    '--no-configuration-cache' in command and '--max-workers=2' in command and
                    '-Dorg.gradle.java.home=' + env['JAVA_HOME'] in command and
                    not any(x in command for x in ('--daemon', '--stop', '--status', '--foreground'))):
                command[command.index('--no-daemon')] = '--daemon'
                self.used = reused = True
                print(self.prefix + '_OWNED_MEDIA_DAEMON', label, flush=True)
        try:
            if minimum_timeout:
                return self.producer['run_step'](label, command, cwd, env, logs, deadline, timeout,
                                                 minimum_timeout=minimum_timeout)
            return self.producer['run_step'](label, command, cwd, env, logs, deadline, timeout)
        except (Exception, SystemExit):
            if reused:
                # A timed-out client may leave its daemon active. Stop it
                # before an adoption handler restores AARs or another gate runs.
                try:
                    self._stop_daemons()
                except (Exception, SystemExit):
                    self.closed = True
                    print(self.prefix + '_OWNED_MEDIA_DAEMON_STOP_FAILED_ABORT', flush=True)
                    # No subsequent rollback/compile may consume uncertain bytes.
                    raise SystemExit(1) from None
                self.disabled = True  # no retry; independent later work uses original flags
            raise

    def _stop_daemons(self):
        if self.used:
            self.check(self.env)
            self.producer['run_step'](self.stop_label,
                ['bash', 'gradlew', '--stop', '--offline'], self.root, self.env,
                self.work / 'logs', self.deadline, 30)
            self.used = False
            print(self.prefix + '_OWNED_MEDIA_DAEMON_STOPPED', flush=True)

    def stop(self):
        if self.closed:
            return
        self.closed = True
        self._stop_daemons()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.stop()
        else:
            try:
                self.stop()
            except (Exception, SystemExit):
                # Preserve the original failure; no further gate is entered.
                print(self.prefix + '_OWNED_MEDIA_DAEMON_STOP_FAILED_DURING_ABORT', flush=True)
