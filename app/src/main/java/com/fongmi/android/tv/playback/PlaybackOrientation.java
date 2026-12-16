package com.fongmi.android.tv.playback;

import android.content.Context;
import android.content.pm.ActivityInfo;

import com.fongmi.android.tv.utils.ResUtil;

public final class PlaybackOrientation {

    public static int getRotateOrientation(Context context) {
        if (ResUtil.isLand(context)) return ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT;
        return ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE;
    }

    public static int getEnterFullscreenOrientation(boolean portraitVideo) {
        if (portraitVideo) return ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT;
        return ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE;
    }

    public static int getExitFullscreenOrientation(boolean portMode) {
        if (portMode) return ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT;
        return ActivityInfo.SCREEN_ORIENTATION_FULL_USER;
    }

    public static int getLockOrientation(Context context, boolean lock, boolean rotate) {
        if (lock) return ActivityInfo.SCREEN_ORIENTATION_LOCKED;
        return getPlayerOrientation(context, rotate);
    }

    public static int getLockOrientation(Context context, boolean lock, boolean rotate, boolean allowFullUser) {
        if (lock) return ActivityInfo.SCREEN_ORIENTATION_LOCKED;
        if (!rotate && allowFullUser) return ActivityInfo.SCREEN_ORIENTATION_FULL_USER;
        return getPlayerOrientation(context, rotate);
    }

    public static int getPortAutoRotateOrientation() {
        return ActivityInfo.SCREEN_ORIENTATION_FULL_USER;
    }

    public static int getLandAutoRotateOrientation() {
        return ActivityInfo.SCREEN_ORIENTATION_USER_LANDSCAPE;
    }

    public static int getPortraitVideoSizeOrientation() {
        return ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT;
    }

    public static int getLandscapeVideoSizeOrientation() {
        return ActivityInfo.SCREEN_ORIENTATION_USER_LANDSCAPE;
    }

    public static int getPlayerOrientation(Context context, boolean rotate) {
        if (rotate || !ResUtil.isLand(context)) return ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT;
        return ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE;
    }
}
