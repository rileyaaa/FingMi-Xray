// SPDX-License-Identifier: GPL-3.0-only
package android.os;
public final class Handler {
    public interface Callback { boolean handleMessage(Message message); }
    public Handler(Looper owner){if(owner!=Looper.getMainLooper()) throw new AssertionError("wrong looper");}
    public boolean post(Runnable action){return postDelayed(action,0);}
    public boolean postDelayed(Runnable action,long delay){Looper.post(action,delay); return true;}
    public void removeCallbacks(Runnable action){Looper.remove(action);}
}
