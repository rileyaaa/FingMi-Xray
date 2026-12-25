"""Normal CastActivity remote/control ownership, exact product methods + inert framework/player doubles. No device or network."""
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TV = "app/src/leanback/java/com/fongmi/android/tv/"
COMMON = "app/src/main/java/com/fongmi/android/tv/"
CAST = TV + "ui/activity/CastActivity.java"
OLD = "eac8c064da62c10266467df13b1596e60c612a19"
INPUTS = {
    "BASE_INPUT": (COMMON + "ui/custom/BaseInput.java", "BaseInput", "abstract", "285e098089fecf68d3209687c9659699c26737d7"),
    "SEEK_INPUT": (TV + "ui/custom/SeekInput.java", "SeekInput", "abstract", "aef44f62bb3e33af427d31442b1dd65ca1440167"),
    "VOD_INPUT": (TV + "ui/custom/VodInput.java", "VodInput", "final", "30a1616e6f9b47c6de213ce008bfb6fe3c6493f2"),
}
KEYS = COMMON + "utils/KeyUtil.java"
KEY_PIN = "19674aa57e6acc58d93f6486b7a4c69661b2a08b"
CAST_METHODS = [
    "private void cancelCastControls()", "public void onWindowFocusChanged(boolean hasFocus)",
    "public void onServiceDisconnected(ComponentName name)", "protected void onPlaybackBindingReplaced()",
    "protected void onPause()", "protected void onStop()", "protected void onBackInvoked()",
    "public boolean dispatchKeyEvent(KeyEvent event)", "private boolean ownsCastPlayback()",
    "public boolean canSeek()", "public void onSeeking(long time)", "public void onSeekEnd(long time)", "public void onSeekCancel()",
    "private void onScale()", "private void onSpeed()", "private void onPlayer()", "private void onDecoder()", "private void onTrack(View view)",
    "private void onToggle()", "private void showControl()", "private void hideControl()", "private void hideCenter()", "private void hideInfo()",
    "public void onKeyUp()", "public void onKeyDown()", "public void onKeyCenter()", "private void onPaused()", "private void onPlay()",
    "public void onSingleTap()", "public void onDoubleTap()", "public boolean onSpeedPressStart()", "public void onSpeedPressEnd()",
    "private void setR1Callback()",
]


def read(root, path, pin=None):
    raw = (root / path).read_bytes()
    if pin:
        assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False).hexdigest() == pin
    return raw.decode("utf-8")


def method(source, signature):
    anchor = "\n    " + signature + " {"
    assert source.count(anchor) == 1, signature
    start = source.index(anchor) + 5
    end = source.index("{", start)
    depth = 1
    while depth:
        end += 1
        depth += (source[end] == "{") - (source[end] == "}")
    return source[start:end + 1]


def project(root, baseline):
    prefix = (HERE / "remote-owner/Harness.java.in").read_text().split("@@LIVE_INPUT@@", 1)[0]
    prefix = prefix.replace("public class NormalRemoteOwner", "public class CastRemoteOwner", 1)
    prefix = prefix.replace("INTERVAL_SEEK=10_000;", "INTERVAL_SEEK=10_000,INTERVAL_HIDE=5000;")
    fixture = prefix + "@@VOD_INPUT@@\n" + (HERE / "cast-remote-owner/CastRemote.java.in").read_text()
    for tag, (rel, name, qualifier, pin) in INPUTS.items():
        raw = read(root, rel, pin)
        anchor = "public " + qualifier + " class " + name
        fixture = fixture.replace("@@" + tag + "@@", raw[raw.index(anchor):].replace(
            anchor, "static " + qualifier + " class " + name, 1))
    keys = read(root, KEYS, KEY_PIN)
    fixture = fixture.replace("@@KEY_UTIL@@", "\n".join(method(keys, "public static boolean " + key + "(KeyEvent event)")
        for key in ("isActionDown", "isActionUp", "isEnterKey", "isUpKey", "isDownKey", "isLeftKey", "isRightKey", "isMenuKey")))
    cast = read(root, CAST, OLD if baseline else None)
    fixture = fixture.replace("@@CAST_METHODS@@", "\n".join(method(cast, signature) for signature in CAST_METHODS))
    assert "@@" not in fixture
    return fixture


if __name__ == "__main__":
    baseline = len(sys.argv) == 3 and sys.argv[1] == "baseline"
    assert baseline or len(sys.argv) == 1
    root = Path(sys.argv[2]) if baseline else ROOT
    with TemporaryDirectory(prefix="tv593-cast-remote-") as scratch:
        file = Path(scratch) / "CastRemoteOwner.java"
        file.write_text(project(root, baseline))
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                        "-Xlint:-options", "-d", scratch, str(file)], check=True, timeout=30)
        assert int.from_bytes((Path(scratch) / "CastRemoteOwner.class").read_bytes()[6:8], "big") == 61
        result = subprocess.run(["java", "-cp", scratch, "CastRemoteOwner"], capture_output=True, text=True, timeout=10)
        print(result.stdout, end="")
        if result.stderr:
            print(result.stderr)
            raise SystemExit(5)
        raise SystemExit(result.returncode)
