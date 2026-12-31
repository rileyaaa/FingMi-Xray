// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.bean;
public final class Channel {
    private final String name,show;
    private Group group;
    private final Object manualPlaybackScope = new Object();
    public Object manualPlaybackScope(){return manualPlaybackScope;}
    public Channel(String name,String show,Group group){this.name=name;this.show=show;this.group=group;}
    public String getName(){return name;}
    public String getNumber(){return "";}
    public String getShow(){return show;}
    public Group getGroup(){return group;}
    public void setGroup(Group group){this.group=group;}
    public String getCurrent(){return "https://fixture.invalid/catalog";}
    public int getIndex(){return 0;}
}
