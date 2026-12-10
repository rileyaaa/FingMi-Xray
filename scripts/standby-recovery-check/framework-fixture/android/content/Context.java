// SPDX-License-Identifier: GPL-3.0-only
package android.content;
public abstract class Context {
    public static final String CONNECTIVITY_SERVICE = "connectivity";
    public static final int RECEIVER_NOT_EXPORTED=4;
    public abstract Object getSystemService(String name);
    public abstract <T> T getSystemService(Class<T> type);
    public abstract Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter);
    public abstract Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter,int flags);
    public abstract void unregisterReceiver(BroadcastReceiver receiver);
}
