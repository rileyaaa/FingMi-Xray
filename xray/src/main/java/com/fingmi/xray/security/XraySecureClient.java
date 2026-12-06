package com.fingmi.xray.security;

import android.content.Context;
import android.net.Uri;
import android.os.Bundle;

/** Called only by the serial Xray service worker; it never opens xray_secure. */
public final class XraySecureClient {
    private XraySecureClient() {}
    static Bundle call(Context context, String method, String arg, Bundle extras) {
        Uri uri = Uri.parse("content://" + context.getPackageName() + ".xray.secure.owner");
        Bundle result = context.getContentResolver().call(uri, method, arg, extras);
        if (result == null || !result.getBoolean("ok", false)) {
            throw new IllegalStateException("Xray secure storage operation was not confirmed");
        }
        return result;
    }
    public static void requireReady(Context context) { call(context, "ready", null, null); }
    public static boolean ownsDelete(Context context, String id) { return call(context, "ownsDelete", id, null).getBoolean("owned", false); }
    public static void completeDelete(Context context, String id) { call(context, "delete", id, null); }
}
