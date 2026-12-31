// SPDX-License-Identifier: GPL-3.0-only
package android.content;
public final class Intent {
    public static final String ACTION_SCREEN_ON="android.intent.action.SCREEN_ON",ACTION_SCREEN_OFF="android.intent.action.SCREEN_OFF";
    private final String action;
    public Intent(String action){this.action=action;}
    public String getAction(){return action;}
}
