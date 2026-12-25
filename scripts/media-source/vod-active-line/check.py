#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Normal TV episode navigation during browsing of an unmatched alternate line.
Compiles real Flag/Episode/request/state/preloader and the exact generated
controller methods. Uses an ordinary localhost fixture and doubles for Android
views, provider request completion, playback and the database. Not Android QA.
"""
from hashlib import sha1
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
APP = REPO / "app/src/main/java/com/fongmi/android/tv"
PKG = "com/fongmi/android/tv/"
VOD = "playback/vod/"
PINS = {
    "playback/vod/VodPlaybackController.java": "1f63ec056dc2c1c59e0e3396c3096b1fde9464e8",
    "playback/vod/VodPreloader.java": "7f6737b192e97d575b9f18a11f733223c577a315",
    "playback/vod/VodPlaybackState.java": "dc239333c177b1f947b13e6e782665111e83f58d",
    "playback/vod/VodPlayRequest.java": "cd1237a11876e51c47200a6aec0cebc9975cf3fb",
    "playback/vod/VodPlaybackHost.java": "fe773a3e0080c59a6a35838f9f07c12f0d02c66a",
    "playback/vod/VodDetailResult.java": "879efb0c336e5b0b6acd3eb22339bae6826d2434",
    "playback/vod/VodDataSource.java": "f770d40a46303a08030c557ad0b5370740bc0c5f",
    "playback/PlaybackResult.java": "915a5a2c2fa32f293ed7d4d7635692b804252995",
    "playback/vod/VodHistoryPolicy.java": "14831896ec3242aff89f9df4ac90469ec7d2d75f",
    "bean/Flag.java": "927cb12be43a80c5c6b376bcc8168db9cec7b66f",
    "bean/Episode.java": "cebccc08281a147f382185ba3e2f4d6c1ce9d98e",
    "utils/Util.java": "a4f11ee90570461f7a93a11618f060da6cf9141b"
}
ENTRY = "37a24bc37539e14c517d40c9e347030403121eae"


def oid(b):
    return sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()


def source(p):
    raw = (APP / p).read_bytes()
    if oid(raw) != PINS[p]:
        raise ValueError("Review exact source before updating fixture: " + p)
    return raw.decode()


def method(s, head):
    i = s.index(head)
    j = s.index("{", i)
    level = 1
    for k in range(j + 1, len(s)):
        level += (s[k] == "{") - (s[k] == "}")
        if level == 0:
            return s[i:k + 1]
    raise ValueError(head)


def main():
    baseline = sys.argv[1:] == ["--baseline"]
    before_retry = sys.argv[1:] == ["--before-retry"]
    if sys.argv[1:] and not (baseline or before_retry):
        raise ValueError("Usage: check.py [--baseline|--before-retry]")
    entry = (REPO / "app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java").read_bytes()
    if oid(entry) != ENTRY or any(x not in entry for x in (
        b"mVod.selectFlag(item);", b"mVod.nextEpisode(notify);",
        b"mVod.prevEpisode(true);", b"mVod.playbackEnded();",
        b"mVod.reverseEpisode(false);", b"mVod.setRevPlay(!mHistory.isRevPlay());",
        b"protected boolean onRefresh()", b"mVod.refresh();", b"mVod.replay();"
    )):
        raise ValueError("Review ordinary TV remote and detail entry")
    gen = runpy.run_path(str(HERE.parent / "tv-source.py"))
    controller = gen["tv_history_replace_owner"](gen["vod_detail_preload_owner"](
        gen["vod_automatic_fallback_player"](source(VOD + "VodPlaybackController.java"))))
    preloader = source(VOD + "VodPreloader.java")
    if not baseline:
        controller = gen["tv_vod_active_line"](controller)
        preloader = gen["tv_vod_active_line_preload"](preloader)
        if before_retry:
            if "tv_vod_ordinary_retry_line" in gen:
                raise ValueError("Use the exact previous active-line generator for the retry contrast")
        else:
            controller = gen["tv_vod_ordinary_retry_line"](controller)
    else:
        if "tv_vod_active_line" in gen:
            raise ValueError("Use the actual previous generator for the baseline")
    names = (
        "public void selectFlag(", "private void selectFlag(", "private Flag resolveFlag(",
        "private Flag findFlag(", "private void bindFlag(", "private void seamless(",
        "private Episode findHistoryEpisode(", "public void selectEpisode(",
        "private void playEpisode(", "private void requestSelectedEpisode(",
        "private void requestPlayer(", "public void nextEpisode(", "public void prevEpisode(",
        "private void moveEpisode(", "public void playbackEnded(",
        "public void setRevPlay(", "public void reverseEpisode(", "private void reverseEpisodes(",
        "private boolean restorePlaybackSelection(", "public void refresh(",
        "private void reloadPlayback(", "public void replay(", "public long startPositionMs(",
        "private boolean isResolvedPlayback(", "private boolean isPlaybackResolutionFailed(",
        "private void showMissingEpisode(", "private void cancelResolvedPlayback("
    )
    fixture = (HERE / "fixture.java.in").read_text().replace(
        "/*CONTROLLER*/", "\n".join(method(controller, head) for head in names))
    history = source(VOD + "VodHistoryPolicy.java")
    history = "\n".join(method(history, head) for head in (
        "public void updateEpisode(History history, Flag flag, Episode episode)",
        "public void updateEpisode(History history, Flag flag, Episode episode, boolean matchId)",
        "private boolean matchesEpisode("
    ))
    util = source("utils/Util.java")
    number = re.search(r"(?m)^    private static final Pattern EPISODE = .*?;$", util)[0] + "\n" + method(util, "public static int getNumber(")
    files = {PKG + p: source(p) for p in PINS if p not in (
        VOD + "VodPlaybackController.java", VOD + "VodPreloader.java",
        VOD + "VodHistoryPolicy.java", "utils/Util.java")}
    files.update({
        PKG + VOD + "ActiveLineProof.java": fixture,
        PKG + VOD + "VodPreloader.java": preloader,
        PKG + VOD + "VodHistoryPolicy.java": "package com.fongmi.android.tv.playback.vod; import com.fongmi.android.tv.bean.*; import com.fongmi.android.tv.utils.SourceUrl; import androidx.media3.common.C; class VodHistoryPolicy {" + history + "}",
        PKG + "utils/Util.java": "package com.fongmi.android.tv.utils; import java.util.regex.*; public class Util {" + number + "}",
        "android/os/SystemClock.java": "package android.os;public class SystemClock{public static long elapsedRealtime(){return 0;}}",
        "android/os/Parcelable.java": "package android.os;public interface Parcelable {int describeContents();void writeToParcel(Parcel p,int f); interface Creator<T>{T createFromParcel(Parcel p);T[] newArray(int n);}}",
        "android/os/Parcel.java": """package android.os;import java.util.*;public class Parcel{
          public String readString(){throw new AssertionError();}public int readInt(){throw new AssertionError();}public byte readByte(){throw new AssertionError();}
          public <T> ArrayList<T> createTypedArrayList(Parcelable.Creator<T> c){throw new AssertionError();}
          public void writeString(String s){throw new AssertionError();}public void writeInt(int n){throw new AssertionError();}
          public void writeByte(byte b){throw new AssertionError();}public <T> void writeTypedList(List<T> t){throw new AssertionError();}}""",
        "android/text/TextUtils.java": "package android.text;public class TextUtils{public static boolean equals(CharSequence a,CharSequence b){return java.util.Objects.equals(a,b);}public static boolean isEmpty(CharSequence a){return a==null||a.length()==0;}}",
        "androidx/annotation/Nullable.java": "package androidx.annotation;public @interface Nullable{}",
        "androidx/annotation/NonNull.java": "package androidx.annotation;public @interface NonNull{}",
        "androidx/media3/common/C.java": "package androidx.media3.common;public class C{public static final long TIME_UNSET=-9223372036854775807L;}",
        "androidx/media3/common/MediaMetadata.java": "package androidx.media3.common;public class MediaMetadata{}",
        "com/google/gson/annotations/SerializedName.java": "package com.google.gson.annotations;public @interface SerializedName{String value();}",
        "org/simpleframework/xml/Attribute.java": "package org.simpleframework.xml;public @interface Attribute{String name();boolean required();}",
        "org/simpleframework/xml/Text.java": "package org.simpleframework.xml;public @interface Text{}",
        "com/github/catvod/utils/Trans.java": "package com.github.catvod.utils;public class Trans{public static boolean pass(){return true;}public static String s2t(String s){return s;}}",
        PKG + "impl/Diffable.java": "package com.fongmi.android.tv.impl;public interface Diffable<T>{boolean isSameItem(T a);boolean isSameContent(T a);}",
        PKG + "App.java": "package com.fongmi.android.tv;public class App{public static Codec gson(){return new Codec();}public static class Codec{public String toJson(Object o){throw new AssertionError();}}}",
        PKG + "R.java": "package com.fongmi.android.tv;public class R{public static class string{public static final int error_episode_missing=1;}}",
        PKG + "utils/ResUtil.java": "package com.fongmi.android.tv.utils;public class ResUtil{public static String getString(int id){return id==1?\"missing-episode\":\"unexpected\";}}",
        PKG + "utils/SourceUrl.java": "package com.fongmi.android.tv.utils;public class SourceUrl{public static boolean isResolved(String u){return false;}public static boolean same(String a,String b){return a.equals(b);}}",
        PKG + "player/extractor/Source.java": "package com.fongmi.android.tv.player.extractor;public class Source{public static Source get(){return new Source();}public boolean canPreload(String u){return u!=null&&!u.isEmpty();}public void exit(){}}",
        PKG + "bean/Site.java": "package com.fongmi.android.tv.bean;public class Site{}",
        PKG + "bean/Vod.java": "package com.fongmi.android.tv.bean;public class Vod{}",
        PKG + "bean/History.java": """package com.fongmi.android.tv.bean;import androidx.media3.common.C;
        public class History{public boolean reverse;public long position,duration;private String id="",flag="",name="";
          public boolean isRevPlay(){return reverse;}public void setRevPlay(boolean b){reverse=b;}
          public String getEpisodeUrl(){return id;}public void setEpisodeUrl(String s){id=s;}
          public String getVodFlag(){return flag;}public void setVodFlag(String s){flag=s;}
          public String getVodRemarks(){return name;}public void setVodRemarks(String s){name=s;}
          public Episode getEpisode(){return Episode.create(name,id);}
          public long getPosition(){return position;}public Flag getFlag(){return Flag.create(flag);}
          public void setPosition(long n){position=n;}public void setDuration(long n){duration=n;}
        }""",
        PKG + "bean/Result.java": """package com.fongmi.android.tv.bean;import java.util.*;
        public class Result{
          public final String id,flag;public boolean failed;public Result(String id,String f){this.id=id;flag=f;}
          public static Result empty(){return new Result("","");}
          public String getFlag(){return flag;}public boolean hasMsg(){return failed;}
          public boolean needParse(){return false;}public boolean isUseParse(){return false;}
          public String getRealUrl(){return id;}public Url getUrl(){return new Url();}
          public class Url{public List<String> getValues(){return id.isEmpty()?List.of():List.of(id);}
            public void set(int n){}public String uri(){return id;}public boolean isMulti(){return false;}public boolean isEmpty(){return id.isEmpty();}}
        }""",
    })
    with tempfile.TemporaryDirectory(prefix="tv-active-line-") as tmp:
        base = Path(tmp)
        for name, content in files.items():
            p = base / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                        "-Xlint:-options", "--add-modules", "jdk.httpserver", "-d", tmp,
                        *map(str, sorted(base.rglob("*.java")))], check=True, timeout=45)
        return subprocess.run(["java", "--add-modules", "jdk.httpserver", "-cp", tmp,
                               "com.fongmi.android.tv.playback.vod.ActiveLineProof"],
                              timeout=40).returncode


if __name__ == "__main__":
    raise SystemExit(main())
