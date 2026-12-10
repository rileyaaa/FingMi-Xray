#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import sys

main = Path(sys.argv[1]) / "app/src/main/java/com/fongmi/android/tv"
ui = (main / "ui/dialog/SubtitleOffsetPanel.java").read_text()
manager = (main / "player/PlayerManager.java").read_text()
util = (main / "utils/Util.java").read_text()
assert 'return "leanback".equals(BuildConfig.FLAVOR);' in util
reset = ui[ui.index("    void reset()"):ui.index("    void resetAll()")]
assert "SubtitleResetScope tvScope = Util.isLeanback()\n" in reset
assert "? new SubtitleResetScope(source, media, player.getPlaybackId(), player.getPlaybackAttempt(), player.getSubtitleSelectionRevision())" in reset
assert reset.index("resetDialog != dialog") < reset.index("tvScope.take(") < reset.index("resetTrackOffsets(which")
assert "player.isEmpty() ||" in reset and "if (tvScope != null) tvScope.close();" in reset
assert "selection.equals(player.getSubtitleSelectionState())" in reset
start = manager[manager.index("    private void beginPlaybackAttempt("):manager.index("    private void logPlaybackAttempt(")]
assert "playbackAttempt++;" in start and "playbackId = UUID.randomUUID().toString();" in start
assert manager.index("beginPlaybackAttempt(newMedia);", manager.index("private void prepareMediaStart")) < manager.index("engine.prepareForNewMedia();", manager.index("private void prepareMediaStart"))
assert "subtitleSelectionRevision++;" in manager[manager.index("private void invalidateSubtitleTranslationSelection()"):]
print("SUBTITLE_RESET_SOURCE_PASS exact Leanback callback and existing attempt/selection clocks")
