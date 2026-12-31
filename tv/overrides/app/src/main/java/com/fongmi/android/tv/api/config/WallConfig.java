package com.fongmi.android.tv.api.config;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.media.MediaMetadataRetriever;

import com.bumptech.glide.Glide;
import com.bumptech.glide.load.engine.DiskCacheStrategy;
import com.fongmi.android.tv.App;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.UrlUtil;
import com.github.catvod.net.Download;
import com.github.catvod.utils.Path;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.util.function.BooleanSupplier;
import com.github.catvod.utils.Prefers;
import com.fongmi.android.tv.db.AppDatabase;

public class WallConfig extends BaseConfig {

    private static final String TAG = WallConfig.class.getSimpleName();

    private boolean manualSelection;
    private volatile Config acceptedWallpaper;

    public static WallConfig get() {
        return Loader.INSTANCE;
    }

    public static String getUrl() {
        return get().getConfig().getUrl();
    }

    public static String getDesc() {
        return get().getConfig().getDesc();
    }

    public static void load(Config config, Callback callback) {
        get().config(config).loadOwned(config, callback);
    }

    /** A user-selected custom wallpaper becomes visible only after its file is accepted. */
    public static void selectCustom(Config selected, Callback callback) {
        WallConfig wall = get();
        if (selected.isEmpty()) {
            wall.clearCustom(callback);
            return;
        }
        wall.changeLoadSelection(() -> {
            wall.config(selected);
            wall.manualSelection = true;
            try {
                wall.loadOwned(selected, callback);
            } finally {
                wall.manualSelection = false;
            }
        });
    }

    /** The normal built-in selection wins over a pending custom import. */
    public void selectBuiltIn() {
        changeLoadSelection(() -> {
            cancel();
            restoreAcceptedWallpaper();
            Setting.putWall(Setting.getWall() == 4 ? 1 : Setting.getWall() + 1);
            Setting.putWallType(0);
        });
        ConfigEvent.wall();
    }

    private void clearCustom(Callback callback) {
        callback.start();
        try {
            changeLoadSelection(() -> {
                cancel();
                Config prior = getConfig();
                int mode = Setting.getWall(), type = Setting.getWallType();
                boolean had = Prefers.getPrefers().contains("config_2");
                String pref = Prefers.getString("config_2");
                try {
                    if (mode == 0) Setting.putWall(1);
                    Setting.putWallType(0);
                    AppDatabase.get().runInTransaction(() -> {
                        if (!prior.isEmpty()) Config.delete(prior.getUrl(), WALL);
                        Prefers.put("config_2", "");
                    });
                    acceptedWallpaper = Config.create(WALL).url("");
                    restoreAcceptedWallpaper();
                } catch (RuntimeException failure) {
                    try {
                        Setting.putWall(mode);
                        Setting.putWallType(type);
                        if (had) Prefers.put("config_2", pref);
                        else Prefers.remove("config_2");
                        restoreAcceptedWallpaper();
                    } catch (RuntimeException rollback) { failure.addSuppressed(rollback); }
                    throw failure;
                }
            });
            ConfigEvent.wall();
            callback.success();
        } catch (RuntimeException failure) {
            callback.error(ResUtil.getString(com.fongmi.android.tv.R.string.error_config_get));
        }
    }

    @Override
    public Config getConfig() {
        Config accepted = acceptedWallpaper;
        return accepted == null ? defaultConfig() : accepted;
    }

    private void restoreAcceptedWallpaper() {
        this.config = getConfig();
        this.sync = !config.isEmpty() && config.getUrl().equals(VodConfig.get().getWall());
    }

    @Override
    protected boolean persistCompletedSelection() {
        return false; // Published with the validated wallpaper pair.
    }

    public WallConfig init() {
        Config saved = defaultConfig();
        changeLoadSelection(() -> {
            acceptedWallpaper = saved;
            restoreAcceptedWallpaper();
        });
        return this;
    }

    public WallConfig config(Config config) {
        changeLoadSelection(() -> {
            this.config = config;
            if (!config.isEmpty()) this.sync = config.getUrl().equals(VodConfig.get().getWall());
        });
        return this;
    }

    public void load() {
        if (sync) return;
        load(new Callback());
    }

    @Override
    protected String getTag() {
        return TAG;
    }

    @Override
    protected Config defaultConfig() {
        // An explicit ordinary clear wins over other unselected history on
        // cold start. Existing installations without that preference keep
        // the latest saved wallpaper selection.
        return Prefers.getPrefers().contains("config_2") && Prefers.getString("config_2").isEmpty()
                ? Config.create(WALL).url("") : Config.wall();
    }

    @Override
    protected void postEvent() {
        super.postEvent();
        ConfigEvent.wall();
    }

    @Override
    protected void load(Config config) throws Throwable {
        prepareWallpaper(config, loadOwner(), false, false);
    }

    @Override
    protected void loadSynchronously(Config config, BooleanSupplier current) throws Throwable {
        prepareWallpaper(config, current, false, false);
    }

    @Override
    protected NoticeLoad noticeLoad() {
        boolean activateCustom = manualSelection;
        return (config, current) -> {
            prepareWallpaper(config, current, activateCustom, true);
            return null;
        };
    }

    private void prepareWallpaper(Config config, BooleanSupplier current, boolean activateCustom, boolean persist) throws Throwable {
        if (config.isEmpty()) return; // no custom source is an ordinary built-in selection
        File parent = Path.wall(0).getAbsoluteFile().getParentFile();
        if (parent == null || !parent.equals(Path.wallCache().getAbsoluteFile().getParentFile()))
            throw new IOException("Invalid wallpaper destination");
        File source = null, preview = null;
        try {
            source = File.createTempFile("tv-wall-source-", ".tmp", parent);
            preview = File.createTempFile("tv-wall-preview-", ".tmp", parent);
            checkUrl(config.getUrl(), source);
            setSnapshot(source, preview);
            String mimeType = getImageMimeType(source);
            int type = "image/gif".equals(mimeType) ? 1 : mimeType == null && isVideo(source) ? 2 : 0;
            File acceptedSource = source;
            File acceptedPreview = preview;
            publishLoad(current, () -> {
                try {
                    replaceWallpaper(acceptedSource, acceptedPreview, type, activateCustom, config, persist);
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
                return null;
            });
        } catch (Throwable failure) {
            if (current.getAsBoolean() && !Thread.currentThread().isInterrupted()) {
                publishLoad(current, () -> {
                    restoreAcceptedWallpaper();
                    return null;
                });
            }
            throw failure;
        } finally {
            if (preview != null) preview.delete();
            if (source != null) source.delete();
        }
    }

    private void replaceWallpaper(File source, File preview, int type, boolean activateCustom, Config selected, boolean persist) throws IOException {
        File image = Path.wallCache(), media = Path.wall(0);
        File oldImage = null, oldMedia = null;
        boolean imageAttempted = false, mediaAttempted = false;
        boolean keepImageBackup = false, keepMediaBackup = false;
        int oldMode = Setting.getWall(), oldType = Setting.getWallType();
        boolean hadPref = Prefers.getPrefers().contains("config_2");
        String oldPref = Prefers.getString("config_2");
        try {
            oldImage = backupWallpaperFile(image);
            oldMedia = backupWallpaperFile(media);
            imageAttempted = true;
            Path.move(preview, image);
            mediaAttempted = true;
            Path.move(source, media);
            // Automatic source refresh may prepare a custom cache but must
            // never replace the explicitly selected built-in image.
            if (activateCustom || oldMode == 0) Setting.putWallType(type);
            if (activateCustom) Setting.putWall(0);
            if (persist) persistWallpaperSelection(selected);
            acceptedWallpaper = selected;
        } catch (IOException | RuntimeException failed) {
            if (mediaAttempted) {
                try { restoreWallpaperFile(media, oldMedia); }
                catch (IOException | RuntimeException restore) { keepMediaBackup = true; failed.addSuppressed(restore); }
            }
            if (imageAttempted) {
                try { restoreWallpaperFile(image, oldImage); }
                catch (IOException | RuntimeException restore) { keepImageBackup = true; failed.addSuppressed(restore); }
            }
            try {
                Setting.putWall(oldMode);
                Setting.putWallType(oldType);
                if (persist) {
                    if (hadPref) Prefers.put("config_2", oldPref);
                    else Prefers.remove("config_2");
                }
            } catch (RuntimeException restore) { failed.addSuppressed(restore); }
            throw failed;
        } finally {
            if (oldImage != null && !keepImageBackup) oldImage.delete();
            if (oldMedia != null && !keepMediaBackup) oldMedia.delete();
        }
    }

    private void persistWallpaperSelection(Config selected) {
        // Keep a real row ID for active history protection, including a newly
        // validated source. Never insert the provisional row before decode.
        AppDatabase.get().runInTransaction(() -> {
            if (selected.getId() == 0) {
                for (Config row : Config.getAll(WALL)) {
                    if (!selected.getUrl().equals(row.getUrl())) continue;
                    selected.setId(row.getId());
                    if (selected.getName() == null || selected.getName().isEmpty()) selected.name(row.getName());
                    break;
                }
                if (selected.getId() == 0) selected.insert();
                if (selected.getId() <= 0) throw new IllegalStateException("Wallpaper row not saved");
            }
            selected.update();
        });
    }

    private File backupWallpaperFile(File file) throws IOException {
        if (!file.exists()) return null;
        if (!file.isFile()) throw new IOException("Invalid wallpaper destination");
        File backup = File.createTempFile("tv-wall-previous-", ".tmp", file.getAbsoluteFile().getParentFile());
        try {
            Path.writeAtomically(backup, file);
            return backup;
        } catch (IOException | RuntimeException failure) {
            backup.delete();
            throw failure;
        }
    }

    private void restoreWallpaperFile(File target, File backup) throws IOException {
        if (backup == null) Path.deleteIfExists(target);
        else Path.move(backup, target);
    }

    @Override
    protected boolean isLoaded() {
        return false;
    }

    private void checkUrl(String url, File file) throws Throwable {
        if (url.startsWith("file")) Path.writeAtomically(file, Path.local(url));
        else Download.create(UrlUtil.convert(url), file).tag(TAG).get();
        if (!Path.exists(file)) throw new FileNotFoundException();
    }

    private void setSnapshot(File file, File preview) throws Throwable {
        Bitmap bitmap = Glide.with(App.get()).asBitmap().frame(0).load(file).override(ResUtil.getScreenWidth(), ResUtil.getScreenHeight()).skipMemoryCache(true).diskCacheStrategy(DiskCacheStrategy.NONE).submit().get();
        try (FileOutputStream fos = new FileOutputStream(preview)) {
            if (!bitmap.compress(Bitmap.CompressFormat.JPEG, 100, fos))
                throw new IOException("Unable to prepare wallpaper preview");
            fos.getFD().sync();
        } finally {
            bitmap.recycle();
        }
    }

    private boolean isVideo(File file) {
        try (MediaMetadataRetriever retriever = new MediaMetadataRetriever()) {
            retriever.setDataSource(file.getAbsolutePath());
            return "yes".equalsIgnoreCase(retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_HAS_VIDEO));
        } catch (Exception e) {
            return false;
        }
    }

    public static String getImageMimeType(File file) {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(file.getAbsolutePath(), options);
        return options.outWidth > 0 && options.outHeight > 0 ? options.outMimeType : null;
    }

    private static class Loader {
        static volatile WallConfig INSTANCE = new WallConfig();
    }
}
