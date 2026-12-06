"""Retire an error-suspended snapshot only on the actual explicit stop callback."""
import hashlib
from pathlib import Path

PATH = "app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java"
STAGED = "6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa"
BEFORE = "        if (isReleased() || playbackProxy == next && (next != null || !hasXraySession())) return;\n"
AFTER = """        if (isReleased()) return;
        if (playbackProxy == next && (next != null ? hasInstalledPlaybackProxy(next)
                : !hasXraySession() && xrayRestore == null)) return;
"""

def require(ok, reason):
    if not ok:
        raise RuntimeError("Xray explicit stop: " + reason)

def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

def project(text):
    require(text.count(BEFORE) == 1, "fixed stop guard anchor")
    text = text.replace(BEFORE, AFTER)
    changes = [
        ("    private XrayHttpClient playbackProxy;", "    private XrayHttpClient playbackProxy;\n    private boolean playbackProxyInstallConfirmed;"),
        ("? next != null && saved != null && saved.spec() == spec ? saved : captureXrayRestore()",
         "? saved != null && saved.spec() == spec ? saved : captureXrayRestore()"),
        ("if (next != null || hasXraySession()) callback.onXrayTransitionStarted();",
         "playbackProxyInstallConfirmed = false;\n        if (next != null || hasXraySession() || saved != null) callback.onXrayTransitionStarted();"),
        ("        if (!ownsXrayTransition(transition, expected) || resume == null || isEmpty()) return;",
         "        if (!ownsXrayTransition(transition, expected)) return;\n"
         "        if (next != null && (isEmpty() || engine instanceof ExoPlayerEngine exo && exo.proxy() == next)) playbackProxyInstallConfirmed = true;\n"
         "        if (resume == null || isEmpty()) return;"),
        ("    public synchronized OkHttpClient getPlaybackHttpClient(OkHttpClient fallback) {",
         "    public synchronized boolean hasInstalledPlaybackProxy(XrayHttpClient expected) {\n"
         "        return expected != null && !isReleased() && playbackProxyInstallConfirmed\n"
         "                && playbackProxy == expected && xrayRestore == null\n"
         "                && (isEmpty() ? !engineHasProxy() || ((ExoPlayerEngine) engine).proxy() == expected\n"
         "                    : engine instanceof ExoPlayerEngine exo && exo.proxy() == expected);\n"
         "    }\n\n"
         "    public synchronized OkHttpClient getPlaybackHttpClient(OkHttpClient fallback) {"),
    ]
    for old, new in changes:
        require(text.count(old) == 1, "fixed handoff anchor " + old)
        text = text.replace(old, new)
    return text

def method(text, signature):
    require(text.count(signature) == 1, "method identity " + signature)
    start = text.index(signature)
    # These fixed methods contain no multiline strings or braces in comments.
    first = text.index("{", start)
    depth = 0
    for end in range(first, len(text)):
        if text[end] == "{":
            depth += 1
        elif text[end] == "}":
            depth -= 1
            if depth == 0:
                return text[start:end + 1]
    raise RuntimeError("incomplete source method")

SIGNATURE = "public synchronized void setPlaybackProxy(XrayHttpClient next, boolean preservePlayback)"

def staged(src):
    path = src / PATH
    raw = path.read_bytes()
    require(path.resolve() == path and blob(raw) == STAGED, "staged PlayerManager identity")
    return raw.decode("utf-8")

def apply(src, root):
    require(src != root and root.resolve() == root, "owned host projection")
    p = root / PATH
    require(p.is_file() and p.resolve() == p, "host source path")
    raw = p.read_bytes()
    actual = raw.decode("utf-8")
    expected = staged(src)
    require(method(actual, SIGNATURE) == method(expected, SIGNATURE), "late host stop method drift")
    revised = project(actual).encode("utf-8")
    p.write_bytes(revised)
    require(p.read_bytes() == revised, "host write drift")
    print("PASS_XRAY_EXPLICIT_STOP_HOST_PROJECTION", blob(raw), blob(revised), flush=True)
