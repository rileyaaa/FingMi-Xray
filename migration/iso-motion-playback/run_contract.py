#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Source-level JVM checks. Timeline boundary is a fixture, never Android evidence."""
import hashlib
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

BASE = Path(__file__).resolve().parent
FILES = {
    'IsoEditionOwnership.java': '215f3661867716648b02c14fb3c0d55ccf3d9b3c',
    'IsoEditionTimeline.java': '33660b05f51c890caac95e0d837e0241465074b0',
    'MotionStartupOptions.java': '827a3bbbec1da46b5192cee9e3067df3143205d6',
    'MotionUpdateOwner.java': '7ac1ee3b3089be8008b8468ca72cf1972a7c0523',
    'IsoEditionOwnershipContract.java': 'be20aca3378e84e1d1233c76beb0e5f1d756e1ee',
    'MotionStartupOptionsContract.java': 'b258e9c2da3193ba6814a854e440bf9ea1dc5a50',
    'MotionUpdateOwnerContract.java': '4fad0ae785055aff61e19dde60d680d264b9fa12',
    'MotionSettingOperation.java': '54f72004792d6fabe717d60b1f3df6eedb893c4f',
    'MotionSettingOperationContract.java': '78a9ba45601ad0d8a5a8f27c4288a12bbb0ef8ad',
}
FIXTURES = {
    'C.java': '''package androidx.media3.common;
public final class C { public static final int INDEX_UNSET=-1; }
''',
    'Timeline.java': '''package androidx.media3.common;
public abstract class Timeline {
  public static final class Period { public Object uid; public long durationUs; }
  public abstract int getIndexOfPeriod(Object uid);
  public abstract Object getUidOfPeriod(int index);
  public abstract Period getPeriod(int index,Period p,boolean setIds);
}
''',
    'ForwardingTimeline.java': '''package androidx.media3.exoplayer.source;
import androidx.media3.common.Timeline;
public abstract class ForwardingTimeline extends Timeline {
  protected final Timeline timeline;
  public ForwardingTimeline(Timeline timeline){this.timeline=timeline;}
  @Override public int getIndexOfPeriod(Object uid){return timeline.getIndexOfPeriod(uid);}
  @Override public Object getUidOfPeriod(int index){return timeline.getUidOfPeriod(index);}
  @Override public Period getPeriod(int index,Period p,boolean setIds){return timeline.getPeriod(index,p,setIds);}
}
''',
}
TESTS = (
    ('androidx.media3.exoplayer.source.iso.IsoEditionOwnershipContract', 'PASS_ISO_EDITION_OWNER 21 NOT_ANDROID_OR_DISC_VM'),
    ('com.fongmi.android.tv.player.mpv.MotionStartupOptionsContract', 'PASS_MOTION_STARTUP_OPTIONS 32 NOT_NATIVE_RENDERER'),
    ('com.fongmi.android.tv.ui.dialog.MotionUpdateOwnerContract', 'PASS_MOTION_UPDATE_OWNER 12 NOT_ANDROID_PLAYBACK'),
    ('com.fongmi.android.tv.setting.MotionSettingOperationContract', 'PASS_MOTION_SETTING_OPERATION 11 NOT_ANDROID_PLAYBACK'),
)
MUTANTS = (
    ('uid-collision', 'IsoEditionOwnership.java', 'child == that.child && uid.equals(that.uid)', 'uid.equals(that.uid)', 0, 'different editions equal raw UID'),
    ('stale-preparation', 'IsoEditionOwnership.java', 'return current == child ? current : null;', 'return current;', 0, 'old preparation UID rejected'),
    ('period-equality', 'IsoEditionOwnership.java', 'new IdentityHashMap<>()', 'new HashMap<>()', 0, 'period owner'),
    ('wrong-timeline', 'IsoEditionOwnership.java', 'uid instanceof Uid && ((Uid) uid).child == this', 'uid instanceof Uid', 0, 'foreign timeline rejected'),
    ('disabled-overwrite', 'MotionStartupOptions.java', 'if (fps == 0) return;', 'if (fps == 0) { write(preInit, fps); return; }', 1, 'disabled preserves preinit'),
    ('fake-refresh', 'MotionStartupOptions.java', 'writer.accept("display-fps-override", "0");', 'writer.accept("display-fps-override", Integer.toString(fps));', 1, 'do not fake display refresh'),
    ('wrong-player', 'MotionUpdateOwner.java', 'ticket.player == player && ticket.item == item', 'ticket.item == item', 2, 'wrong player rejected'),
    ('equal-item', 'MotionUpdateOwner.java', 'ticket.player == player && ticket.item == item', 'ticket.player == player && ticket.item.equals(item)', 2, 'same URI different item rejected'),
    ('late-ticket', 'MotionUpdateOwner.java', 'pending != ticket', 'pending == null', 2, 'same item playback event invalidates old receipt'),
    ('duplicate-setting-receipt', 'MotionSettingOperation.java', '    latest = null;\n    persist.run();\n    return true;', '    persist.run();\n    return true;', 3, 'duplicate persistence rejected'),
    ('stale-setting-receipt', 'MotionSettingOperation.java', 'if (operation == null || latest != operation) return false;', 'if (operation == null || latest == null) return false;', 3, 'superseded operation cannot persist'),
    ('explicit-setting-lost', 'MotionSettingOperation.java', 'synchronized void replace(Runnable persist) {\n    latest = null;', 'synchronized void replace(Runnable persist) {', 3, 'explicit setting supersedes pending playback'),
)

def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def run(base=BASE, java_home=None):
    sources = {}
    for name, oid in FILES.items():
        raw = (base / name).read_bytes()
        require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == oid, 'source drift ' + name)
        sources[name] = raw.decode('utf-8')
    if java_home is None:
        java_home = Path(shutil.which('javac')).resolve().parent.parent
    bin = Path(java_home) / 'bin'
    clean = dict(os.environ, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    with tempfile.TemporaryDirectory(prefix='iso-motion-owner-') as tmp:
        root = Path(tmp)
        for case in (None, *MUTANTS):
            folder = root / (case[0] if case else 'baseline')
            folder.mkdir()
            values = dict(sources, **FIXTURES)
            if case:
                name, path, old, new, index, failure = case
                require(values[path].count(old) == 1, 'mutant anchor ' + name)
                values[path] = values[path].replace(old, new, 1)
            for path, value in values.items():
                (folder / path).write_text(value, encoding='utf-8')
            classes = folder / 'classes'
            classes.mkdir()
            subprocess.run([bin / 'javac', '--release', '8', '-encoding', 'UTF-8', '-Xlint:all,-options', '-Werror', '-d', classes, *sorted(folder.glob('*.java'))], env=clean, check=True, timeout=40)
            if case:
                result = subprocess.run([bin / 'java', '-cp', classes, TESTS[index][0]], env=clean, text=True, capture_output=True, timeout=20)
                require(result.returncode != 0 and failure in result.stderr, 'mutant not rejected ' + name + ': ' + result.stderr)
                print('PASS_ISO_MOTION_NEGATIVE', name, failure, flush=True)
            else:
                for test, marker in TESTS:
                    result = subprocess.check_output([bin / 'java', '-cp', classes, test], env=clean, text=True, timeout=20)
                    require(result.strip() == marker, 'marker mismatch')
                    print(result.strip(), flush=True)

if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else BASE)
