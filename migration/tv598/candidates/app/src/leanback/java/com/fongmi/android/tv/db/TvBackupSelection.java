package com.fongmi.android.tv.db;

import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;

import java.io.File;

/** A displayed ordinary backup occurrence, not merely its reused daily pathname. */
public final class TvBackupSelection {

    private record Stamp(long device, long inode, long bytes, long modifiedSeconds,
                         long changedSeconds, long modifiedMillis) {}

    private final File file;
    private final long revision;
    private final Stamp stamp;

    private TvBackupSelection(File file, long revision, Stamp stamp) {
        this.file = file;
        this.revision = revision;
        this.stamp = stamp;
    }

    static TvBackupSelection capture(File file, long revision) {
        File path = file.getAbsoluteFile();
        Stamp stamp = stat(path);
        return stamp == null ? null : new TvBackupSelection(path, revision, stamp);
    }

    private static Stamp stat(File file) {
        try {
            StructStat value = Os.lstat(file.getAbsolutePath());
            if (!OsConstants.S_ISREG(value.st_mode)) return null;
            return new Stamp(value.st_dev, value.st_ino, value.st_size, value.st_mtime,
                    value.st_ctime, file.lastModified());
        } catch (ErrnoException | SecurityException e) {
            return null;
        }
    }

    boolean matches(long currentRevision) {
        return revision == currentRevision && stamp.equals(stat(file));
    }

    File file() {
        return file;
    }

    public String name() {
        return file.getName();
    }
}
