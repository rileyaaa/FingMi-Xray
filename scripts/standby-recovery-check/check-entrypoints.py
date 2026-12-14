# SPDX-License-Identifier: GPL-3.0-only
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

root = Path(sys.argv[1])
app = root / "app/src"
tvs = app / "leanback/java/com/fongmi/android/tv/ui/activity"
main = app / "main/java/com/fongmi/android/tv"
for cls, controller in (("Live", "mLive"), ("Video", "mVod")):
    activity = (tvs / (cls + "Activity.java")).read_text()
    assert f"{controller}.onPlaybackServiceReady();\n        TvNetworkRecovery.ownerReady(this);" in activity
    assert "isBindingOwner()" in activity and "TvNetworkRecovery.paused(this)" in activity
home = (tvs / "HomeActivity.java").read_text()
assert "onConfigReady();\n                TvNetworkRecovery.ownerReady(HomeActivity.this);" in home
assert "!getHome().isEmpty()" in home and "TvNetworkRecovery.paused(this)" in home
base = (main / "api/config/BaseConfig.java").read_text().split("private void completeLoad", 1)[1].split("protected boolean", 1)[0]
assert base.index("App.post(() -> {") < base.index("if (taskId.get() != id) return;") < base.index("callback.success()")
playback = (main / "ui/activity/PlaybackActivity.java").read_text().split("private void activateService()", 1)[1].split("private void attachPlayerView()", 1)[0]
assert playback.index("claimBinding()") < playback.index("initService()") < playback.index("onServiceConnected()")
# The fork has its own TV launcher name. A default-only override would still
# show the upstream name whenever a localized main resource wins selection.
android = "{http://schemas.android.com/apk/res/android}"
main_app = ET.parse(app / "main/AndroidManifest.xml").find("application")
tv_app = ET.parse(app / "leanback/AndroidManifest.xml").find("application")
launcher, = [item for item in tv_app.findall("activity")
             if any(c.get(android + "name") == "android.intent.category.LEANBACK_LAUNCHER"
                    for c in item.findall("intent-filter/category"))]
label = launcher.get(android + "label", tv_app.get(android + "label", main_app.get(android + "label")))
assert label == "@string/app_name"
qualifiers = {"values", "values-zh-rCN", "values-zh-rTW"}
for path in (app / "main/res").glob("values*/*.xml"):
    if ET.parse(path).find("string[@name='app_name']") is not None:
        qualifiers.add(path.parent.name)
for qualifier in sorted(qualifiers):
    values = [node.text for path in (app / "leanback/res" / qualifier).glob("*.xml")
              for node in ET.parse(path).findall("string[@name='app_name']")]
    assert values == ["FongMi-Xray"], f"wrong or missing Leanback label: {qualifier}"
print("TV_LAUNCHER_LABEL_PASS", len(qualifiers), "source qualifiers; installed launcher NOT_RUN")

xml_names = []
for path in subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"]).decode().split("\0"):
    if not path.endswith("/AndroidManifest.xml"):
        continue
    name_key = "{http://schemas.android.com/apk/res/android}name"
    xml_names.extend(node.get(name_key, "") for node in ET.parse(root / path).iter())
assert not [n for n in xml_names if any(x in n.casefold() for x in ("boot_completed", "bootreceiver", "quickboot"))]
assert "android.permission.ACCESS_NETWORK_STATE" in xml_names
print("STANDBY_SOURCE_BOUNDARY_PASS active-owned Home/Live/Video entry, boot receiver/permission absent; installed manifest NOT_RUN")
