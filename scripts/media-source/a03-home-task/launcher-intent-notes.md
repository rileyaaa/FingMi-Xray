# A03 standard Launcher Intent, not launcher-card UI

Android11 AOSP LauncherAppsService normal exported entry is ACTION_MAIN /
CATEGORY_LAUNCHER, NEW_TASK plus RESET_TASK_IF_NEEDED, selects only matching
exported activities. The stock 593 Home declares both LAUNCHER and
LEANBACK_LAUNCHER, matching the same HomeActivity. The candidate exercises this
published app entry without claiming Android opened a physical Launcher UI:
https://github.com/aosp-mirror/platform_frameworks_base/blob/android-11.0.0_r1/services/core/java/com/android/server/pm/LauncherAppsService.java#L979

The older slot #50774299649 demonstrated Background / ActivityRecord saved /
the process was reclaimed. It did not acquire an Overview card. Separately
#50910706097 showed that the ALL_APPS activity could not be resolved in
this image. These are not failed App state restoration, and this does not
complete either previous UI path. The new stock-only run must require the
same task/ActivityRecord and new PID, real owned HOME focus and no media
session/service after the normal launcher intent. No alternate App launch
after an ambiguous acknowledgement.

Initial normal Home, then one owned background kill with no force-stop,
then validate exact launcher resolution twice and one standard published
Intent. Short am result is only an acknowledgement; late or merely foreign
foreground must not earn success. Two scoped final proofs, complete same
App release and package uninstallation, no screenshots/audio/APK exported.
No Mobile, App, sign gate, dependency, permissions or marker change here.
Android 9, actual TV launcher UI, app upgrade and physical TV remain out.
