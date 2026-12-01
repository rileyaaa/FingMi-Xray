#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Bounded local ZIP/XML and extracted shared-host Java tests, not Android/AGP."""
from io import BytesIO
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import warnings
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / 'migration/mpv-disc-menu-state'
A = runpy.run_path(str(DIR / 'annotations.py'))
B = runpy.run_path(str(DIR / 'host-binding.py'))
NAMES = tuple(('EVENT_' + n) for n in '''TIMELINE_CHANGED MEDIA_ITEM_TRANSITION
TRACKS_CHANGED IS_LOADING_CHANGED PLAYBACK_STATE_CHANGED PLAY_WHEN_READY_CHANGED
PLAYBACK_SUPPRESSION_REASON_CHANGED IS_PLAYING_CHANGED REPEAT_MODE_CHANGED
SHUFFLE_MODE_ENABLED_CHANGED PLAYER_ERROR POSITION_DISCONTINUITY
PLAYBACK_PARAMETERS_CHANGED AVAILABLE_COMMANDS_CHANGED MEDIA_METADATA_CHANGED
PLAYLIST_METADATA_CHANGED SEEK_BACK_INCREMENT_CHANGED SEEK_FORWARD_INCREMENT_CHANGED
MAX_SEEK_TO_PREVIOUS_POSITION_CHANGED TRACK_SELECTION_PARAMETERS_CHANGED
AUDIO_ATTRIBUTES_CHANGED AUDIO_SESSION_ID VOLUME_CHANGED SKIP_SILENCE_ENABLED_CHANGED
SURFACE_SIZE_CHANGED VIDEO_SIZE_CHANGED RENDERED_FIRST_FRAME CUES METADATA
DEVICE_INFO_CHANGED DEVICE_VOLUME_CHANGED MEDIA_CHAPTERS_CHANGED
MEDIA_EDITIONS_CHANGED'''.split())


def check(ok, why):
    if not ok:
        raise AssertionError(why)


def rejected(action, label):
    try:
        action()
    except (RuntimeError, ValueError):
        return
    raise AssertionError('accepted negative control: ' + label)


def archive(rows):
    stream = BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with ZipFile(stream, 'w') as z:
            for name, data in rows:
                z.writestr(name, data)
    return stream.getvalue()


CONSUMERS = (
    'androidx.media3.common.Player.Event',
    'androidx.media3.common.Player.Events boolean contains(int) 0',
    'androidx.media3.common.Player.Events boolean containsAny(int...) 0',
    'androidx.media3.common.Player.Events int get(int)',
)


def annotations():
    check(len(NAMES) == 33, 'source Event inventory')
    value = '{' + ', '.join(A['PREFIX'] + n for n in NAMES) + '}'
    items = '\n'.join('  <item name="' + n + '">\n'
                      '    <annotation name="androidx.annotation.IntDef">\n'
                      '      <val name="value" val="' + value + '" />\n'
                      '    </annotation>\n  </item>' for n in sorted(CONSUMERS))
    old = ('<?xml version="1.0" encoding="UTF-8"?>\n<root>\n' + items +
           '\n  <item name="androidx.media3.common.Player int getPlaybackState()">\n'
           '    <annotation name="androidx.annotation.IntDef">\n'
           '      <val name="value" val="{1, 2, 3, 4}" />\n'
           '    </annotation>\n  </item>\n</root>\n').encode()
    new_value = value[:-1] + ', androidx.media3.common.Player.EVENT_DISC_MENU_STATE_CHANGED}'
    expected = old.replace(value.encode('ascii'), new_value.encode('ascii'))
    projected, consumers = A['project_xml'](old, NAMES)
    check(projected == expected and consumers == sorted(CONSUMERS)
          and expected.count(b'EVENT_DISC_MENU_STATE_CHANGED') == 4,
          'four exact Event expansions and independent byte projection')
    unrelated = ('androidx/media3/common/text/annotations.xml', b'<root />\n')
    before = archive([(A['XML'], old), unrelated])
    after = archive([(A['XML'], expected), unrelated])
    check(A['verify_nested'](before, after, NAMES) == consumers, 'positive annotation projection')
    source = ('@IntDef({' + ','.join(NAMES) + '})\n@interface Event {}').encode()
    check(A['event_values'](source) == NAMES, 'actual source-format extraction')
    cases = [
        ('stale annotation', archive([(A['XML'], old), unrelated])),
        ('lost old value', archive([(A['XML'], expected.replace(b'Player.EVENT_CUES, ', b'')), unrelated])),
        ('wrong new value', archive([(A['XML'], expected.replace(A['FIELD'].encode(), b'EVENT_OTHER')), unrelated])),
        ('reordered values', archive([(A['XML'], expected.replace(b'Player.EVENT_TIMELINE_CHANGED', b'Player.EVENT_OTHER', 1)), unrelated])),
        ('unrelated annotation', archive([(A['XML'], expected.replace(b'{1, 2, 3, 4}', b'{1, 2}')), unrelated])),
        ('removed annotation consumer', archive([(A['XML'], expected.replace(b'Events int get(int)', b'Events int other(int)')), unrelated])),
        ('changed other package', archive([(A['XML'], expected), (unrelated[0], b'<root></root>')])),
        ('deleted package', archive([(A['XML'], expected)])),
        ('extra package', archive([(A['XML'], expected), unrelated, ('x/annotations.xml', b'<root/>')])),
        ('changed lexical payload', archive([(A['XML'], expected + b' '), unrelated])),
        ('duplicate ZIP member', archive([(A['XML'], expected), (A['XML'], expected), unrelated])),
        ('path traversal', archive([(A['XML'], expected), unrelated, ('../annotations.xml', b'<root/>')])),
        ('non ZIP', b'not a ZIP'),
    ]
    for label, candidate in cases:
        rejected(lambda c=candidate: A['verify_nested'](before, c, NAMES), label)
    extra = [
        ('duplicate XML consumer', lambda: A['project_xml'](old.replace(b'</root>', items.encode() + b'</root>'), NAMES)),
        ('DTD', lambda: A['project_xml'](b'<!DOCTYPE root>' + old, NAMES)),
        ('source duplicate', lambda: A['event_values'](source + source)),
        ('source empty value', lambda: A['event_values'](source.replace(b'})', b',})'))),
        ('unobserved source cannot reach production gate', lambda: A['review'](
            ({}, {}, {'annotations.zip': A['BEFORE']}), ({}, {}, {'annotations.zip': A['AFTER']}),
            before, after, source, source)),
    ]
    for label, action in extra:
        rejected(action, label)
    print('PASS_MENU_ANNOTATION_FIXTURES 4', len(cases) + len(extra),
          'NO_ACTUAL_AGP_AAR', flush=True)


HARNESS_PREFIX = r'''
import androidx.media3.common.DiscMenuState;
public class PlaybackActivity {
    @interface NonNull {}
    interface Player {
        interface Listener { void onDiscMenuStateChanged(DiscMenuState state); }
        void addListener(Listener listener);
        void removeListener(Listener listener);
        DiscMenuState getDiscMenuState();
    }
    static final class FakePlayer implements Player {
        Listener listener;
        DiscMenuState state = DiscMenuState.EMPTY;
        int reads, adds, removes;
        Runnable onAdd, onRemove, onRead;
        public void addListener(Listener value) {
            listener = value; adds++; if (onAdd != null) onAdd.run();
        }
        public void removeListener(Listener value) {
            removes++; if (listener == value) listener = null;
            if (onRemove != null) onRemove.run();
        }
        public DiscMenuState getDiscMenuState() {
            reads++; if (onRead != null) onRead.run(); return state;
        }
    }
    final class Manager { Player getPlayer() { return current; } }
    private Player discMenuStatePlayer;
    private Player.Listener discMenuStateListener;
    private final Manager manager = new Manager();
    Player current;
    boolean nativeCurrent = true;
    DiscMenuState displayed;
    int publications, endedUpdates;
    Runnable onPublish;
    boolean isNativePlaybackCurrent() { return nativeCurrent; }
    Manager player() { return manager; }
    void onDiscMenuStateChanged(DiscMenuState state) {
        displayed = state; publications++; if (onPublish != null) onPublish.run();
    }
    void updateNativePlaybackEnd() { endedUpdates++; }
'''
HARNESS_SUFFIX = r'''
    static int checks;
    static void ok(boolean value, String why) {
        checks++; if (!value) throw new AssertionError(why);
    }
    static void exercise() {
        PlaybackActivity h = new PlaybackActivity();
        FakePlayer a = new FakePlayer(), b = new FakePlayer();
        DiscMenuState active = new DiscMenuState(1, 2, true);
        a.state = active; h.current = a; h.bindDiscMenuState(a);
        ok(h.displayed == active && h.publications == 1, "initial state missing");
        ok(a.adds == 1 && h.endedUpdates == 1, "initial listener/end ownership");
        a.state = DiscMenuState.EMPTY; h.bindDiscMenuState(a);
        ok(a.adds == 1 && h.displayed == DiscMenuState.EMPTY, "same player rebind stale");
        ok(h.publications == 2, "same player rebind not published");
        a.listener.onDiscMenuStateChanged(active);
        ok(h.displayed == DiscMenuState.EMPTY, "event payload used instead of current state");
        Player.Listener stale = a.listener;
        h.current = b; b.state = active; h.bindDiscMenuState(b);
        int reads = a.reads, calls = h.publications;
        stale.onDiscMenuStateChanged(active);
        ok(a.reads == reads && h.publications == calls, "stale player was read/published");
        ok(a.removes == 1 && b.adds == 1, "switch listener lifetime");
        Player.Listener detached = b.listener;
        b.onRemove = () -> detached.onDiscMenuStateChanged(active);
        h.unbindDiscMenuState();
        ok(h.publications == calls && h.discMenuStateListener == null,
           "remove reentrancy retained ownership");
        b.onRemove = null; h.bindDiscMenuState(b);
        ok(h.displayed == active && b.adds == 2, "resume state missing");
        h.nativeCurrent = false; calls = h.publications; reads = b.reads;
        b.listener.onDiscMenuStateChanged(active);
        ok(calls == h.publications && reads == b.reads, "stopped host consumed event");
        h.nativeCurrent = true; h.current = null; h.bindDiscMenuState(null);
        ok(h.discMenuStateListener == null, "null source retained listener");
        h.current = a; a.onAdd = h::unbindDiscMenuState; reads = a.reads;
        h.bindDiscMenuState(a);
        ok(a.reads == reads && h.discMenuStateListener == null,
           "registration reentrancy read detached player");
        a.onAdd = null; h.current = a; calls = h.publications;
        a.onRead = () -> h.current = b;
        h.bindDiscMenuState(a);
        ok(h.publications == calls, "getter reentrancy published old owner");
        a.onRead = null; h.unbindDiscMenuState(); h.current = a;
        h.onPublish = h::unbindDiscMenuState; int ended = h.endedUpdates;
        h.bindDiscMenuState(a);
        ok(h.endedUpdates == ended, "publication reentrancy updated old owner end");
        h.onPublish = null; h.current = a; h.bindDiscMenuState(a);
        h.current = b; h.bindDiscMenuState(a);
        ok(h.discMenuStateListener == null, "stale same-player call kept listener");
    }
    public static void main(String[] args) {
        exercise(); exercise();
        System.out.println("PASS_EXTRACTED_SHARED_HOST_BINDING " + checks + " JVM_FIXTURE_NOT_ANDROID");
    }
}
'''


def host_binding():
    row = (DIR / 'host-row.json').read_bytes()
    check(A['blob'](row) == 'df60a1fcfc6e54f4ead900473f7301377cb01a9a', 'host row identity')
    edits = json.loads(row)['edits']
    fragments = [new for old, new in edits if old.startswith('    private static void bindPlayerOutput')]
    check(len(fragments) == 1, 'actual host binding projection')
    old = fragments[0].split('    private static void bindPlayerOutput', 1)[0].encode()
    new = B['transform'](old)
    java, javac = shutil.which('java'), shutil.which('javac')
    check(java is not None and javac is not None, 'JDK required; do not count missing execution')
    cases = [('baseline', new, None), ('original', old, 'initial state missing'),
             ('no-initial-sync', new.replace(
                 b'        // Listener registration does not publish the current state.\n'
                 b'        refreshDiscMenuState(source, listener);', b''), 'initial state missing'),
             ('no-rebind-sync', new.replace(
                 b'            refreshDiscMenuState(source, discMenuStateListener);', b''),
                 'same player rebind stale'),
             ('no-post-read-owner', new.replace(
                 b'        DiscMenuState current = source.getDiscMenuState();\n'
                 b'        if (!ownsDiscMenuState(source, expected)) return;',
                 b'        DiscMenuState current = source.getDiscMenuState();'),
                 'getter reentrancy published old owner')]
    state = (DIR / 'DiscMenuState.java').read_bytes()
    check(A['blob'](state) == '64693c93c048983b9c7fde2b5936756286a49bba', 'real state source')
    with tempfile.TemporaryDirectory(prefix='fingmi-menu-binding-') as temp:
        root = Path(temp)
        (root / 'DiscMenuState.java').write_bytes(state)
        for name, body, failure in cases:
            output = root / name
            output.mkdir()
            code = HARNESS_PREFIX + body.decode() + HARNESS_SUFFIX
            (root / 'PlaybackActivity.java').write_text(code, encoding='utf-8')
            result = subprocess.run([javac, '--release', '8', '-Xlint:all,-options', '-Werror',
                '-d', str(output), str(root / 'DiscMenuState.java'), str(root / 'PlaybackActivity.java')],
                capture_output=True, text=True, timeout=30)
            check(result.returncode == 0, 'Javac ' + name + ': ' + result.stderr)
            result = subprocess.run([java, '-cp', str(output), 'PlaybackActivity'],
                                    capture_output=True, text=True, timeout=15)
            if failure:
                check(result.returncode == 1 and ('AssertionError: ' + failure) in result.stderr,
                      'host negative control ' + name + ': ' + result.stderr)
                print('PASS_SHARED_HOST_REJECTED', name, flush=True)
            else:
                check(result.returncode == 0, result.stderr)
                print(result.stdout.strip(), flush=True)
    rejected(lambda: B['transform'](new), 'host double apply')
    rejected(lambda: B['transform'](old + old), 'host duplicate anchor')
    print('PASS_SHARED_HOST_SOURCE_ANCHOR_NEGATIVES 2', flush=True)


if __name__ == '__main__':
    annotations()
    host_binding()
