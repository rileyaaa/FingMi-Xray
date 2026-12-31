package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.View;
import android.view.WindowManager;

import androidx.appcompat.app.AlertDialog;
import androidx.lifecycle.Lifecycle;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.BuildConfig;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.api.config.WallConfig;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.History;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.databinding.ActivitySettingBinding;
import com.fongmi.android.tv.databinding.ViewProgressBinding;
import com.fongmi.android.tv.db.BackupManager;
import com.fongmi.android.tv.db.TvBackupSelection;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.impl.ConfigListener;
import com.fongmi.android.tv.impl.LiveListener;
import com.fongmi.android.tv.impl.SiteListener;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.adapter.DohAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.dialog.ConfigDialog;
import com.fongmi.android.tv.ui.dialog.DohDialog;
import com.fongmi.android.tv.ui.dialog.HistoryDialog;
import com.fongmi.android.tv.ui.dialog.LiveDialog;
import com.fongmi.android.tv.ui.dialog.RestoreDialog;
import com.fongmi.android.tv.ui.dialog.SiteDialog;
import com.fongmi.android.tv.ui.dialog.TvPhoneInput;
import com.fongmi.android.tv.utils.FileUtil;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.github.catvod.bean.Doh;
import com.github.catvod.net.OkHttp;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

import org.greenrobot.eventbus.EventBus;
import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.io.File;
import java.util.List;

public class SettingActivity extends BaseActivity implements ConfigListener, SiteListener, LiveListener, DohDialog.Listener, RestoreDialog.Listener {

    private ActivitySettingBinding mBinding;
    private String[] size;
    private long cacheSizeRevision;
    private final Object[] fileConfigOwner = new Object[3];
    private Object backupStorageOwner;
    private Object sourceUiOwner;
    private History.StoreAccess sourceUiStore;
    private int sourceUiType = -1;
    private AlertDialog sourceProgress;
    private boolean sourceCacheRefreshPending;

    private Runnable cancelXrayMeasurement;

    @Override
    protected void onPause() {
        if (cancelXrayMeasurement != null) cancelXrayMeasurement.run();
        super.onPause();
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (sourceCacheRefreshPending) {
            sourceCacheRefreshPending = false;
            setCacheText();
        }
    }

    @Override
    protected void onStop() {
        retireSourceProgress();
        super.onStop();
    }

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, SettingActivity.class));
    }

    private String getDohName() {
        Doh saved = Doh.objectFrom(Setting.getDoh());
        List<Doh> choices = VodConfig.get().getDoh();
        int index = DohAdapter.findEffectiveSelection(choices, saved);
        if (index >= 0) return choices.get(index).getName();
        // An old catalog's resolver can still be saved even though it is no longer offered.
        if (!saved.getName().isEmpty()) return saved.getName();
        return getString(saved.getUrl().isEmpty() ? R.string.none : R.string.yes);
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivitySettingBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        mBinding.vod.requestFocus();
        mBinding.vodUrl.setText(VodConfig.getDesc());
        mBinding.liveUrl.setText(LiveConfig.getDesc());
        mBinding.wallUrl.setText(WallConfig.getDesc());
        mBinding.versionText.setText(BuildConfig.VERSION_NAME);
        setCacheText();
        setOtherText();
    }

    private void setOtherText() {
        mBinding.dohText.setText(getDohName());
        mBinding.incognitoText.setText(Setting.getSwitch(Setting.isIncognito()));
        mBinding.sizeText.setText((size = ResUtil.getStringArray(R.array.select_size))[PlayerSetting.getSize()]);
    }

    private void setCacheText() {
        long revision = ++cacheSizeRevision;
        FileUtil.getCacheSize(new Callback() {
            @Override
            public void success(String result) {
                // A size read started before clearing the cache can complete last.
                if (revision == cacheSizeRevision && !isFinishing() && !isDestroyed()) mBinding.cacheText.setText(result);
            }
        });
    }

    @Override
    protected void initEvent() {
        mBinding.vod.setOnClickListener(this::onVod);
        mBinding.doh.setOnClickListener(this::setDoh);
        mBinding.live.setOnClickListener(this::onLive);
        mBinding.wall.setOnClickListener(this::onWall);
        mBinding.size.setOnClickListener(this::setSize);
        mBinding.cache.setOnClickListener(this::onCache);
        mBinding.backup.setOnClickListener(this::onBackup);
        mBinding.player.setOnClickListener(this::onPlayer);
        mBinding.module.setOnClickListener(view -> ModuleActivity.start(this));
        mBinding.restore.setOnClickListener(this::onRestore);
        mBinding.fingmiXray.setOnClickListener(view -> cancelXrayMeasurement =
                com.fingmi593.tv.TvXraySettings.open(this, () -> new com.fingmi593.tv.TvLatencyService.Request(this),
                        () -> getLifecycle().getCurrentState() == androidx.lifecycle.Lifecycle.State.RESUMED,
                        new TvPhoneInput(this)));
        mBinding.vod.setOnLongClickListener(this::onVodEdit);
        mBinding.vodHome.setOnClickListener(this::onVodHome);
        mBinding.live.setOnLongClickListener(this::onLiveEdit);
        mBinding.liveHome.setOnClickListener(this::onLiveHome);
        mBinding.wall.setOnLongClickListener(this::onWallEdit);
        mBinding.incognito.setOnClickListener(this::setIncognito);
        mBinding.vodHistory.setOnClickListener(this::onVodHistory);
        mBinding.liveHistory.setOnClickListener(this::onLiveHistory);
        mBinding.wallDefault.setOnClickListener(this::setWallDefault);
        mBinding.wallRefresh.setOnClickListener(this::setWallRefresh);
        mBinding.wallRefresh.setOnLongClickListener(this::onWallHistory);
    }

    @Override
    public void setConfig(Config config) {
        int type = config.getType();
        if (type < 0 || type >= fileConfigOwner.length || isFinishing() || isDestroyed()) return;
        Object request = new Object();
        fileConfigOwner[type] = request;
        if (!config.getUrl().startsWith("file")) {
            fileConfigOwner[type] = null;
            load(config);
            return;
        }
        History.StoreAccess store = History.captureStoreAccess();
        java.util.function.BooleanSupplier current = () -> fileConfigOwner[type] == request
                && store.isCurrent() && !isFinishing() && !isDestroyed();
        Runnable failed = () -> {
            if (!current.getAsBoolean()) return;
            fileConfigOwner[type] = null;
            Notify.show(R.string.error_file_open);
        };
        try {
            PermissionUtil.requestFile(this, current, granted -> {
                if (!current.getAsBoolean()) return;
                fileConfigOwner[type] = null;
                if (granted) load(config);
                else Notify.show(R.string.error_file_open);
            }, failed);
        } catch (RuntimeException failure) {
            if (current.getAsBoolean()) failed.run();
            else throw failure;
        }
    }

    private void load(Config config) {
        switch (config.getType()) {
            case 0:
                VodConfig.load(config, getCallback(0));
                break;
            case 1:
                LiveConfig.load(config, getCallback(1));
                break;
            case 2:
                WallConfig.selectCustom(config, getCallback(2));
                break;
        }
    }

    private boolean sourceUiVisible() {
        return !isFinishing() && !isDestroyed()
                && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED);
    }

    private boolean ownsSourceProgress(Object owner) {
        return sourceUiOwner == owner && sourceUiStore != null && sourceUiStore.isCurrent() && sourceUiVisible();
    }

    private void retireSourceProgress() {
        sourceUiOwner = null;
        sourceUiStore = null;
        sourceUiType = -1;
        AlertDialog dialog = sourceProgress;
        sourceProgress = null;
        if (dialog != null && dialog.isShowing()) dialog.dismiss();
    }

    private Callback getCallback(int type) {
        // Source loads can complete independently. Only their foreground feedback
        // is exclusive: a retired load cannot dismiss a newer or unrelated dialog.
        retireSourceProgress();
        Object owner = new Object();
        History.StoreAccess store = History.captureStoreAccess();
        sourceUiOwner = owner;
        sourceUiStore = store;
        sourceUiType = type;
        return new Callback() {
            private boolean started;
            private boolean complete;

            @Override
            public void start() {
                if (started || complete || !ownsSourceProgress(owner)) return;
                started = true;
                ViewProgressBinding binding = ViewProgressBinding.inflate(getLayoutInflater());
                AlertDialog dialog = new MaterialAlertDialogBuilder(SettingActivity.this)
                        .setView(binding.getRoot()).create();
                sourceProgress = dialog;
                try {
                    if (dialog.getWindow() != null) dialog.getWindow().setBackgroundDrawableResource(android.R.color.transparent);
                    dialog.show();
                } catch (WindowManager.BadTokenException ignored) {
                    // The Activity's window can go away while a request is starting;
                    // this does not cancel or change the actual source selection.
                    retireSourceProgress();
                }
            }

            @Override
            public void success() {
                if (complete) return;
                complete = true;
                if (!store.isCurrent()) return;
                if (ownsSourceProgress(owner)) retireSourceProgress();
                if (sourceUiVisible()) setCacheText();
                else if (!isFinishing() && !isDestroyed()) sourceCacheRefreshPending = true;
            }

            @Override
            public void error(String msg) {
                if (complete) return;
                complete = true;
                if (!ownsSourceProgress(owner)) return;
                retireSourceProgress();
                Notify.show(msg);
            }
        };
    }

    @Override
    public void setSite(Site item) {
        VodConfig.get().setHome(item);
    }

    @Override
    public void setLive(Live item) {
        LiveConfig.get().setHome(item);
    }

    private void onVod(View view) {
        ConfigDialog.create().vod().show(this);
    }

    private void onLive(View view) {
        ConfigDialog.create().live().show(this);
    }

    private void onWall(View view) {
        ConfigDialog.create().wall().show(this);
    }

    private boolean onVodEdit(View view) {
        ConfigDialog.create().vod().edit().show(this);
        return true;
    }

    private boolean onLiveEdit(View view) {
        ConfigDialog.create().live().edit().show(this);
        return true;
    }

    private boolean onWallEdit(View view) {
        ConfigDialog.create().wall().edit().show(this);
        return true;
    }

    private void onVodHome(View view) {
        SiteDialog.create().action().show(this);
    }

    private void onLiveHome(View view) {
        LiveDialog.create().action().show(this);
    }

    private void onVodHistory(View view) {
        HistoryDialog.create().vod().show(this);
    }

    private void onLiveHistory(View view) {
        HistoryDialog.create().live().show(this);
    }

    private void onPlayer(View view) {
        SettingPlayerActivity.start(this);
    }

    private void setWallDefault(View view) {
        fileConfigOwner[2] = null;
        if (sourceUiType == 2) retireSourceProgress();
        WallConfig.get().selectBuiltIn();
    }

    private void setWallRefresh(View view) {
        fileConfigOwner[2] = null;
        WallConfig.selectCustom(WallConfig.get().getConfig(), getCallback(2));
    }

    private boolean onWallHistory(View view) {
        HistoryDialog.create().wall().show(this);
        return true;
    }

    private void setIncognito(View view) {
        Setting.putIncognito(!Setting.isIncognito());
        mBinding.incognitoText.setText(Setting.getSwitch(Setting.isIncognito()));
    }

    private void setSize(View view) {
        int index = (PlayerSetting.getSize() + 1) % size.length;
        mBinding.sizeText.setText(size[index]);
        PlayerSetting.putSize(index);
        RefreshEvent.size();
    }

    private void setDoh(View view) {
        DohDialog.show(this);
    }

    @Override
    public void setDoh(Doh doh) {
        OkHttp.dns().setDoh(doh);
        Setting.putDoh(doh.toString());
        mBinding.dohText.setText(doh.getName());
    }

    private void onCache(View view) {
        FileUtil.clearCache(new Callback() {
            @Override
            public void success() {
                setCacheText();
            }
        });
    }

    private void onBackup(View view) {
        withBackupStorage(() -> BackupManager.backup(new Callback() {
            @Override
            public void success() {
                Notify.show(R.string.backup_success);
            }

            @Override
            public void error() {
                Notify.show(R.string.backup_fail);
            }
        }));
    }

    private void onRestore(View view) {
        withBackupStorage(() -> RestoreDialog.create().show(this));
    }

    private void withBackupStorage(Runnable action) {
        // Settings may stop while the system permission screen is open.
        // Only the latest command for this store may act when it returns.
        Object request = new Object();
        backupStorageOwner = request;
        History.StoreAccess store = History.captureStoreAccess();
        java.util.function.BooleanSupplier current = () -> backupStorageOwner == request
                && store.isCurrent() && !isFinishing() && !isDestroyed();
        Runnable failed = () -> {
            if (!current.getAsBoolean()) return;
            backupStorageOwner = null;
            Notify.show(R.string.backup_restore_storage_required);
        };
        try {
            PermissionUtil.requestFile(this, current, granted -> {
                if (!current.getAsBoolean()) return;
                backupStorageOwner = null;
                // On Android 11+, the settings screen can finish without granting all-files access.
                boolean allowed = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R ? Environment.isExternalStorageManager() : granted;
                if (allowed) action.run();
                else Notify.show(R.string.backup_restore_storage_required);
            }, failed);
        } catch (RuntimeException failure) {
            if (current.getAsBoolean()) failed.run();
            else throw failure;
        }
    }

    @Override
    public void restoreBackup(TvBackupSelection item) {
        // The user's new restore command supersedes ordinary file choices
        // that are still waiting for a system permission result. Do this on
        // the UI thread before queuing the asynchronous restore.
        backupStorageOwner = null;
        java.util.Arrays.fill(fileConfigOwner, null);
        retireSourceProgress();
        BackupManager.restoreSelection(item, new RestoreCallback());
    }

    public enum RestoreRefresh {
        SETTINGS, CACHE
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRestoreRefresh(RestoreRefresh event) {
        if (isFinishing() || isDestroyed()) return;
        if (event == RestoreRefresh.SETTINGS) {
            // A fresh source may already have been selected after the store
            // was replaced. Retire only feedback belonging to its predecessor.
            if (sourceUiStore != null && !sourceUiStore.isCurrent()) retireSourceProgress();
            setOtherText();
        } else setCacheText();
    }

    private static final class RestoreCallback extends Callback {

        @Override
        public void success() {
            Notify.show(R.string.restore_success);
            EventBus.getDefault().post(RestoreRefresh.SETTINGS);
            // This can finish after Settings is recreated or closed. Reload without an Activity dialog.
            VodConfig.get().init().load(new Callback() {
                @Override
                public void success() {
                    EventBus.getDefault().post(RestoreRefresh.CACHE);
                }

                @Override
                public void error(String msg) {
                    Notify.show(msg);
                }
            });
            LiveConfig.get().init().load();
            WallConfig.get().init().load();
        }

        @Override
        public void error() {
            Notify.show(R.string.restore_fail);
        }
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onConfigEvent(ConfigEvent event) {
        if (event.type() != ConfigEvent.Type.COMMON) return;
        mBinding.vodUrl.setText(VodConfig.getDesc());
        mBinding.liveUrl.setText(LiveConfig.getDesc());
        mBinding.wallUrl.setText(WallConfig.getDesc());
    }

}
