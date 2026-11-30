#!/usr/bin/env python3
"""Independent host Javac scope; never grants full-candidate credit."""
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
RESERVE_SECONDS = 240
WRAPPER_SHA256 = 'b84e04fa845fecba48551f425957641074fcc00a88a84d2aae5808743b35fc85'


def require(ok, why):
    if not ok:
        raise RuntimeError('host-javac scope: ' + why)


def plan(labels, prerequisites):
    """Check the original full graph; build a separate diagnostic projection."""
    labels = tuple(labels)
    require(len(labels) == len(set(labels)) == 65 and labels[-2:] == (HOST, PACKAGE),
            'full gate inventory/order drift')
    require(set(prerequisites) <= set(labels) and DEFERRED <= set(labels), 'unknown gate')
    require(set(prerequisites[PACKAGE]) == set(labels) - {PACKAGE}, 'full package prerequisites drift')
    require(prerequisites[DISC] == DISC_ORIGINAL, 'ISO dependency edge drift')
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


class OwnedMediaGradle:
    """Reuse only this scoped run's normal Media3 daemon, not build outputs."""
    def __init__(self, work, root, env, producer, deadline):
        self.root = root
        self.work = work
        self.env = dict(env)
        self.producer = producer
        self.deadline = deadline
        self.home = work.parent / 'full-gradle-home'
        self.used = False
        self.closed = False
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
        require(not (self.home / 'init.gradle').exists() and not (self.home / 'init.gradle.kts').exists()
                and not (self.home / 'init.d').exists(), 'unexpected user init scripts')

    def step(self, label, command, cwd, env, logs, deadline, timeout=900):
        command = list(command)
        if cwd == self.root and command[:2] == ['bash', 'gradlew']:
            self.check(env)
            require(not self.closed, 'media command after daemon teardown')
            if (command.count('--no-daemon') == 1 and '--no-configuration-cache' in command and
                    '--max-workers=2' in command and '-Dorg.gradle.java.home=' + env['JAVA_HOME'] in command and
                    not any(x in command for x in ('--daemon', '--stop', '--status', '--foreground'))):
                command[command.index('--no-daemon')] = '--daemon'
                self.used = True
                print('HOST_JAVAC_SCOPE_OWNED_MEDIA_DAEMON', label, flush=True)
        return self.producer['run_step'](label, command, cwd, env, logs, deadline, timeout)

    def stop(self):
        if self.closed:
            return
        self.closed = True
        if self.used:
            self.check(self.env)
            self.producer['run_step']('host-javac-owned-media-daemon-stop',
                ['bash', 'gradlew', '--stop', '--offline'], self.root, self.env,
                self.work / 'logs', self.deadline, 30)
            print('HOST_JAVAC_SCOPE_OWNED_MEDIA_DAEMON_STOPPED', flush=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop()
