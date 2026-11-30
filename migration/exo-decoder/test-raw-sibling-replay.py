#!/usr/bin/env python3
"""Real local JDK replay controls; synthetic SOURCE annotation, not Android/AGP."""
import contextlib
import copy
import io
from pathlib import Path
import runpy
import subprocess
import tempfile

h = runpy.run_path(str(Path(__file__).with_name('verify-agp-phases.py')))
queue = h['QUEUE']
typedef = h['QUEUE_TYPEDEF']
consumer = h['EXO'] + 'Consumer.class'
source = '''package androidx.media3.exoplayer;
import java.lang.annotation.*;
final class MediaPeriodQueue {
  @Retention(RetentionPolicy.SOURCE) @Target(ElementType.TYPE_USE)
  @interface UpdatePeriodQueueResult {}
  static final int FLAG = 1;
  int result() { return FLAG; }
}
'''
stripped = source.replace('  @Retention(RetentionPolicy.SOURCE) @Target(ElementType.TYPE_USE)\n'
                          '  @interface UpdatePeriodQueueResult {}\n', '')
client = '''package androidx.media3.exoplayer;
final class Consumer {
  int read(MediaPeriodQueue q) {
    @MediaPeriodQueue.UpdatePeriodQueueResult int n = q.result();
    return n;
  }
}
'''


def javac(out, sources, cp=None):
    out.mkdir()
    args = ['javac', '-source', '8', '-target', '8', '-Xlint:-options', '-g',
            '-proc:none', '-implicit:none', '-sourcepath', '', '-d', str(out)]
    if cp is not None:
        args += ['-classpath', str(cp)]
    return subprocess.run(args + list(map(str, sources)), capture_output=True, text=True, timeout=30)


def classes(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob('*.class')}


def manifest(rows):
    return {n: h['sha'](v) for n, v in rows.items()}


def phase(raw, packed):
    return dict(javacAll=raw, packInputAll=raw, packInputAfterAll=raw,
                transformedAll=packed, packOutputAll=packed,
                recipe=['D ' + typedef.removesuffix('.class')])


def succeeds(result):
    assert result.returncode == 0, result.stderr


def reject(action):
    try:
        action()
    except RuntimeError:
        return
    raise AssertionError('invalid raw replay evidence accepted')


with tempfile.TemporaryDirectory(prefix='exo-raw-replay-') as tmp:
    root = Path(tmp).resolve()
    q, c = root / 'MediaPeriodQueue.java', root / 'Consumer.java'
    q.write_text(source)
    c.write_text(client)
    succeeds(javac(root / 'raw-old', [q, c]))
    old = classes(root / 'raw-old')
    assert set(old) == {queue, typedef, consumer}
    # Local packaging model only: remove SOURCE annotation from compiled
    # sibling and compile its stripped source. Actual AGP is checked in CI.
    q.write_text(stripped)
    succeeds(javac(root / 'packed-sibling', [q]))
    packed = classes(root / 'packed-sibling')
    assert set(packed) == {queue}
    packed[consumer] = old[consumer]
    raw_cp, packed_cp = root / 'raw-siblings.jar', root / 'packed-siblings.jar'
    raw_cp.write_bytes(h['class_archive']({n: b for n, b in old.items() if n != consumer}))
    packed_cp.write_bytes(h['class_archive']({n: b for n, b in packed.items() if n != consumer}))
    failed = javac(root / 'bad-replay', [c], packed_cp)
    assert failed.returncode != 0 and 'cannot find symbol' in failed.stderr and 'UpdatePeriodQueueResult' in failed.stderr
    succeeds(javac(root / 'old-replay', [c], raw_cp))
    assert classes(root / 'old-replay') == {consumer: old[consumer]}
    q.write_text(source)
    c.write_text(client.replace('return n;', 'return n + 1;'))
    succeeds(javac(root / 'raw-new', [q, c]))
    new = classes(root / 'raw-new')
    assert new[consumer] != old[consumer]
    succeeds(javac(root / 'new-replay', [c], raw_cp))
    assert classes(root / 'new-replay') == {consumer: new[consumer]}
    left, right = manifest(old), manifest(packed)
    proof = {'family': lambda names, owners: {n for n in names if any(
        n == owner + '.class' or n.startswith(owner + '$') for owner in owners)}}
    owners = {consumer.removesuffix('.class')}
    with contextlib.redirect_stdout(io.StringIO()):
        h['full_phase'](phase(left, right), left, right, 'local')
        h['unchanged_siblings'](proof, left, manifest(new), owners)
        for key in ('javacAll', 'packInputAll', 'packInputAfterAll', 'transformedAll', 'packOutputAll'):
            bad = copy.deepcopy(phase(left, right))
            bad[key] = {**bad[key], queue: '0' * 64}
            reject(lambda: h['full_phase'](bad, left, right, 'mutant-' + key))
        reject(lambda: h['full_phase']({**phase(left, right), 'recipe': []}, left, right, 'missing-recipe'))
        bad = {**right, typedef: left[typedef]}
        reject(lambda: h['full_phase'](phase(left, bad), left, bad, 'typedef-retained'))
        reject(lambda: h['unchanged_siblings'](proof, left, {**manifest(new), queue: '1' * 64}, owners))
        reject(lambda: h['class_archive']({'../escape.class': old[queue]}))
        reject(lambda: h['class_archive']({queue: b'not a class'}))

print('PASS_EXO_DECODER_RAW_SIBLING_LOCAL_JAVAC 2 exact positive 1 missing-typedef negative; 2 phase positives 10 gate negatives; NOT_AGP_NOT_ANDROID')
