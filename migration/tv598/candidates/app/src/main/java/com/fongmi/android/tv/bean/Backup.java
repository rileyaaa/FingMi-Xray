package com.fongmi.android.tv.bean;

import androidx.annotation.NonNull;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.db.AppDatabase;
import com.github.catvod.utils.Prefers;
import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.ToNumberPolicy;
import com.google.gson.annotations.SerializedName;

import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class Backup {

    @SerializedName("tvImports")
    private com.google.gson.JsonElement tvImports;

    @SerializedName("site")
    private List<Site> site;
    @SerializedName("live")
    private List<Live> live;
    @SerializedName("keep")
    private List<Keep> keep;
    @SerializedName("config")
    private List<Config> config;
    @SerializedName("history")
    private List<History> history;
    @SerializedName("prefers")
    private Map<String, ?> prefers;

    public static Backup create() {
        Backup backup = new Backup();
        AppDatabase database = AppDatabase.get();
        database.runInTransaction(() -> {
            backup.setPrefers(new HashMap<>(Prefers.getPrefers().getAll()));
            backup.setSite(database.getSiteDao().findAll());
            backup.setLive(database.getLiveDao().findAll());
            backup.setKeep(database.getKeepDao().findAll());
            backup.setConfig(database.getConfigDao().findAll());
            backup.setHistory(database.getHistoryDao().findAll());
        });
        if (backup.isRestorableArchive()) {
            backup.tvImports = com.fingmi593.tv.TvSourceArchive.capture(backup.getConfig());
        }
        return backup;
    }

    public static Backup objectFrom(String json) {
        try {
            Gson gson = new GsonBuilder().setObjectToNumberStrategy(ToNumberPolicy.LAZILY_PARSED_NUMBER).create();
            Backup backup = gson.fromJson(json, Backup.class);
            return backup == null ? new Backup() : backup;
        } catch (Exception e) {
            return new Backup();
        }
    }

    private record ConfigKey(int type, String url) {}

    private static <T> boolean uniqueRows(List<T> rows, java.util.function.Function<T, String> key) {
        java.util.HashSet<String> seen = new java.util.HashSet<>();
        for (T row : rows) {
            if (row == null) return false;
            String id = key.apply(row);
            if (id == null || !seen.add(id)) return false;
        }
        return true;
    }

    public boolean isRestorableArchive() {
        if (config == null || config.isEmpty() || site == null || live == null ||
                keep == null || history == null || prefers == null) return false;
        // Config.update writes URL strings. A different type silently loses
        // the selected source when Prefers.getString falls back on cold start.
        for (int type = 0; type <= 2; type++) {
            String key = "config_" + type;
            if (prefers.containsKey(key) && !(prefers.get(key) instanceof String)) return false;
        }
        java.util.HashSet<Integer> ids = new java.util.HashSet<>();
        java.util.HashSet<ConfigKey> keys = new java.util.HashSet<>();
        for (Config row : config) {
            if (row == null || row.getId() <= 0 || row.getType() < 0 || row.getType() > 2 ||
                    row.getUrl() == null || row.getUrl().trim().isEmpty() ||
                    !ids.add(row.getId()) || !keys.add(new ConfigKey(row.getType(), row.getUrl()))) return false;
        }
        // Do not infer that a history/keep must have a strictly positive
        // catalog ID: local playback and historical records are legitimate.
        // The database's real primary keys, rather than display names, must
        // however be present and unique in a full archive.
        return uniqueRows(site, Site::getKey) && uniqueRows(live, Live::getName) &&
                uniqueRows(keep, Keep::getKey) && uniqueRows(history, History::getKey);
    }

    public void restore() {
        if (!isRestorableArchive()) throw new IllegalArgumentException("Invalid TV backup");
        com.fingmi593.tv.TvSourceArchive.restore(tvImports, getConfig(), getPrefers(), values -> {
            if (!isRestorableArchive()) throw new IllegalArgumentException("Conflicting restored sources");
            com.fingmi593.tv.TvRestorePreferences.run(values, this::restoreTables);
        });
    }

    private void restoreTables(Runnable commitPreferences) {
        AppDatabase database = AppDatabase.get();
        History.restoreHistoryStore(() -> database.runInTransaction(() -> {
            database.clearAllTables();
            database.getSiteDao().insertOrUpdate(getSite());
            database.getLiveDao().insertOrUpdate(getLive());
            database.getKeepDao().insertOrUpdate(getKeep());
            database.getConfigDao().insertOrUpdate(getConfig());
            database.getHistoryDao().insertOrUpdate(getHistory());
            commitPreferences.run();
        }));
    }

    public List<Site> getSite() {
        return site == null ? Collections.emptyList() : site;
    }

    public void setSite(List<Site> site) {
        this.site = site;
    }

    public List<Live> getLive() {
        return live == null ? Collections.emptyList() : live;
    }

    public void setLive(List<Live> live) {
        this.live = live;
    }

    public List<Keep> getKeep() {
        return keep == null ? Collections.emptyList() : keep;
    }

    public void setKeep(List<Keep> keep) {
        this.keep = keep;
    }

    public List<Config> getConfig() {
        return config == null ? Collections.emptyList() : config;
    }

    public void setConfig(List<Config> config) {
        this.config = config;
    }

    public List<History> getHistory() {
        return history == null ? Collections.emptyList() : history;
    }

    public void setHistory(List<History> history) {
        this.history = history;
    }

    public Map<String, ?> getPrefers() {
        return prefers == null ? new HashMap<>() : prefers;
    }

    public void setPrefers(Map<String, ?> prefers) {
        this.prefers = prefers;
    }

    @NonNull
    @Override
    public String toString() {
        return App.gson().toJson(this);
    }
}
