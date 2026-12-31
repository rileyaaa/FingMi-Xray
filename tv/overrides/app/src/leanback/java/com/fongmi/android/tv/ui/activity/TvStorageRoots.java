package com.fongmi.android.tv.ui.activity;

import android.content.Context;
import android.os.Build;
import android.os.Environment;
import android.os.storage.StorageManager;
import android.os.storage.StorageVolume;

import androidx.annotation.RequiresApi;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Set;
import java.util.Map;

/** Only the OS's presently mounted, already authorized removable shared storage. */
final class TvStorageRoots {

    record Volume(File root, String uuid, String label) {}

    private TvStorageRoots() {}

    static Map<File, Volume> read(Context context, File primary, boolean granted) {
        if (!granted || Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return Map.of();
        return Api30.read(context, primary);
    }

    static boolean contains(File root, File file) {
        if (!under(root, file)) return false;
        try {
            return under(root.getCanonicalFile(), file.getCanonicalFile());
        } catch (IOException | SecurityException ignored) {
            return false;
        }
    }

    private static boolean under(File root, File file) {
        for (File parent = file; parent != null; parent = parent.getParentFile()) {
            if (root.equals(parent)) return true;
        }
        return false;
    }

    static boolean readable(File directory) {
        try {
            return directory.isDirectory() && directory.canRead();
        } catch (SecurityException ignored) {
            return false;
        }
    }

    static Runnable observe(Context context, boolean granted, Runnable changed) {
        if (!granted || Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return null;
        return Api30.observe(context, changed);
    }

    @RequiresApi(30)
    private static final class Api30 {
        static Map<File, Volume> read(Context context, File primary) {
            Map<File, Volume> roots = new LinkedHashMap<>();
            try {
                if (!Environment.isExternalStorageManager()) return Map.of();
                List<Volume> found = new ArrayList<>();
                StorageManager manager = context.getSystemService(StorageManager.class);
                if (manager == null) return Map.of();
                for (StorageVolume volume : manager.getStorageVolumes()) {
                    if (volume.isPrimary() || !volume.isRemovable()) continue;
                    String state = volume.getState();
                    if (!Environment.MEDIA_MOUNTED.equals(state) && !Environment.MEDIA_MOUNTED_READ_ONLY.equals(state)) continue;
                    File root = volume.getDirectory();
                    String uuid = volume.getUuid();
                    if (root == null || !root.isAbsolute() || uuid == null || uuid.isEmpty()
                            || !readable(root) || !Environment.isExternalStorageManager(root)) continue;
                    // Never invent a mount path or introduce an alias for primary/another listed volume.
                    File canonical = root.getCanonicalFile();
                    File primaryCanonical = primary.getCanonicalFile();
                    if (under(primaryCanonical, canonical) || under(canonical, primaryCanonical)) continue;
                    String description = volume.getDescription(context);
                    String name = root.getName();
                    String label = description == null || description.isEmpty() || description.equals(name)
                            ? name : description + " · " + name;
                    found.add(new Volume(root, uuid, label));
                }
                Set<File> ambiguous = new HashSet<>();
                for (int i = 0; i < found.size(); i++) {
                    Volume left = found.get(i);
                    File canonical = left.root().getCanonicalFile();
                    for (int k = i + 1; k < found.size(); k++) {
                        Volume right = found.get(k);
                        File other = right.root().getCanonicalFile();
                        if (left.uuid().equals(right.uuid()) || under(other, canonical) || under(canonical, other)) {
                            ambiguous.add(left.root());
                            ambiguous.add(right.root());
                        }
                    }
                }
                for (Volume item : found) if (!ambiguous.contains(item.root())) roots.put(item.root(), item);
            } catch (IOException | SecurityException | IllegalArgumentException ignored) {
                // A platform/media transition is not a reason to guess at other paths.
                return Map.of();
            }
            return roots;
        }

        static Runnable observe(Context context, Runnable changed) {
            try {
                StorageManager manager = context.getSystemService(StorageManager.class);
                if (manager == null || !Environment.isExternalStorageManager()) return null;
                StorageManager.StorageVolumeCallback callback = new StorageManager.StorageVolumeCallback() {
                    @Override
                    public void onStateChanged(StorageVolume volume) {
                        changed.run();
                    }
                };
                manager.registerStorageVolumeCallback(context.getMainExecutor(), callback);
                return () -> {
                    try {
                        manager.unregisterStorageVolumeCallback(callback);
                    } catch (IllegalArgumentException | SecurityException ignored) {
                    }
                };
            } catch (IllegalArgumentException | SecurityException ignored) {
                return null;
            }
        }
    }
}
