// SPDX-License-Identifier: GPL-3.0-only
package android.content;
public final class IntentFilter {
    private final java.util.Set<String> actions=new java.util.HashSet<>();
    public void addAction(String action){actions.add(action);}
    public java.util.Set<String> actions(){return java.util.Set.copyOf(actions);}
}
