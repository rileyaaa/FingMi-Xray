"""Remove only the unavailable full-disc host UI; library/native gates remain mandatory."""
import hashlib
import json
import re

BASE = "app/src/main/java/com/fongmi/android/tv/"
ROWS = {
    BASE + "player/engine/PlayerEngine.java": {"4d0581da14726594f1687ddb089068d48b4901ad"},
    BASE + "player/PlayerManager.java": {"2ba9aec7fa88ce9bdc7368105e036229d34c92a7", "da4215e39d80554ac8fa836f92beaea1cd740d73"},
    BASE + "player/mpv/MpvPlayerEngine.java": {"26037db80a4dd6596710c77fb2e165c4134cee48"},
    BASE + "ui/activity/PlaybackActivity.java": {"d6dad3fed2b3e5623e0d4aab3051a4a45ff399da"},
    "app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java": {"66b48af56219dbf8d1ace9eed7e765afe29f15ba"},
    "app/src/mobile/java/com/fongmi/android/tv/ui/activity/VideoActivity.java": {"6671a2b14ad8c4bc7efa2fe907c8b7ef77b2e526"},
}

def require(ok, message):
    if not ok:
        raise RuntimeError("ordinary disc host: " + message)

def blob(raw):
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()

def transform(path, text, motion=None):
    def edit(old, new="", count=1):
        nonlocal text
        require(old and text.count(old) == count, path + " anchor " + old[:80])
        text = text.replace(old, new)
    def cut(first, next_anchor):
        start = text.index(first)
        end = text.index(next_anchor, start + len(first))
        edit(text[start:end])
    if path.endswith("/PlayerEngine.java"):
        edit("import androidx.media3.common.DiscMenuController;\n")
        edit("    @Nullable\n    default DiscMenuController getDiscMenuController() {\n        return null;\n    }\n\n")
    elif path.endswith("/PlayerManager.java"):
        edit("import androidx.media3.common.DiscMenuController;\nimport androidx.media3.common.DiscMenuState;\n")
        edit("    @Nullable\n    public DiscMenuController getDiscMenuController() {\n        return engine != null ? engine.getDiscMenuController() : null;\n    }\n\n    public boolean isDiscMenuAvailable() {\n        return !isEmpty() && player.getDiscMenuState().availability == DiscMenuState.AVAILABILITY_AVAILABLE;\n    }\n\n")
        edit(" && !player.getDiscMenuState().navigationPlaybackOngoing")
        edit("        @Override\n        public void onDiscMenuStateChanged(@NonNull DiscMenuState state) {\n            if (state.phase == DiscMenuState.PHASE_OPENING) {\n                App.removeCallbacks(runnable);\n                clearPreload();\n            }\n        }\n\n")
    elif path.endswith("/MpvPlayerEngine.java"):
        # Replay the independently reviewed, unrelated Motion host change only
        # after the earlier exact private-media projection has completed.
        if motion:
            for old, new in motion["edits"]:
                edit(old, new)
        edit("import androidx.media3.common.DiscMenuController;\n")
        edit("    @Override\n    public DiscMenuController getDiscMenuController() {\n        return player;\n    }\n\n")
    elif path.endswith("/PlaybackActivity.java"):
        edit("import androidx.media3.common.DiscMenuController;\nimport androidx.media3.common.DiscMenuState;\n")
        edit("    private final SparseBooleanArray discMenuHeldKeys = new SparseBooleanArray();\n")
        cut("    @Nullable\n    private DiscMenuController discMenu() {", "    public List<Danmaku> getDanmakuItems() {")
        edit("    @Override\n    public void onDiscMenuStateChanged(@NonNull DiscMenuState state) {\n        if (!isNativePlaybackCurrent()) return;\n        updateKeepScreenOn(player().getPlayer().isPlaying());\n        if (isBuffering()) onStateChanged(Player.STATE_BUFFERING);\n    }\n\n")
        # Fixed input hash protects the surrounding original ownership/recovery code.
        removed = [l for l in text.splitlines(keepends=True) if re.fullmatch(r"\s*(?:discMenuHeldKeys\.clear\(\);|(?:getPlayerView\(\)|playerView)\.setDiscMenuController\(.*\);|onDiscMenuStateChanged\(current\.getDiscMenuState\(\)\);)\s*", l)]
        require(len(removed) == 13, "shared menu statement inventory")
        # Compare full physical lines: a shorter indentation is a substring of a deeper one.
        text = ''.join(line for line in text.splitlines(keepends=True) if line not in set(removed))
        edit("            if (current.getPlaybackState() == Player.STATE_ENDED && isIsoPlaybackOngoing()) current.setPlayWhenReady(true);\n            else player().play();", "            player().play();")
        edit(" || (player.getPlaybackState() == Player.STATE_ENDED && isIsoPlaybackOngoing())")
        edit(", Player.EVENT_DISC_MENU_STATE_CHANGED")
        edit(" && !current.getDiscMenuState().navigationPlaybackOngoing")
        edit("boolean keepScreenOn = isPlaying || isDiscMenuActive();", "boolean keepScreenOn = isPlaying;")
    else:
        mobile = "/mobile/" in path
        edit("import androidx.media3.common.DiscMenuState;\n")
        edit("        mBinding.control.action.discMenu.setOnClickListener(this::onDiscMenu);\n        mBinding.control.action.discMenu.setOnLongClickListener(this::onDiscMenuLong);", "        mBinding.control.action.discMenu.setVisibility(View.GONE);")
        edit(" && !isIsoNavigationPlayback()")
        edit("    @Override\n    public boolean isIsoNavigationPlayback() {\n        return super.isIsoNavigationPlayback();\n    }\n\n")
        edit("    private void onDiscMenu(View view) {\n        openDiscMenu();\n        hideControl();\n    }\n\n    private boolean onDiscMenuLong(View view) {\n        if (openDiscPopupMenu()) hideControl();\n        return true;\n    }\n\n")
        cut("    @Override\n    public void onDiscMenuStateChanged(@NonNull DiscMenuState state) {", "    @Override\n")
        edit("        updateDiscMenuVisibility();\n")
        edit("                if (isDiscMenuTransition()) hideProgress();\n                else showProgress();", "                showProgress();")
        edit("        return player().isPlaying() || ((isDiscMenuActive() || (isEnded() && isIsoPlaybackOngoing())) && controller().getPlayWhenReady());", "        return player().isPlaying();")
        edit(" && !isDiscMenuActive() && !isIsoPlaybackOngoing()")
        edit("        if (isEnded() && isIsoPlaybackOngoing()) controller().setPlayWhenReady(true);\n        else controller().play();", "        controller().play();")
        edit("        } else if (handleDiscMenuBack()) {\n            return;\n")
        if mobile:
            edit("dispatchDiscMenuTouch(event) || mInput.onTouchEvent(event)", "mInput.onTouchEvent(event)")
            edit("        if (isDiscMenuActive()) updatePlayControl(isPlayingForControls());\n")
            edit("    @Override\n    protected void onDiscMenuLongPress() {\n        showControl();\n    }\n\n")
            edit("    @Override\n    public boolean dispatchKeyEvent(KeyEvent event) {\n        if (dispatchDiscMenuKey(event)) {\n            hideControl();\n            return true;\n        }\n        return super.dispatchKeyEvent(event);\n    }\n\n")
            edit("boolean playingForControls = isPlaying || (!isWebPlaybackActive() && (isDiscMenuActive() || (isEnded() && isIsoPlaybackOngoing())) && controller().getPlayWhenReady());", "boolean playingForControls = isPlaying;")
            edit("        if (isDiscMenuActive() || (isEnded() && isIsoPlaybackOngoing())) updatePlayControl(isPlayingForControls());\n", count=2)
            edit(" || isDiscMenuActive()")
        else:
            edit("                if (isDiscMenuActive()) hideInfo();\n")
            edit("        if (isDiscMenuActive()) {\n            hideInfo();\n        } else if (isPlaying) {", "        if (isPlaying) {")
            edit("        boolean discMenuShortcut = keyCode == KeyEvent.KEYCODE_MEDIA_TOP_MENU || keyCode == KeyEvent.KEYCODE_TV_CONTENTS_MENU;\n        boolean discMenuNavigation = keyCode != KeyEvent.KEYCODE_MENU && isFullscreen() && isGone(mBinding.control.getRoot());\n        if ((discMenuShortcut || discMenuNavigation) && dispatchDiscMenuKey(event)) {\n            mInput.cancelSeek();\n            hideControl();\n            return true;\n        }\n")
    require(not re.search(r"DiscMenuController|DiscMenuState|isDiscMenuActive|isDiscMenuTransition|isIsoPlaybackOngoing|dispatchDiscMenu|handleDiscMenuBack|openDiscMenu|openDiscPopupMenu|EVENT_DISC_MENU_STATE_CHANGED", text), "residual menu dependency " + path)
    return text

def apply(src, root, motion_ready):
    motion_path = src / "migration/mpv-motion-control/host-row.json"
    require(blob(motion_path.read_bytes()) == "60e0487650176fff2728a1e5abfe6672028bb36b", "Motion row identity")
    motion = json.loads(motion_path.read_bytes()) if motion_ready else None
    changes = {}
    for path, accepted in ROWS.items():
        p = root / path
        require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) in accepted, "fixed host input " + path)
        before = p.read_bytes()
        after = transform(path, before.decode("utf-8"), motion).encode("utf-8")
        changes[p] = after
        print("ORDINARY_DISC_HOST_SOURCE", path, blob(before), blob(after), flush=True)
    for p, after in changes.items():
        p.write_bytes(after)
        require(p.read_bytes() == after, "host write drift")
    print("PASS_ORDINARY_DISC_HOST_PROJECTION", len(changes), "NO_ANDROID_PLAYBACK_PROOF", flush=True)

    return {p.relative_to(root).as_posix(): blob(after) for p, after in changes.items()}
