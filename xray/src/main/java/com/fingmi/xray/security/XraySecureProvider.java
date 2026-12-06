package com.fingmi.xray.security;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Binder;
import android.os.Bundle;
import android.os.Process;

import com.fingmi.xray.config.XrayPreferences;
import com.fingmi.xray.config.XraySecureState;

/** Non-exported, default-process owner of the two Xray stores. No network I/O. */
public final class XraySecureProvider extends ContentProvider {
    @Override public boolean onCreate() { return true; }

    @Override public Bundle call(String method, String arg, Bundle extras) {
        if (Binder.getCallingUid() != Process.myUid()) throw new SecurityException("Xray store is private");
        Context context = getContext();
        if (context == null) throw new IllegalStateException("Xray store unavailable");
        synchronized (XraySecureState.LOCK) {
            try {
                XraySecureState state = new XraySecureState(context);
                Bundle result = new Bundle();
                switch (method) {
                    case "ready": state.readyEpoch(); break;
                    case "ownsDelete": result.putBoolean("owned", state.ownsDelete(arg)); break;
                    case "delete":
                        if (!state.completeDelete(arg, () -> {
                            XrayCertificatePins.resetLocal(context);
                            new XrayPreferences(context).clear();
                        })) throw new IllegalStateException("Xray deletion no longer owns the store");
                        break;
                    case "getPin":
                        state.readyEpoch();
                        result.putString("pin", new XrayCertificatePins(context).get(arg));
                        break;
                    case "putPin":
                        state.readyEpoch();
                        if (extras == null) throw new IllegalArgumentException("Missing certificate pin");
                        new XrayCertificatePins(context).put(arg, extras.getString("pin"));
                        break;
                    default: throw new IllegalArgumentException("Unknown Xray store operation");
                }
                result.putBoolean("ok", true);
                return result;
            } catch (Exception | LinkageError error) {
                // Never marshal a credential-bearing exception or report success on a failed commit.
                throw new IllegalStateException("Xray secure storage operation failed; retry or explicitly reset security");
            }
        }
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String sort) { throw new UnsupportedOperationException(); }
    @Override public String getType(Uri uri) { throw new UnsupportedOperationException(); }
    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String selection, String[] args) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) { throw new UnsupportedOperationException(); }
}
