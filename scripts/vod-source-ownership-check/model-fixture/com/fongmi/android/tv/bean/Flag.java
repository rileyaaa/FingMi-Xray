// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.bean;
import java.util.List;
public record Flag(String getFlag,boolean isSelected,int getPosition,List<Episode> getEpisodes){}
