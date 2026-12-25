#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise ordinary TV chapter-list row binding. No optical source,
disc/menu engine, native call, protected content, player or Android device.
Exact ChapterAdapter and public inert MediaChapter data class; View/Recycler
and time-display doubles are explicit.
"""
from hashlib import sha1
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ADAPTER = "app/src/main/java/com/fongmi/android/tv/ui/adapter/ChapterAdapter.java"
CHAPTER = "open-media/src/main/java/androidx/media3/common/MediaChapter.java"


def pinned(path, want):
    raw = (ROOT / path).read_bytes()
    if sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != want:
        raise ValueError("Review exact ordinary class first: " + path)
    return raw.decode()


def main():
    baseline = sys.argv[1:] == ["--before-row-owner"]
    if sys.argv[1:] and not baseline:
        raise ValueError("Usage: check.py [--before-row-owner]")
    adapter = pinned(ADAPTER, "dc1cbac9c2cfc092a8fe06eb8f467ab47a444152")
    chapter = pinned(CHAPTER, "79ff65fdd19e11857a42fad63fbc94032a471a8c")
    generator = runpy.run_path(str(HERE.parent / "tv-source.py"))
    if baseline:
        if "tv_chapter_row_identity" in generator:
            raise ValueError("Use exact previous generator for the contrast")
    else:
        adapter = generator["tv_chapter_row_identity"](adapter)
    files = {
        "com/fongmi/android/tv/ui/adapter/ChapterAdapter.java": adapter,
        "androidx/media3/common/MediaChapter.java": chapter,
        "ChapterRowProof.java": (HERE / "fixture.java").read_text(),
        "androidx/annotation/NonNull.java": "package androidx.annotation;public @interface NonNull{}",
        "androidx/media3/common/C.java": "package androidx.media3.common;public class C{public static final long TIME_UNSET=-9223372036854775807L;}",
        "com/fongmi/android/tv/utils/Util.java": "package com.fongmi.android.tv.utils;public class Util{public static String timeMs(long t){return Long.toString(t);}}",
        "android/view/View.java": """package android.view;public class View{
          public interface OnClickListener{void onClick(View v);}
          public OnClickListener callback;public boolean attached=true,shown=true,enabled=true,pressed,selected;
          public String text="";public int cancelled;
          public void setOnClickListener(OnClickListener l){callback=l;}
          public void click(){if(callback!=null)callback.onClick(this);}
          public boolean isAttachedToWindow(){return attached;}public boolean isShown(){return shown;}
          public boolean isEnabled(){return enabled;}public void setPressed(boolean b){pressed=b;}public void cancelPendingInputEvents(){cancelled++;}
          public void setSelected(boolean b){selected=b;}public void setText(String s){text=s;}
          public Object getContext(){return this;}
        }""",
        "android/view/ViewGroup.java": "package android.view;public class ViewGroup extends View{}",
        "android/view/LayoutInflater.java": "package android.view;public class LayoutInflater{public static LayoutInflater from(Object o){return new LayoutInflater();}}",
        "androidx/recyclerview/widget/RecyclerView.java": """package androidx.recyclerview.widget;import android.view.*;
        public class RecyclerView {
          public static final int NO_POSITION=-1;
          public abstract static class ViewHolder{
            public final View itemView;public int layout=NO_POSITION,bindingPosition=NO_POSITION;public Adapter<?> adapter;
            protected ViewHolder(View view){itemView=view;}
            public int getLayoutPosition(){return layout;}public int getBindingAdapterPosition(){return bindingPosition;}
            public Adapter<?> getBindingAdapter(){return adapter;}
          }
          public abstract static class Adapter<T extends ViewHolder>{
            public int publications;
            public abstract int getItemCount();public abstract T onCreateViewHolder(ViewGroup p,int n);
            public abstract void onBindViewHolder(T holder,int pos);
            public void notifyDataSetChanged(){publications++;}
            public void onViewRecycled(T holder){}
          }
        }""",
        "com/fongmi/android/tv/databinding/AdapterChapterBinding.java": """package com.fongmi.android.tv.databinding;import android.view.*;
        public class AdapterChapterBinding{public final View text=new View();public View getRoot(){return text;}
          public static AdapterChapterBinding inflate(LayoutInflater i, ViewGroup p, boolean attach){return new AdapterChapterBinding();}
        }""",
    }
    with tempfile.TemporaryDirectory(prefix="tv-ordinary-chapter-row-") as tmp:
        work = Path(tmp)
        for name, content in files.items():
            p = work / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                        "-Xlint:-options", "-d", tmp, *map(str, sorted(work.rglob("*.java")))], check=True, timeout=30)
        return subprocess.run(["java", "-cp", tmp, "ChapterRowProof"], timeout=20).returncode


if __name__ == "__main__":
    raise SystemExit(main())
