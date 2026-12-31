package com.fongmi.android.tv.db;

import android.util.Log;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Backup;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.utils.Formatters;
import com.github.catvod.utils.Archive;
import com.github.catvod.utils.Path;
import com.github.catvod.utils.Task;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

public final class BackupManager {

    private static final String TAG = BackupManager.class.getSimpleName();
    private static final int MAX_BACKUPS = 7;
    private static final java.util.concurrent.atomic.AtomicLong backupRevision = new java.util.concurrent.atomic.AtomicLong();
    private static final String BACKUP_EXTENSION = ".tv";
    private static final String LEGACY_BACKUP_PREFIX = "tv-";
    private static final String LEGACY_BACKUP_SUFFIX = ".bk.gz";

    public static void backup() {
        backup(new Callback());
    }

    public static void backup(Callback callback) {
        Task.executeSerial(() -> {
            boolean success;
            try {
                success = save();
            } catch (RuntimeException error) {
                Log.w(TAG, "Backup save failed (" + error.getClass().getSimpleName() + ")");
                success = false;
            }
            post(callback, success);
            if (success) trim();
        });
    }

    public static void restore(File file, Callback callback) {
        Task.executeSerial(() -> {
            boolean restored;
            try {
                restored = restore(file);
            } catch (RuntimeException error) {
                // Backup contents may be present in the exception message.
                Log.w(TAG, "Backup restore failed (" + error.getClass().getSimpleName() + ")");
                restored = false;
            }
            post(callback, restored);
        });
    }

    public static List<TvBackupSelection> getSelections() {
        List<File> files = getFiles();
        long revision = backupRevision.get();
        List<TvBackupSelection> selections = new ArrayList<>();
        for (File file : files) {
            TvBackupSelection selection = TvBackupSelection.capture(file, revision);
            if (selection != null) selections.add(selection);
        }
        return selections;
    }

    public static void restoreSelection(TvBackupSelection selection, Callback callback) {
        Task.executeSerial(() -> {
            boolean restored = false;
            try {
                if (selection != null && selection.matches(backupRevision.get())) restored = restoreArchive(selection.file(), selection);
            } catch (RuntimeException error) {
                Log.w(TAG, "Backup restore failed (" + error.getClass().getSimpleName() + ")");
            }
            post(callback, restored);
        });
    }

    public static void deleteSelection(TvBackupSelection selection, Callback callback) {
        Task.executeSerial(() -> {
            boolean deleted = false;
            try {
                if (selection != null && selection.matches(backupRevision.get())) {
                    Path.deleteIfExists(selection.file());
                    deleted = !selection.file().exists();
                    if (deleted) backupRevision.incrementAndGet();
                }
            } catch (IOException | RuntimeException error) {
                Log.w(TAG, "Backup delete failed (" + error.getClass().getSimpleName() + ")");
            }
            post(callback, deleted);
        });
    }

    public static List<File> getFiles() {
        List<File> backups = new ArrayList<>(Path.list(Path.backup()));
        backups.removeIf(file -> !file.isFile() || !file.getName().endsWith(BACKUP_EXTENSION));
        for (File file : Path.list(Path.tv())) if (isUnmigratedLegacy(file)) backups.add(file);
        backups.sort(Comparator.comparingLong(File::lastModified).reversed());
        return backups;
    }

    private static boolean save() {
        Backup backup = Backup.create();
        File file = new File(Path.backup(), LocalDate.now().format(Formatters.DATE) + BACKUP_EXTENSION);
        if (!backup.isRestorableArchive()) return false;
        byte[] payload = backup.toString().getBytes(StandardCharsets.UTF_8);
        boolean saved = payload.length <= MAX_ARCHIVE_BYTES && !Thread.currentThread().isInterrupted()
                && Archive.gzipCompress(payload, file);
        if (saved) backupRevision.incrementAndGet();
        return saved;
    }

    private static boolean restore(File file) {
        return restoreArchive(file, null);
    }

    private static boolean restoreArchive(File file, TvBackupSelection selection) {
        Backup backup = Backup.objectFrom(readArchive(file));
        boolean valid = backup.isRestorableArchive();
        if (valid) VodConfig.restoreSourceState(() -> {
            // Decoding and waiting on source locks can outlive the displayed occurrence.
            if (Thread.currentThread().isInterrupted()
                    || (selection != null && !selection.matches(backupRevision.get()))) {
                throw new java.util.concurrent.CancellationException();
            }
            backup.restore();
        });
        return valid;
    }

    private static final int MAX_ARCHIVE_BYTES = 32 * 1024 * 1024;

    private static String readArchive(File file) {
        try (var input = new java.util.zip.GZIPInputStream(new java.io.BufferedInputStream(new java.io.FileInputStream(file)));
             var out = new java.io.ByteArrayOutputStream()) {
            byte[] chunk = new byte[32768];
            int n;
            while ((n = input.read(chunk)) != -1) {
                if (Thread.currentThread().isInterrupted() || n > MAX_ARCHIVE_BYTES - out.size()) return "";
                out.write(chunk, 0, n);
            }
            return StandardCharsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString();
        } catch (IOException invalid) {
            return "";
        }
    }

    private static void post(Callback callback, boolean success) {
        App.post(success ? callback::success : callback::error);
    }

    private static void trim() {
        migrate();
        getFiles().stream().skip(MAX_BACKUPS).forEach(Path::clear);
    }

    private static void migrate() {
        for (File file : Path.list(Path.tv())) if (isLegacy(file)) migrate(file);
    }

    private static boolean isLegacy(File file) {
        String name = file.getName();
        return file.isFile() && name.startsWith(LEGACY_BACKUP_PREFIX) && name.endsWith(LEGACY_BACKUP_SUFFIX);
    }

    private static void migrate(File file) {
        File target = getMigrationTarget(file);
        if (target.exists()) return;
        try {
            Path.move(file, target);
        } catch (IOException e) {
            Log.w(TAG, "Unable to migrate backup file=" + file, e);
        }
    }

    private static boolean isUnmigratedLegacy(File file) {
        return isLegacy(file) && !getMigrationTarget(file).exists();
    }

    private static File getMigrationTarget(File file) {
        String name = file.getName();
        String date = name.substring(LEGACY_BACKUP_PREFIX.length(), name.length() - LEGACY_BACKUP_SUFFIX.length());
        return new File(Path.backup(), date + BACKUP_EXTENSION);
    }
}
