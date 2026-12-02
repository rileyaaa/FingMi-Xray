#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""External transcript session: fixed TV consumers, exact AAR delta and real Android tests."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = 'migration/subtitle-transcript/'
PACKAGE = 'androidx/media3/exoplayer/text/'
TARGET = 'libraries/exoplayer/src/main/java/' + PACKAGE
CONTENT = '9d839893cb2daed73d24a6678310d4b6bd284a3c'
SOURCES = {
    'ExternalSubtitleId.java': '613cecc94ea96e79c46afbda48d78f6b19d152fe',
    'TranscriptLoads.java': '54b1c52bbac29a2da01144051d5dc6177b017da9',
    'TranscriptOwners.java': '90cb9fbbd0a5b541c710d0b4826dc2dda5d0f468',
    'SubtitleTranscript.java': '59a8b83a415edf8d9d4ef4a9c768cd8b675b46be',
    'SubtitleTranscriptParserFactory.java': 'b7fadb469f2c56633800245ad20c718e964c0cdf',
    'SubtitleTranscriptSession.java': 'a1a5da4e45d418f0fa47644b1bb87ff2a175b8ea',
}
CONTRACT = 'TranscriptLifecycleContract.java'
CONTRACT_BLOB = '0d6b31d299f37bbcc7367bd4ae7dc8c1a70eda08'
TEST = 'SubtitleTranscriptSessionTest.java'
TEST_BLOB = '58f5cb21a397eac427b4dfd25a74faf4b23eee4e'
TEST_CLASS = 'androidx.media3.exoplayer.text.SubtitleTranscriptSessionTest'
CASES = {'actualFileLoaderAndIndependentOffsets', 'exactGenerationAndPreloadPromotion',
         'wrongTrackAndUnprovenTimeBaseNeverLoad', 'retryPanelDisableAndLoaderReplacement',
         'ordinaryRenderingParserRemainsGenuine'}
MARKER = 'PASS_SUBTITLE_TRANSCRIPT_LOCAL 59 REAL_EXECUTOR_OWNERSHIP_NOT_ANDROID_PLAYER'
PURE = ('ExternalSubtitleId.java', 'TranscriptLoads.java', 'TranscriptOwners.java')
PURE_CLASSES = {PACKAGE + n + '.class' for n in ('ExternalSubtitleId', 'TranscriptLoads',
                'TranscriptLoads$1', 'TranscriptLoads$Slot', 'TranscriptOwners', 'TranscriptOwners$Factory')}
ADDED = PURE_CLASSES | {PACKAGE + n + '.class' for n in ('SubtitleTranscript',
                'SubtitleTranscriptParserFactory', 'SubtitleTranscriptSession', 'SubtitleTranscriptSession$1')}
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'
AGENT = '7d33c31b19ea5c614c8e97c1a1089ed292ca118b'
MEDIA = {
    'common/src/main/java/androidx/media3/common/Player.java': '68cef5bf4661a43a1b3a710294d674c56c98b61a',
    'common/src/main/java/androidx/media3/common/SimpleBasePlayer.java': '7c71099cd39895584bf30a6dbc83d614a621b4c0',
    'common/src/main/java/androidx/media3/common/MediaItem.java': '8404c1cc968d432bb070c4a95e5f7cd570dcbdb7',
    'common/src/main/java/androidx/media3/common/Timeline.java': 'ddc1080ffda65aefa60c1ada149008785e11f325',
    'common/src/main/java/androidx/media3/common/Tracks.java': 'd605bbd575915348cafba013ed9118d4c38f65e7',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/DefaultMediaSourceFactory.java': '5f4f23d57f52713fe6692033e80a1bb782bc668b',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/MergingMediaPeriod.java': '26e729bdb92a5591e253f732bd7067ed9e159376',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/ProgressiveMediaPeriod.java': '6c73c4a3544c068e41cb2c484fa2e4b315778dc6',
    'exoplayer/src/main/java/androidx/media3/exoplayer/text/TextRenderer.java': '148a71982cb641a64cd3da4d6371326668b0f0a7',
    'extractor/src/main/java/androidx/media3/extractor/text/SubtitleTranscodingTrackOutput.java': 'a54ce0cb06786c3920b48c0f2670185243453a06',
    'extractor/src/main/java/androidx/media3/extractor/text/DefaultSubtitleParserFactory.java': 'c28351a6ea144540ba992ae9dd09add90a95dc43',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('subtitle transcript: ' + why)


def content_helper(src):
    # Reuse the exact earlier fixed-blob verification, not a weaker parallel check.
    import hashlib
    path = src / 'migration/adopt-subtitle-content.py'
    raw = path.read_bytes()
    require(path.is_file() and path.resolve() == path and
            hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == CONTENT,
            'content helper identity drift')
    return runpy.run_path(str(path))


def source_preflight(src):
    content = content_helper(src)
    content['source_preflight'](src)
    files = {n: content['fixed'](src, BASE + n, oid) for n, oid in SOURCES.items()}
    files[CONTRACT] = content['fixed'](src, BASE + CONTRACT, CONTRACT_BLOB)
    files[TEST] = content['fixed'](src, BASE + TEST, TEST_BLOB)
    return content, files


def preflight(src):
    content, _ = source_preflight(src)
    fixed = content['fixed']
    host = 'app/src/main/java/com/fongmi/android/tv/'
    session = fixed(src, host + 'player/exo/ExoPlayerSession.java',
                    '1361170eb1591ddccdca79251fd6cd6d0b17da9c').read_text(encoding='utf-8')
    media = fixed(src, host + 'player/exo/ExoMediaSourceFactory.java',
                  '591bac5944a2e1b95b3ac73a25dfa1eb678b4830').read_text(encoding='utf-8')
    engine = fixed(src, host + 'player/exo/ExoPlayerEngine.java',
                   '968e64bc90344a0053b2b1783ac5d42d5ac06489').read_text(encoding='utf-8')
    item = fixed(src, host + 'player/media/MediaItemFactory.java',
                 'c62d527ae4c8e22f228055981957991ae1be3f40').read_text(encoding='utf-8')
    panel = fixed(src, host + 'ui/dialog/PlaybackContentPanel.java',
                  'eecf356bc57ddc7fe6d5193f23c33220011fcee7').read_text(encoding='utf-8')
    libass = fixed(src, 'migration/libass-session/LibassPlaybackSession.java',
                   '863b027895d7d791d4f3cd39c8404ade9b055658').read_text(encoding='utf-8')
    require(all(x in session for x in ('new SubtitleTranscriptSession()', 'setLoader(new SubtitleFileContent(proxy))',
        'subtitleTranscriptSession.setPlayer(player)', 'subtitleTranscriptSession.setPreloadMediaItem(mediaItem)',
        'subtitleTranscriptSession.setPreloadMediaItem(null)', 'subtitleTranscriptSession.close()'))
        and all(x in media for x in ('subtitleTranscriptSession.forMediaItem(mediaItem)',
        'libassPlaybackSession.createMediaComponents(mediaItem, extractorsFactory, transcript)',
        'new SubtitleTranscriptParserFactory(transcript)'))
        and all(x in engine for x in ('getContent(format, isPrimary ? offsets.primaryMs : offsets.secondaryMs)',
        'setContentEnabled(enabled)', 'canRetryContent(format)', 'retryContent(format)'))
        and 'new MediaItem.RequestMetadata.Builder()' in item and '"external:" + UUID.nameUUIDFromBytes' in item
        and 'primary == first && secondary == second' in panel
        and 'SubtitleParser.Factory parserFactory)' in libass, 'fixed actual TV/Libass consumer drift')
    print('PASS_SUBTITLE_TRANSCRIPT_FIXED_TV_CONSUMERS_NOT_HOST_JAVAC', flush=True)


def contract(src, scratch, java_home, env, step, jars=()):
    content, files = source_preflight(src)
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    classes = scratch / 'classes'
    classes.mkdir()
    java_home = Path(java_home).resolve()
    cmd = [java_home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
           '-Xlint:all,-options', '-Werror', '-d', classes]
    expected = {PACKAGE + n + '.class' for n in ('TranscriptLifecycleContract',
                'TranscriptLifecycleContract$Late', 'TranscriptLifecycleContract$Media')}
    if jars:
        cmd += ['-classpath', os.pathsep.join(map(str, jars)), files[CONTRACT]]
    else:
        value = content['fixed'](src, 'migration/subtitle-content/SubtitleContent.java',
                                '0d7257858d99c519bda112aa7e3d33f34ee02064')
        cmd += [value, *(files[n] for n in PURE), files[CONTRACT]]
        expected |= PURE_CLASSES | (content['ADDED']['lib-common'] -
                                    {'androidx/media3/common/text/SubtitleContentLoader.class'})
    step('subtitle-transcript-contract-javac', cmd, scratch, clean)
    require({p.relative_to(classes).as_posix() for p in classes.rglob('*.class')} == expected,
            'pure contract class inventory drift')
    raw = step('subtitle-transcript-contract-jvm', [java_home / 'bin/java', '-ea', '-cp',
        os.pathsep.join(map(str, (classes, *jars))), 'androidx.media3.exoplayer.text.TranscriptLifecycleContract'],
        scratch, clean)
    require(raw.splitlines().count(MARKER) == 1, 'real lifecycle contract output absent')


def local(src):
    javac = shutil.which('javac')
    require(javac is not None, 'JDK missing')
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='subtitle-transcript-local-') as temp:
        contract(src, Path(temp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    content, files = source_preflight(src)
    fixed = content['fixed']
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run AAR drift')
    for path, oid in MEDIA.items():
        fixed(root, 'libraries/' + path, oid)
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    exo = aars['lib-exoplayer']
    before = ops['archive'](exo)
    require(ADDED.isdisjoint(before[1][0]), 'class collision')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    for name in SOURCES:
        with (root / TARGET / name).open('xb') as out:
            out.write(files[name].read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('subtitle-transcript-real-exoplayer-assemble',
        command + [':lib-exoplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    outputs = [p for p in (root / 'libraries/exoplayer').rglob('lib-exoplayer-release.aar') if 'outputs' in p.parts]
    require(outputs == [exo], 'actual exoplayer AAR identity')
    after = ops['archive'](exo)
    ops['delta'](before[1], after[1], ADDED, set())
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'unrelated AAR drift')
    scratch = work / 'subtitle-transcript-real-aar-test'
    scratch.mkdir()
    common = scratch / 'common.jar'
    common.write_bytes(ops['archive'](aars['lib-common'])[0])
    jar = scratch / 'exoplayer.jar'
    jar.write_bytes(after[0])
    def step(label, cmd, cwd, clean):
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 60)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    shas = {n: sha(p) for n, p in aars.items()}
    contract(src, scratch, env['JAVA_HOME'], env, step, jars=(common, jar))
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during contract')
    print('PASS_SUBTITLE_TRANSCRIPT_REAL_AAR_STRICT_DELTA', len(ADDED), 59,
          'NOT_ANDROID_PLAYER_OR_EMBEDDED_TRANSCRIPT', flush=True)
    return {'shas': shas, 'added': ADDED}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before JUnit')
    content, files = source_preflight(src)
    fixed = content['fixed']
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in
            (module / 'build.gradle.kts').read_text(encoding='utf-8'), 'fixed release test model missing')
    target = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as out:
        out.write(files[TEST].read_bytes())
    agent['run_test_step'](producer, 'subtitle-transcript-real-android-junit',
        position['font_helper'](src)['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    log = work / 'logs/subtitle-transcript-real-android-junit.log'
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'missing/ambiguous actual transcript JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows), 'actual transcript JUnit failure')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during JUnit')
    print('PASS_SUBTITLE_TRANSCRIPT_REAL_ANDROID_JUNIT', len(rows),
          'REAL_PLAYER_STATE_FILE_PARSER_SYNTHETIC_MEDIA_NOT_EMBEDDED_OR_DEVICE', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-subtitle-transcript.py --local <candidate-source-root>')
    local(Path(sys.argv[2]).resolve())
