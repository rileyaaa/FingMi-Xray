package com.fongmi.android.tv.playback.vod;

import android.text.TextUtils;

import com.fongmi.android.tv.bean.Result;

import java.util.function.BooleanSupplier;

public record VodDetailResult(String key, String id, Result result, BooleanSupplier currentSource) {

    public VodDetailResult(String key, String id, Result result) {
        this(key, id, result, () -> true);
    }

    public static VodDetailResult retired(String key, String id) {
        return new VodDetailResult(key, id, Result.empty(), () -> false);
    }

    private boolean sameRequest(String key, String id) {
        return TextUtils.equals(this.key, key) && TextUtils.equals(this.id, id);
    }

    public boolean isRetired(String key, String id) {
        return sameRequest(key, id) && !currentSource.getAsBoolean();
    }

    public boolean matches(String key, String id) {
        return sameRequest(key, id) && currentSource.getAsBoolean();
    }
}
