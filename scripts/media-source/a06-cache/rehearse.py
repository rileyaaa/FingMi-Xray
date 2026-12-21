"""Exact TV cache controller and EPG cache methods through normal local XML.
The Android UI, OkHttp bridge, and EPG XML mapper are doubles, not an APK test.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
EXACT = HERE.parent / "exact"
PINS = {'SettingActivity.java': '4b607e2ce15bf2f625cec974fbf00e315b68342f', 'FileUtil.java': '21acfb531429ada1dfb78b9072c12564f4427e23', 'EpgParser.java': 'be4c1537313fec76b6ea35d4094282f3787c8802', 'Download.java': '47a4e04cc48330fffad0b76ccc8c73c1c9a693f4', 'Path.java': '1abf74edb809792b1ce406dca0088181c7aaa2f5'}
RELATIVE = {
    "SettingActivity.java": "app/src/leanback/java/com/fongmi/android/tv/ui/activity/SettingActivity.java",
    "FileUtil.java": "app/src/main/java/com/fongmi/android/tv/utils/FileUtil.java",
    "EpgParser.java": "app/src/main/java/com/fongmi/android/tv/api/parser/EpgParser.java",
    "Download.java": "catvod/src/main/java/com/github/catvod/net/Download.java",
    "Path.java": "catvod/src/main/java/com/github/catvod/utils/Path.java",
}
if len(sys.argv) > 2:
    raise SystemExit("rehearse.py [exact-source-checkout]")
if len(sys.argv) == 1:
    assert json.loads((EXACT / "pins.json").read_text()) == PINS
S = {}
for name, pin in PINS.items():
    target = EXACT / name if len(sys.argv) == 1 else Path(sys.argv[1]) / RELATIVE[name]
    data = target.read_bytes()
    if hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != pin:
        raise SystemExit("WRONG_EXACT_SOURCE:" + name)
    S[name] = data.decode()

def methods(name, *signatures):
    s = S[name]
    out = []
    for sig in signatures:
        assert s.count(sig) == 1, sig
        begin = s.index(sig)
        at = s.index("{", begin)
        depth = 1
        for idx in range(at + 1, len(s)):
            depth += (s[idx] == "{") - (s[idx] == "}")
            if depth == 0:
                out.append(s[begin:idx+1])
                break
        else:
            raise ValueError(sig)
    return "\n".join(out)

def inline(name, s):
    tag = "// INSERT:" + name
    assert template.count(tag) == 1, tag
    return template.replace(tag, s)

template = (HERE / "Story.java.in").read_text()
setting = S["SettingActivity.java"]
assert "mBinding.cache.setOnClickListener(this::onCache);" in setting
assert "private long cacheSizeRevision;" in setting
assert "return Runtime.context().getCacheDir();" in S["Path.java"]
assert 'Path.epg(Crypto.md5(url) + ".xml")' in S["EpgParser.java"]
template = inline("SETTINGS", methods("SettingActivity.java","private void setCacheText()","private void onCache(View view)"))
template = inline("FILE", methods("FileUtil.java","public static void clearCache(Callback callback)","public static void getCacheSize(Callback callback)","public static String byteCountToDisplaySize(long size)"))
template = inline("IO", methods("Download.java","public static synchronized Closeable retain(File... files)","public static synchronized void clearCache(File file)"))
template = inline("PATH", methods("Path.java","public static boolean exists(File file)","public static long size(File file)"))
template = inline("EPG", methods("EpgParser.java","private static XmlData loadXml(", "private static XmlData cacheXml(", "private static void checkInterrupted()", "private static boolean isFresh(", "private static boolean isGzip(", "private static boolean isToday("))
with tempfile.TemporaryDirectory(prefix="a06-cache-fixture-", dir=HERE.parent) as tmp:
    tmp = Path(tmp)
    (tmp/"Story.java").write_text(template)
    subprocess.run(["java","--add-modules","jdk.httpserver",str(tmp/"Story.java"),str(tmp)],check=True,timeout=18)
