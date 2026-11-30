#!/usr/bin/env python3
"""Synthetic JDK-only reproduction of anonymous constructor debug-name drift."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

PARENT = '''package p;
abstract class ForwardingTimeline {
    protected final Object timeline;
    ForwardingTimeline(Object timeline) { this.timeline = timeline; }
    public Object window() { return timeline; }
}
'''
OLD = '''package p;
final class ContentTypeResolvingMediaSource {
    private final Object item = new Object();
    ForwardingTimeline onChildSourceInfoRefreshed(Object timeline, Object childItem) {
        return new ForwardingTimeline(timeline) {
            @Override public Object window() {
                Object result = super.window();
                if (timeline.equals(childItem)) result = item;
                return result;
            }
        };
    }
}
'''
NEW = '''package p;
final class ContentTypeResolvingMediaSource {
    private final Object item = new Object();
    ForwardingTimeline onChildSourceInfoRefreshed(Object timeline, Object childItem) {
        return new ItemIdentityTimeline(timeline, childItem);
    }
    private final class ItemIdentityTimeline extends ForwardingTimeline {
        private final Object childItem;
        ItemIdentityTimeline(Object timeline, Object childItem) {
            super(timeline);
            this.childItem = childItem;
        }
        @Override public Object window() {
            Object result = super.window();
            if (timeline.equals(childItem)) result = item;
            return result;
        }
    }
}
'''


def run(*args):
    return subprocess.check_output(list(map(str, args)), stderr=subprocess.STDOUT,
                                   text=True, timeout=30)


def compile(out, *sources, cp=None):
    out.mkdir()
    args = ['javac', '-source', '8', '-target', '8', '-Xlint:-options', '-g', '-proc:none', '-d', out]
    if cp is not None:
        args += ['-classpath', cp, '-sourcepath', '', '-implicit:none']
    run(*args, *sources)
    return {p.name: p.read_bytes() for p in (out / 'p').glob('*.class')}


def sha(data):
    return hashlib.sha256(data).hexdigest()


with tempfile.TemporaryDirectory(prefix='timeline-compiler-') as tmp:
    root = Path(tmp)
    parent = root / 'ForwardingTimeline.java'
    source = root / 'ContentTypeResolvingMediaSource.java'
    parent.write_text(PARENT, encoding='utf-8')
    source.write_text(OLD, encoding='utf-8')
    base = compile(root / 'base', parent)
    old_joint = compile(root / 'old-joint', parent, source)
    old_split = compile(root / 'old-split', source, cp=root / 'base')
    assert old_joint.pop('ForwardingTimeline.class') == base['ForwardingTimeline.class']
    anon = 'ContentTypeResolvingMediaSource$1.class'
    assert old_joint.keys() == old_split.keys()
    assert {n for n in old_joint if old_joint[n] != old_split[n]} == {anon}
    assert len(old_split[anon]) - len(old_joint[anon]) == 7
    disasm = []
    for stage, parameter in (('old-split', 'arg0'), ('old-joint', 'timeline')):
        p = root / stage / 'p' / anon
        detail = run('javap', '-p', '-v', p)
        assert re.search(r'(?m)^\s+\d+\s+\d+\s+2\s+' + parameter + r'\s+Ljava/lang/Object;\s*$', detail)
        disasm.append(run('javap', '-p', '-c', '-s', p))
        print('LOCAL_ANONYMOUS', stage, p.stat().st_size, sha(p.read_bytes()), parameter)
    assert disasm[0] == disasm[1]
    source.write_text(NEW, encoding='utf-8')
    new_joint = compile(root / 'new-joint', parent, source)
    new_split = compile(root / 'new-split', source, cp=root / 'base')
    assert new_joint.pop('ForwardingTimeline.class') == base['ForwardingTimeline.class']
    assert new_joint == new_split
    assert set(new_split) == {'ContentTypeResolvingMediaSource.class',
                              'ContentTypeResolvingMediaSource$ItemIdentityTimeline.class'}
    for name, raw in sorted(new_split.items()):
        print('LOCAL_NAMED', name, len(raw), sha(raw))
    print('PASS_LOCAL_TIMELINE_SOURCE_BINARY_REPLAY 1 negative old 2 exact named classes NOT_ANDROID_OR_AGP')
