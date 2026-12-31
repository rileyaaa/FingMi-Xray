package com.fongmi.android.tv.model;

import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.api.SiteApi;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.bean.Vod;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.Util;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CancellationException;
import java.util.function.Consumer;

public class SiteViewModel extends ViewModel {

    private final MutableLiveData<Result> result;
    private final MutableLiveData<Result> search;
    private final MutableLiveData<List<Result>> groupedSearch = new MutableLiveData<>();
    private final MutableLiveData<Result> action;

    private final ViewModelTaskRunner<TaskType> tasks;
    private final ViewModelSearchRunner searches;
    private final boolean collectVideoSources;
    private boolean loadingHome;
    private Site publishedHome;
    private Config publishedHomeProfile;

    public SiteViewModel() {
        this(false);
    }

    SiteViewModel(boolean collectVideoSources) {
        this.collectVideoSources = collectVideoSources;
        result = new MutableLiveData<>();
        search = new MutableLiveData<>();
        action = new MutableLiveData<>();
        tasks = new ViewModelTaskRunner<>(TaskType.class, App::post);
        searches = new ViewModelSearchRunner(App::post);
    }

    public LiveData<Result> getResult() {
        return result;
    }

    public LiveData<Result> getSearch() {
        return search;
    }

    public LiveData<List<Result>> getGroupedSearch() {
        return groupedSearch;
    }

    public LiveData<Result> getAction() {
        return action;
    }

    public SiteViewModel init() {
        search.setValue(null);
        result.setValue(null);
        action.setValue(null);
        return this;
    }

    public void homeContent() {
        publishedHome = null;
        publishedHomeProfile = null;
        loadingHome = true;
        loadHomeContent(VodConfig.get().getHome(), false);
    }

    public void refreshHomeContent(Site site) {
        if (!site.isEmpty()) loadHomeContent(site, true);
    }

    /** A completion belongs to this actual RESULT task and exact current catalog. */
    public void refreshHomeContent(Site site, Consumer<Boolean> completion) {
        Config profile = VodConfig.get().getSelectedConfig();
        if (site.isEmpty() || !ownsHome(profile, site)) { completion.accept(false); return; }
        tasks.execute(TaskType.RESULT, Constant.TIMEOUT_VOD, () -> {
            if (!ownsHome(profile, site)) throw new CancellationException();
            return SiteApi.homeContentForRecovery(site);
        }, value -> {
            if (!ownsHome(profile, site)) { completion.accept(false); return; }
            onHomeContent(profile, site, value, true);
            completion.accept(ownsHome(profile, site) && value.getCode() == 0);
        }, error -> {
            if (ownsHome(profile, site)) handleHomeError(profile, site, error);
            completion.accept(false);
        });
    }

    private void loadHomeContent(Site site, boolean notifyCategories) {
        Config profile = VodConfig.get().getSelectedConfig();
        tasks.execute(TaskType.RESULT, Constant.TIMEOUT_VOD, () -> SiteApi.homeContent(site),
                value -> onHomeContent(profile, site, value, notifyCategories), error -> handleHomeError(profile, site, error));
    }

    private boolean currentHome(Site site) {
        if (!Util.isLeanback()) return true;
        // Sites from different configurations can have equal keys. An unset
        // home is represented by a fresh empty Site on each read.
        Site selected = VodConfig.get().getHome();
        return site == selected || (site.isEmpty() && selected.isEmpty());
    }

    public boolean hasCurrentHomeResult() {
        return publishedHome != null && ownsHome(publishedHomeProfile, publishedHome);
    }

    private void onHomeContent(Config profile, Site site, Result value, boolean notifyCategories) {
        if (!ownsHome(profile, site)) return;
        boolean success = value.getCode() == 0;
        if (!loadingHome && !success) return;
        loadingHome = false;
        if (Util.isLeanback()) {
            publishedHome = site;
            publishedHomeProfile = profile;
        }
        result.setValue(value);
        if (notifyCategories && success && ownsHome(profile, site)) RefreshEvent.homeContentLoaded(profile, site, value);
    }

    private boolean ownsHome(Config profile, Site site) {
        return currentHome(site) && (!Util.isLeanback() || profile == VodConfig.get().getSelectedConfig());
    }

    private void handleHomeError(Config profile, Site site, Throwable error) {
        if (!ownsHome(profile, site)) return;
        MutableLiveData<Result> output = loadingHome ? result : null;
        if (loadingHome && Util.isLeanback()) {
            publishedHome = site;
            publishedHomeProfile = profile;
        }
        loadingHome = false;
        handleError(TaskType.RESULT, output, error);
    }

    public void clearCategoryContent() {
        // A newly created category view starts at page one, not the retained last page.
        tasks.cancel(TaskType.RESULT);
        result.setValue(null);
    }

    public void categoryContent(String key, String tid, String page, boolean filter, HashMap<String, String> extend) {
        // Android events and a provider may both modify their maps. Each accepted page owns its input.
        HashMap<String, String> filters = extend == null ? new HashMap<>() : new HashMap<>(extend);
        if (!Util.isLeanback()) {
            execute(TaskType.RESULT, result, () -> SiteApi.categoryContent(key, tid, page, filter, filters));
            return;
        }
        VodConfig catalog = VodConfig.get();
        CategoryOwner owner = new CategoryOwner(catalog.getSelectedConfig(), catalog.getSite(key));
        if (owner.site().isEmpty()) {
            tasks.cancel(TaskType.RESULT);
            result.setValue(Result.empty());
            return;
        }
        tasks.execute(TaskType.RESULT, Constant.TIMEOUT_VOD, () -> {
            if (!owner.current()) throw new CancellationException();
            // A reused site key is not permission to send this page or filter to a new provider.
            return SiteApi.categoryContent(owner.site(), tid, page, filter, filters);
        }, value -> {
            if (owner.current()) result.setValue(value);
        }, error -> {
            if (owner.current()) handleError(TaskType.RESULT, result, error);
        });
    }

    private record CategoryOwner(Config profile, Site site) {
        boolean current() {
            VodConfig catalog = VodConfig.get();
            return catalog.getSite(site.getKey()) == site && catalog.getSelectedConfig() == profile;
        }
    }

    public void action(String key, String act) {
        execute(TaskType.ACTION, action, () -> SiteApi.action(key, act));
    }

    public void detailContent(String key, String id) {
        execute(TaskType.RESULT, result, () -> SiteApi.detailContent(key, id));
    }

    public void searchContent(Site site, String keyword, boolean quick, String page) {
        execute(TaskType.RESULT, result, new SearchTask(site, keyword, quick, page));
    }

    public void searchGrouped(List<Site> sites, String keyword) {
        searches.stop();
        groupedSearch.setValue(List.of());
        List<Result> batches = new ArrayList<>();
        // Keep one batch per provider even while LiveData has no active observer.
        searches.start(sites, site -> new SearchTask(site, keyword, false, "1"), batch -> {
            if (batch == null || batch.getList().isEmpty()) return;
            batches.add(batch);
            groupedSearch.setValue(List.copyOf(batches));
        }, App::post);
    }

    public void searchContent(List<Site> sites, String keyword, boolean quick) {
        if (!collectVideoSources) {
            searches.start(sites, site -> new SearchTask(site, keyword, quick, "1"), search::setValue);
            return;
        }
        // ServiceReadyObserver and LiveData can retain only one value. Publish
        // a complete snapshot so queued sites and a trailing empty site cannot
        // erase earlier choices. The runner checks ownership on the UI queue.
        search.setValue(Result.empty());
        List<Vod> sources = new ArrayList<>();
        searches.start(sites, site -> new SearchTask(site, keyword, quick, "1"), batch -> {
            if (batch == null || batch.getList().isEmpty()) return;
            sources.addAll(batch.getList());
            search.setValue(Result.list(new ArrayList<>(sources)));
        }, App::post);
    }

    private void execute(TaskType type, MutableLiveData<Result> liveData, Callable<Result> callable) {
        tasks.execute(type, Constant.TIMEOUT_VOD, callable, liveData::setValue, error -> handleError(type, liveData, error));
    }

    private void handleError(TaskType type, MutableLiveData<Result> liveData, Throwable error) {
        String message = Notify.getError(error);
        if (liveData != null) liveData.setValue(message == null ? Result.empty() : Result.error(message));
        if (type == TaskType.RESULT && message != null) Notify.show(message);
        error.printStackTrace();
    }

    public void stopSearch() {
        searches.stop();
        if (collectVideoSources) search.setValue(Result.empty());
    }

    @Override
    protected void onCleared() {
        stopSearch();
        tasks.cancelAll();
    }

    private record SearchTask(Site site, String keyword, boolean quick, String page) implements Callable<Result> {

        @Override
        public Result call() throws Exception {
            if (quick && !site.isQuickSearch()) return Result.empty();
            return SiteApi.searchContent(site, keyword, quick, page);
        }
    }

    private enum TaskType {RESULT, ACTION}
}
