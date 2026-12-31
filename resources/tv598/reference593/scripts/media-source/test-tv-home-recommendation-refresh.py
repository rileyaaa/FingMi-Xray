#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Home's ordinary passive catalogue updates, compiled from actual TV method bodies.
No APK, Android UI, native diagnostics, or network.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ACTIVITY = Path("app/src/leanback/java/com/fongmi/android/tv/ui/activity")
BEAN = Path("app/src/main/java/com/fongmi/android/tv/bean")


def method(src, name):
    matches = re.findall(r"(?ms)^    (?:private|public|protected) [^\n]*? " + re.escape(name)
                         + r"\([^\n]*\) \{.*?^    \}", src)
    if len(matches) != 1:
        raise ValueError((name, len(matches)))
    return matches[0]


def methods(src, names):
    return "\n".join(method(src, name) for name in names.split())


def fields(src, names):
    return "\n".join(line for line in src.splitlines()
                     if any(re.search(r'\b' + n + r';$', line) for n in names.split()))


def compile_run(root, baseline):
    home = (root / ACTIVITY / "HomeActivity.java").read_text()
    helper = root / ACTIVITY / "TvRecommendationUpdate.java"
    names = "getHome onResult getVideo resizeRecommendations clearRecommendations addVideo addGrid createVideoRow getRecommendIndex currentRecommendationSource recommendationSite"
    if helper.exists():
        names += " updateRecommendations"
    members = fields(home, "mResult mRecommendationSource mRecommendationStyle mRecommendationColumns mVodPresenter")
    record = next(x for x in home.splitlines() if "private record RecommendationSource(" in x)
    template = (Path(__file__).resolve().parent / "home-recommendation-refresh" / "Harness.java.in").read_text()
    members += "\n" + record + "\n" + methods(home, names)
    template = template.replace("/*HOME_METHODS*/", members)
    assert "/*HOME_METHODS*/" not in template

    bean_src = {n: (root / BEAN / (n + ".java")).read_text() for n in ("Vod", "Result", "Style")}
    beans = {
        "Site": "public class Site { public Style style=Style.rect(); public Style getStyle(){return style;} }",
        "Cate": "public class Cate {}",
        "Vod": """import android.text.TextUtils;
public class Vod {
    public String vodId, action, vodTag, label; public Site site; public Cate cate; public Style style;
    public Vod(String id, String label){vodId=id;this.label=label;}
    public Style getStyle(){return style;}
""" + methods(bean_src["Vod"], "getId getAction getSite isFolder getTag getCate") + "\n"
        + re.search(r"(?ms)^    public Style getStyle\(Style style\) \{.*?^    \}", bean_src["Vod"]).group() + "\n}",
        "Result": """import java.util.*;
public class Result {
    public List<Vod> list; public Integer code;
    public Result(List<Vod> cards){list=cards;} public static Result empty(){return new Result(List.of());}
""" + methods(bean_src["Result"], "getList getCode getStyle") + "\n}",
        "Style": """import android.text.TextUtils;
import androidx.annotation.Nullable;
public class Style {
    private String type; private float ratio;
    public Style(String type){this.type=type;}
    public Style(String type,float ratio){this.type=type;this.ratio=ratio;}
""" + methods(bean_src["Style"], "rect list getType getRatio isList isOval equals") + "\n}",
    }

    with tempfile.TemporaryDirectory(prefix="tv-home-recommendation-") as d:
        dst = Path(d)
        def put(p, content):
            f = dst / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(content)
        for n, body in beans.items():
            put("com/fongmi/android/tv/bean/" + n + ".java", "package com.fongmi.android.tv.bean;\n" + body)
        put("android/text/TextUtils.java", "package android.text; public class TextUtils {public static boolean isEmpty(CharSequence s){return s==null || s.length()==0;}}")
        put("androidx/annotation/Nullable.java", "package androidx.annotation; public @interface Nullable {}")
        put("androidx/leanback/widget/ObjectAdapter.java", "package androidx.leanback.widget; public abstract class ObjectAdapter {}")
        put("androidx/leanback/widget/ListRow.java", "package androidx.leanback.widget; public class ListRow {private final ObjectAdapter adapter; public ListRow(ObjectAdapter a){adapter=a;} public ObjectAdapter getAdapter(){return adapter;}}")
        put("androidx/leanback/widget/ArrayObjectAdapter.java", """package androidx.leanback.widget;
import java.util.*;
public class ArrayObjectAdapter extends ObjectAdapter {
    final List<Object> items=new ArrayList<>();
    public int inserts, removes, replacements;
    public Runnable changed;
    public ArrayObjectAdapter(){}
    public ArrayObjectAdapter(Object presenter){}
    public int size(){return items.size();}
    public Object get(int i){return items.get(i);}
    public int indexOf(Object o){return items.indexOf(o);}
    public void add(Object o){add(size(),o);}
    public void add(int i,Object o){items.add(i,o);inserts++;}
    public void addAll(int i,Collection<?> c){items.addAll(i,c);inserts+=c.size();}
    public int removeItems(int i,int n){items.subList(i,i+n).clear();removes+=n;return n;}
    public void replace(int i,Object o){items.set(i,o);replacements++; if(changed!=null) changed.run();}
}""")
        put(ACTIVITY.name + "/Harness.java", template)
        if helper.exists():
            put(ACTIVITY.name + "/TvRecommendationUpdate.java", helper.read_text())
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17", "-Xlint:-options", "-encoding", "UTF-8", "-d", str(dst),
                        *map(str, dst.rglob("*.java"))], check=True, timeout=30)
        assert int.from_bytes((dst / "com/fongmi/android/tv/ui/activity/Harness.class").read_bytes()[6:8], "big") == 61
        subprocess.run(["java", "-cp", str(dst), "com.fongmi.android.tv.ui.activity.Harness", "baseline" if baseline else "candidate"], check=True, timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    compile_run(args.root, args.baseline)
