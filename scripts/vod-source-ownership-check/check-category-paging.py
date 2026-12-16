#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run TV category paging methods with pinned AndroidX LiveData on a JVM.

Usage: check-category-paging.py JBR_BIN_AND_JAVAC_DIR ANDROIDX_CLASSPATH
The adapter/ViewModel API transport are test doubles; no Android or network.
"""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
TV = ROOT / "app/src/leanback/java/com/fongmi/android/tv"
MODEL = ROOT / "app/src/main/java/com/fongmi/android/tv/model/SiteViewModel.java"


def method(source, opening, optional=False):
    matches = list(re.finditer(opening + r" \{", source))
    if not matches and optional:
        return ""
    (match,) = matches
    start = match.end() - 1
    depth = 0
    for end in range(start, len(source)):
        depth += (source[end] == "{") - (source[end] == "}")
        if not depth:
            return source[match.start():end+1]
    raise AssertionError(opening)


type_source = (TV / "ui/fragment/TypeFragment.java").read_text()
view_model = MODEL.read_text()
methods = "\n".join(method(type_source, item) for item in [
    r"private void setViewModel\(\)", r"private void getVideo\(\)",
    r"private void getVideo\(String typeId, String page\)",
    r"private void setAdapter\(Result result\)",
    r"private void checkMore\(\)", r"public boolean onLoadMore\(String page\)",
])
clear = method(view_model, r"public void clearCategoryContent\(\)", optional=True)
stubs = {
    "androidx/annotation/NonNull.java": "package androidx.annotation; public @interface NonNull {}",
    "android/view/View.java": "package android.view; public class View {}",
    "androidx/recyclerview/widget/RecyclerView.java": """
package androidx.recyclerview.widget;
import android.view.View;
public class RecyclerView {
    public static final int SCROLL_STATE_IDLE = 0;
    public static class OnScrollListener { public void onScrollStateChanged(RecyclerView v,int state) {} }
    public Layout getLayoutManager() {return new Layout();}
    public static class Layout {
        public int getItemCount(){return 1;}
        public int getChildCount(){return 1;}
        public View getChildAt(int i){return new View();}
        public int getPosition(View view){return 0;}
    }
}
""",
    "com/fongmi/android/tv/bean/Result.java": """
package com.fongmi.android.tv.bean;
import java.util.Collections;
import java.util.List;
public record Result(String label, int count, int getPageCount) {
    public List<String> getList(){return Collections.nCopies(count,label);}
    public static Result empty(){return new Result("empty",0,0);}
}
""",
    "PagingCheck.java": """
import androidx.arch.core.executor.ArchTaskExecutor;
import androidx.arch.core.executor.TaskExecutor;
import androidx.lifecycle.*;
import androidx.recyclerview.widget.RecyclerView;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.ui.custom.CustomScroller;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;

public final class PagingCheck {
    private static int passed, checks;
    private static void test(String name, boolean ok) {
        checks++;
        if (ok) passed++;
        System.out.println((ok ? "PASS " : "FAIL ") + name);
    }

    record Request(String type, String page, String filter) {}
    enum TaskType { RESULT }

    static final class Trace {
        int clears;
        void cancel(TaskType type) { if (type != TaskType.RESULT) throw new AssertionError(); clears++; }
    }

    static final class SiteViewModel {
        final List<Request> requests = new ArrayList<>();
        final MutableLiveData<Result> result = new MutableLiveData<>();
        final Trace tasks = new Trace();
        String synchronousEmpty;
        LiveData<Result> getResult() { return result; }
        void categoryContent(String key, String tid, String page, boolean filter, HashMap<String, String> extendsMap) {
            if (!key.equals("chosen") || !filter) throw new AssertionError();
            requests.add(new Request(tid, page, extendsMap.get("year")));
            if (page.equals(synchronousEmpty)) result.setValue(new Result("missing", 0, 0));
        }
        void respond(String label,int size,int pages) { result.setValue(new Result(label, size, pages)); }
        List<String> pages() { return requests.stream().map(Request::page).toList(); }
""" + clear + """
    }

    record ViewModelProvider(Screen screen) {
        SiteViewModel get(Class<SiteViewModel> type) { return screen.store; }
    }

    static final class Life implements LifecycleOwner {
        final LifecycleRegistry registry = LifecycleRegistry.createUnsafe(this);
        public Lifecycle getLifecycle(){return registry;}
        void create(){registry.handleLifecycleEvent(Lifecycle.Event.ON_CREATE);}
        void start(){registry.handleLifecycleEvent(Lifecycle.Event.ON_START);}
        void destroy(){registry.handleLifecycleEvent(Lifecycle.Event.ON_DESTROY);}
    }

    static final class Binding {
        final ArrayList<Boolean> first = new ArrayList<>();
        final ArrayList<Integer> sizes = new ArrayList<>();
        final Progress progressLayout = new Progress();
        final Swipe swipeLayout = new Swipe();
        final class Progress {
            void showContent(boolean a, int b) {first.add(a); sizes.add(b);}
        }
        final class Swipe {
            void setRefreshing(boolean value) {}
        }
    }

    static final class Screen implements CustomScroller.Callback {
        final SiteViewModel store;
        final Life life = new Life();
        final Binding mBinding = new Binding();
        final HashMap<String,String> mExtends = new HashMap<>();
        final List<String> mAdapter = new ArrayList<>();
        final CustomScroller mScroller = new CustomScroller(this);
        SiteViewModel mViewModel;
        Object mLast;
        record Owner(boolean hasCurrentCategoryProfile){}
        boolean currentProfile=true;
        Owner getParent(){return new Owner(currentProfile);}
        boolean scrollDuringFilter;
        Screen(SiteViewModel store) { this.store = store; }
        String getKey(){return "chosen";}
        String getTypeId(){return "movies";}
        LifecycleOwner getViewLifecycleOwner(){return life;}
        void open(boolean start) { life.create(); setViewModel(); getVideo(); if (start) life.start(); }
        void checkFilter() {
            mAdapter.clear();
            if (scrollDuringFilter) bottom();
        }
        void addVideo(Result result) {mAdapter.addAll(result.getList()); checkMore();}
        void bottom(){mScroller.onScrollStateChanged(new RecyclerView(),RecyclerView.SCROLL_STATE_IDLE);}
""" + methods + """
    }

    private static void firstLoad() {
        SiteViewModel a=new SiteViewModel();
        Screen s=new Screen(a);
        s.open(true);
        s.bottom(); s.bottom();
        test("held initial page cannot be replaced by bottom", a.pages().equals(List.of("1")));
        a.respond("one", 6, 2);
        test("first-page rows render before onward request", s.mAdapter.equals(java.util.Collections.nCopies(6,"one")) && a.pages().equals(List.of("1")));
        s.bottom(); s.bottom();
        test("only one request for page two while pending", a.pages().equals(List.of("1","2")));
        a.respond("two",1,2);
        s.bottom();
        test("known last page stops", s.mAdapter.size()==7 && a.pages().equals(List.of("1","2")));
    }

    private static void filterRefresh() {
        SiteViewModel a=new SiteViewModel();
        Screen s=new Screen(a);
        s.open(true);
        a.respond("plain", 6, 3);
        s.scrollDuringFilter=true;
        s.mExtends.put("year","2025");
        s.getVideo(); s.bottom();
        test("filter UI callbacks do not fetch page two", a.pages().equals(List.of("1","1")));
        a.respond("filtered",6,3);
        test("filter refresh replaces rather than appends", s.mAdapter.equals(java.util.Collections.nCopies(6,"filtered")));
        s.bottom();
        test("page two uses same active filter", a.requests.getLast().equals(new Request("movies","2","2025")));
    }

    private static void emptyAndSync() {
        SiteViewModel a=new SiteViewModel();
        Screen s=new Screen(a);
        s.open(true);
        a.respond("empty",0,0);
        s.bottom(); s.bottom();
        test("empty first page does not create page zero or auto retry", s.mScroller.first() && a.pages().equals(List.of("1")));
        s.getVideo();
        test("explicit refresh after empty accepted", a.pages().equals(List.of("1","1")));
        a.synchronousEmpty="2";
        a.respond("small",1,0); // real addVideo/checkMore auto-fill on small page
        test("small first page still auto-fills with page two", a.pages().equals(List.of("1","1","2")));
        test("synchronous page two result settles pending", !s.mScroller.isLoading());
        test("synchronous page two seen as second, not first", s.mBinding.first.equals(List.of(true,true,false)));

        SiteViewModel sync=new SiteViewModel();
        Screen second=new Screen(sync);
        second.open(true);
        sync.synchronousEmpty="2";
        sync.respond("small",1,0);
        test("fresh synchronous page two completion classified separately",
                second.mBinding.first.equals(List.of(true,false)) && !second.mScroller.isLoading());
        sync.synchronousEmpty=null;
        second.bottom();
        test("normal bottom action after synchronous completion can retry page two",
                sync.pages().equals(List.of("1","2","2")));

        SiteViewModel b=new SiteViewModel(); b.synchronousEmpty="1";
        Screen empty=new Screen(b);
        empty.open(true);
        empty.bottom();
        test("synchronous missing first site does not leave spinner or start page two",
                !empty.mScroller.isLoading() && empty.mScroller.first() && b.pages().equals(List.of("1")));
    }

    private static void retiredProfile() {
        SiteViewModel loader=new SiteViewModel();
        Screen screen=new Screen(loader);
        screen.open(true);
        loader.respond("owned", 6, 3);
        screen.currentProfile=false;
        screen.bottom();
        test("retired category does not request a later page from the new profile",
                loader.pages().equals(List.of("1")) && !screen.mScroller.isLoading());
        screen.getVideo();
        test("retired category refresh does not submit its saved filters",
                loader.pages().equals(List.of("1")) && !screen.mScroller.isLoading());
    }

    private static void immediateBottomResult() {
        SiteViewModel a = new SiteViewModel();
        Screen s = new Screen(a);
        s.open(true);
        a.respond("page-one", 6, 0);
        a.synchronousEmpty = "2";
        s.bottom();
        test("direct bottom synchronous result is not rendered as first",
                s.mBinding.first.equals(List.of(true, false)));
        test("direct bottom synchronous result clears loading", !s.mScroller.isLoading());
        a.synchronousEmpty = null;
        s.bottom();
        test("direct bottom next input may retry page two after empty",
                a.pages().equals(List.of("1", "2", "2")));
    }

    private static void recreatedView() {
        SiteViewModel a=new SiteViewModel();
        Screen previous=new Screen(a);
        previous.open(true);
        a.respond("old",6,3);
        previous.bottom();
        a.respond("old-P2",1,3);
        previous.life.destroy();
        Screen next=new Screen(a);
        next.open(false);
        next.life.start();
        next.bottom();
        test("recreated view does not render retained old page", next.mAdapter.isEmpty());
        test("owner waits for new page one", a.pages().equals(List.of("1","2","1")));
        a.respond("new",6,2);
        test("only current view's rows and no duplicate", next.mAdapter.equals(java.util.Collections.nCopies(6,"new")));
        test("destroyed view not rebound", previous.mAdapter.size()==7);

        Screen between=new Screen(a);
        next.life.destroy();
        between.open(false);
        a.respond("current-before-start",6,1);
        between.life.start();
        test("fresh result arriving before START still rendered", between.mAdapter.equals(java.util.Collections.nCopies(6,"current-before-start")));
    }

    private static void subtitleResetControl() {
        List<String> calls = new ArrayList<>();
        CustomScroller scroller = new CustomScroller(page -> calls.add(page));
        scroller.checkMore();
        scroller.reset();
        test("shared subtitle scroller reset clears pagination", scroller.first() && !scroller.isDisable() && !scroller.isLoading());
        scroller.endLoading(false);
        scroller.checkMore();
        test("subtitle file list restore still disables pagination", calls.equals(List.of("2")));
        scroller.reset();
        scroller.endLoading(true);
        scroller.checkMore();
        test("subtitle search restore continues from first page", calls.equals(List.of("2", "2")) && scroller.isLoading());
    }

    private static void collectControl() {
        List<String> calls=new ArrayList<>();
        CustomScroller scroller=new CustomScroller(page->{calls.add(page); return calls.size()>1;});
        scroller.checkMore();
        test("declined pagination does not advance or stick", !scroller.isLoading());
        scroller.checkMore();
        test("other consumer can retry exact declined page", calls.equals(List.of("2","2")) && scroller.isLoading());
        scroller.endLoading(new Result("two",1,3));
        scroller.checkMore();
        test("existing non-category consumer continues to page three", calls.equals(List.of("2","2","3")));
    }

    public static void main(String[] args) {
        ArchTaskExecutor.getInstance().setDelegate(new TaskExecutor() {
            @Override public void executeOnDiskIO(Runnable r){r.run();}
            @Override public void postToMainThread(Runnable r){r.run();}
            @Override public boolean isMainThread(){return true;}
        });
        firstLoad();
        filterRefresh();
        emptyAndSync();
        immediateBottomResult();
        retiredProfile();
        recreatedView();
        collectControl();
        subtitleResetControl();
        System.out.println("TV_CATEGORY_PAGING " + passed + "/" + checks + " real AndroidX LiveData; Android/runtime transport NOT_RUN");
        if (passed != checks) System.exit(1);
    }
}
""",
}

java, classpath = Path(sys.argv[1]), sys.argv[2]
with TemporaryDirectory(prefix="category-paging-") as folder:
    out = Path(folder)
    for path, contents in stubs.items():
        name = out / path
        name.parent.mkdir(parents=True, exist_ok=True)
        name.write_text(contents)
    subprocess.run([str(java / "javac"), "-proc:none", "--release", "21", "-classpath", classpath, "-d", folder,
                    str(TV / "ui/custom/CustomScroller.java"), *map(str, out.rglob("*.java"))], check=True)
    sys.exit(subprocess.run([str(java / "java"), "-classpath", str(out) + ":" + classpath, "PagingCheck"]).returncode)
