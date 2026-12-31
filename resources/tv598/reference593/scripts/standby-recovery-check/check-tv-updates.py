#!/usr/bin/env python3
"""Run the Leanback Home + version routes against production Updater gates. No network/APK."""
from pathlib import Path
import re
import subprocess
import tempfile
from xml.etree import ElementTree as ET

root = Path(__file__).resolve().parents[2] / "app/src"
tv = root / "leanback"
base = "java/com/fongmi/android/tv"
main = root / "main" / base
activities = tv / base / "ui/activity"
home = (activities / "HomeActivity.java").read_text(encoding="utf-8")
settings = (activities / "SettingActivity.java").read_text(encoding="utf-8")
updater = (main / "Updater.java").read_text(encoding="utf-8")
prefs = (main / "setting/Setting.java").read_text(encoding="utf-8")
util = (main / "utils/Util.java").read_text(encoding="utf-8")


def method(source, name):
    match = re.search(r"^    (?:public|private|protected) (?:static )?\w+ " + name +
                      r"\([^\n]*\) \{.*?^    \}", source, re.M | re.S)
    if not match:
        raise ValueError("Missing production method: " + name)
    return match.group()


def statements(source, prefix):
    return "\n".join(line for line in source.splitlines() if line.strip().startswith(prefix))


# Exercise the actual call sites, not assumptions about the force flag. Keep module notifications.
home_calls = statements(method(home, "initView"), "Updater.get()")
listeners = statements(method(settings, "initEvent"), "mBinding.version.")
version_click = method(settings, "onVersion") if "void onVersion(" in settings else ""
module_gate = method(updater, "checkInstalledModules") if "void checkInstalledModules(" in updater else ""
android = "{http://schemas.android.com/apk/res/android}"
tools = "{http://schemas.android.com/tools}"
layout = ET.parse(tv / "res/layout/activity_setting.xml")
row = layout.find(f".//*[@{android}id='@+id/version']")
overlay = ET.parse(tv / "AndroidManifest.xml")
removed = any(s.get(android+"name") == ".service.UpdateService" and s.get(tools+"node") == "remove"
              for s in overlay.findall("application/service"))
controls = {
    "version label remains": "mBinding.versionText.setText(BuildConfig.VERSION_NAME)" in settings,
    "no TV version click": not listeners and "Updater.get()" not in settings,
    "no dead focus target": all(row.get(android+x) == "false" for x in ("focusable", "focusableInTouchMode")),
    "module manager remains": "ModuleActivity.start(this)" in method(settings, "initEvent"),
    "TV overlay excludes app update service": removed,
}
source = """
import java.io.File;
import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.function.Consumer;

class TvUpdates {
    static int checks, releases, modules, notices, writes, downloads, installs;
    static Boolean enabled;
    static final ArrayList<String> errors = new ArrayList<>();
    static void check(boolean ok, String label) { checks++; if (!ok) errors.add(label); }
    static class BuildConfig { static String FLAVOR = "leanback"; }
    static class Util { """ + method(util, "isLeanback") + """ }
    static class Setting { """ + method(prefs, "getUpdate") + method(prefs, "putUpdate") + """ }
    static class Prefers {
        static boolean getBoolean(String k, boolean d) { return enabled == null ? d : enabled; }
        static void put(String k, boolean v) { enabled = v; writes++; }
    }
    static class Notify { static void show(int id) { notices++; } }
    static class R { static class string { static int update_check; } }
    static class Task { static void execute(Runnable r) { r.run(); } }
    static class View {
        Consumer<View> listener;
        void setOnClickListener(Consumer<View> l) { listener = l; }
        void click() { if (listener != null) listener.accept(this); }
    }
    static class FragmentActivity {
        FragmentActivity getSupportFragmentManager() { return this; }
        Object findFragmentByTag(String tag) { return null; }
    }
    static class Tv extends FragmentActivity {
        Tv mBinding = this;
        View version = new View();
        void home() { """ + home_calls + """ }
        void settings() { """ + listeners + """ version.click(); }
        """ + version_click + """
    }
    static class Lifecycle { enum State { RESUMED } }
    static class UpdateDialog {
        static String TAG = "update";
        UpdateDialog getLifecycle() { return this; }
        UpdateDialog getCurrentState() { return this; }
        boolean isAtLeast(Lifecycle.State s) { return true; }
    }
    static class UpdateService { static void start(Object u) { downloads++; } }
    static class Updater {
        static Updater instance;
        static Updater get() { return instance; }
        WeakReference<FragmentActivity> activity;
        WeakReference<UpdateDialog> dialog = new WeakReference<>(null);
        boolean checking, downloading, paused, modulesChecked;
        Object update;
        File ready;
        void checkModules() { modules++; }
        void checkRelease() { releases++; }
        void show(FragmentActivity a) {}
        void progress(int p) {}
        void onPause(View v) {}
        void error(String msg) { throw new AssertionError(msg); }
        void install(File apk) { installs++; }
        """ + module_gate + method(updater, "start") + method(updater, "onConfirm") + method(updater, "success") + """
    }
    static Updater reset(Boolean flag) {
        releases = modules = notices = writes = downloads = installs = 0;
        enabled = flag;
        return Updater.instance = new Updater();
    }
    public static void main(String[] args) {
        Tv tv = new Tv();
        for (Boolean flag : new Boolean[]{null, false, true}) {
            reset(flag);
            tv.home(); tv.home();
            check(releases == 0 && writes == 0, "Home checked upstream " + flag);
            check(modules == 1, "Home lost or repeated module notice " + flag);
            reset(flag);
            tv.settings();
            check(releases == 0 && writes == 0 && notices == 0, "version click " + flag);
            for (boolean force : new boolean[]{true, false}) {
                reset(flag).start(tv, force);
                check(releases == 0 && writes == 0 && notices == 0, "direct TV start " + flag + "/" + force);
            }
        }
        // Existing harmless test source stands in for a ready file. Never open or install it.
        File fixture = new File(args[0]);
        for (String flavor : new String[]{"leanback", "mobile"}) {
            BuildConfig.FLAVOR = flavor;
            int allowed = flavor.equals("mobile") ? 1 : 0;
            Updater u = reset(true);
            u.update = new Object();
            u.onConfirm(new View());
            check(downloads == allowed, "download callback " + flavor);
            u = reset(true);
            u.ready = fixture;
            u.update = new Object();
            u.onConfirm(new View());
            check(installs == allowed, "ready callback " + flavor);
            u = reset(true);
            u.dialog = new WeakReference<>(new UpdateDialog());
            u.success(fixture);
            check(installs == allowed, "completion callback " + flavor);
        }
        reset(false).start(tv, false);
        check(modules == 1 && releases == 0, "mobile opt-out");
        reset(false).start(tv, true);
        check(modules == 0 && releases == 1 && writes == 1 && notices == 1, "mobile manual");
        reset(null).start(tv, false);
        check(modules == 1 && releases == 1, "mobile default");
        """ + "\n".join(f'check({str(ok).lower()}, "{label}");' for label, ok in controls.items()) + """
        System.out.println("TV_UPDATE_ROUTES " + (checks-errors.size()) + "/" + checks +
                           " host; network, merged manifest and device NOT_RUN");
        if (!errors.isEmpty()) throw new AssertionError(errors);
    }
}
"""
with tempfile.TemporaryDirectory() as temp:
    path = Path(temp) / "TvUpdates.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", str(path), str(path)], check=True)
