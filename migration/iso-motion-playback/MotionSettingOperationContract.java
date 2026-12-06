package com.fongmi.android.tv.setting;

final class MotionSettingOperationContract {
  private static int n;
  private static int value, writes;
  private static void check(boolean ok, String why) {
    if (!ok) throw new AssertionError(why);
    n++;
  }
  private static Runnable save(int index) {
    return () -> { value = index; writes++; };
  }
  public static void main(String[] args) {
    MotionSettingOperation settings = new MotionSettingOperation();
    Object first = settings.begin();
    // A panel's release/invalidated media does not cancel the shared setting operation.
    check(settings.complete(first, save(1)), "successful operation survives panel release");
    check(value == 1 && writes == 1, "success persisted once");
    check(!settings.complete(first, save(0)) && writes == 1, "duplicate persistence rejected");
    first = settings.begin();
    Object next = settings.begin();
    check(!settings.complete(first, save(0)), "superseded operation cannot persist");
    check(settings.complete(next, save(2)) && value == 2, "latest operation wins");
    first = settings.begin();
    next = settings.begin();
    settings.cancel(first);
    check(settings.complete(next, save(1)), "old failure cannot cancel successor");
    first = settings.begin();
    settings.cancel(first);
    check(!settings.complete(first, save(2)) && value == 1, "failed operation cannot persist");
    first = settings.begin();
    settings.replace(save(0));
    check(!settings.complete(first, save(2)) && value == 0, "explicit setting supersedes pending playback");
    next = settings.begin();
    check(settings.complete(next, save(2)), "new playback after explicit setting allowed");
    check(!settings.complete(null, save(1)), "null receipt rejected");
    check(value == 2 && writes == 5, "exact final writes");
    System.out.println("PASS_MOTION_SETTING_OPERATION "+n+" NOT_ANDROID_PLAYBACK");
  }
}
