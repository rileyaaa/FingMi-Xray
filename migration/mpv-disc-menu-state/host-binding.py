#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Synchronize shared PlaybackActivity menu state on binding and rebinding."""
import hashlib

HOST = 'app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java'
BASE = '6aaa2cbbd4ebc0a98857c6c1d527b718e07d51e8'


def require(ok, why):
    if not ok:
        raise RuntimeError('disc menu host binding: ' + why)


def transform(raw):
    edits = (
        (b'        if (discMenuStatePlayer == source && discMenuStateListener != null && isNativePlaybackCurrent()) return;',
         b'        if (discMenuStatePlayer == source && discMenuStateListener != null\n'
         b'                && isNativePlaybackCurrent() && player().getPlayer() == source) {\n'
         b'            refreshDiscMenuState(source, discMenuStateListener);\n'
         b'            return;\n'
         b'        }'),
        (b'        if (!isNativePlaybackCurrent() || player().getPlayer() != source) return;',
         b'        if (source == null || !isNativePlaybackCurrent() || player().getPlayer() != source) return;'),
        (b'                if (discMenuStateListener != this || discMenuStatePlayer != source\n'
         b'                        || !isNativePlaybackCurrent() || player().getPlayer() != source) return;\n'
         b'                PlaybackActivity.this.onDiscMenuStateChanged(source.getDiscMenuState());\n'
         b'                updateNativePlaybackEnd();',
         b'                refreshDiscMenuState(source, this);'),
        (b'        source.addListener(listener);\n    }\n\n    private void unbindDiscMenuState() {',
         b'        source.addListener(listener);\n'
         b'        // Listener registration does not publish the current state.\n'
         b'        refreshDiscMenuState(source, listener);\n'
         b'    }\n\n'
         b'    private boolean ownsDiscMenuState(Player source, Player.Listener expected) {\n'
         b'        return source != null && expected != null && discMenuStatePlayer == source\n'
         b'                && discMenuStateListener == expected && isNativePlaybackCurrent()\n'
         b'                && player().getPlayer() == source;\n'
         b'    }\n\n'
         b'    private void refreshDiscMenuState(Player source, Player.Listener expected) {\n'
         b'        if (!ownsDiscMenuState(source, expected)) return;\n'
         b'        DiscMenuState current = source.getDiscMenuState();\n'
         b'        if (!ownsDiscMenuState(source, expected)) return;\n'
         b'        onDiscMenuStateChanged(current);\n'
         b'        if (ownsDiscMenuState(source, expected)) updateNativePlaybackEnd();\n'
         b'    }\n\n'
         b'    private void unbindDiscMenuState() {'),
    )
    for old, new in edits:
        require(raw.count(old) == 1, 'unique fixed source anchor')
        raw = raw.replace(old, new, 1)
    return raw


def apply(root):
    path = root / HOST
    require(path.is_file() and not path.is_symlink() and path.resolve() == path, 'host path')
    raw = path.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == BASE,
            'reviewed host projection identity')
    updated = transform(raw)
    path.write_bytes(updated)
    require(path.read_bytes() == updated, 'host write/readback')
    print('DISC_MENU_SHARED_HOST_BINDING_SYNCHRONIZED',
          'LEANBACK_MOBILE_SHARED_SOURCE_NOT_DEVICE_PROOF', flush=True)
