package com.fongmi.android.tv.ui.activity;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

import androidx.annotation.NonNull;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.ActivityFileBinding;
import com.fongmi.android.tv.ui.adapter.FileAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.github.catvod.utils.Path;

import java.io.File;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public class FileActivity extends BaseActivity implements FileAdapter.OnClickListener {

    private static final String STATE_DIRECTORY = "file_directory";
    private static final String STATE_SELECTION = "file_selection";
    private static final String STATE_SELECTION_PATH = "file_selection_path";
    private static final String STATE_VOLUME = "file_volume";
    private static final String STATE_VOLUME_ROOT = "file_volume_root";

    private ActivityFileBinding mBinding;
    private FileAdapter mAdapter;
    private File dir;
    private List<File> entries = List.of();
    private DirectoryRows displayedRows;
    private TvFileTypeFilter fileTypes;
    private Map<File, TvStorageRoots.Volume> volumes = Map.of();
    private TvStorageRoots.Volume volume;
    private String pendingDirectory;
    private String pendingSelection;
    private String pendingSelectionPath;
    private String pendingVolume;
    private String pendingVolumeRoot;
    private boolean granted;
    private boolean permissionPending;
    private boolean resumed;
    private long watchEpoch;
    private Runnable stopWatching;

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityFileBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        fileTypes = TvFileTypeFilter.from(getIntent());
        if (savedInstanceState != null) {
            pendingDirectory = savedInstanceState.getString(STATE_DIRECTORY);
            pendingSelection = savedInstanceState.getString(STATE_SELECTION);
            pendingSelectionPath = savedInstanceState.getString(STATE_SELECTION_PATH);
            pendingVolume = savedInstanceState.getString(STATE_VOLUME);
            pendingVolumeRoot = savedInstanceState.getString(STATE_VOLUME_ROOT);
        }
        setRecyclerView();
        checkPermission();
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        String directory = dir == null ? pendingDirectory : dir.getPath();
        if (directory == null) return;
        outState.putString(STATE_DIRECTORY, directory);
        File selected = selectedFile();
        outState.putString(STATE_SELECTION, dir == null ? pendingSelection : selected == null ? null : selected.getName());
        outState.putString(STATE_SELECTION_PATH, dir == null ? pendingSelectionPath : selected == null ? null : selected.getPath());
        outState.putString(STATE_VOLUME, dir == null ? pendingVolume : volume == null ? null : volume.uuid());
        outState.putString(STATE_VOLUME_ROOT, dir == null ? pendingVolumeRoot : volume == null ? null : volume.root().getPath());
    }

    private void setRecyclerView() {
        // Restore the file's identity, not a row number that may now point to another file.
        mBinding.recycler.setSaveFromParentEnabled(false);
        mBinding.recycler.setHasFixedSize(true);
        mBinding.recycler.setVerticalSpacing(ResUtil.dp2px(16));
        mBinding.recycler.setAdapter(mAdapter = new FileAdapter(this));
    }

    private Map<File, TvStorageRoots.Volume> readVolumes() {
        return TvStorageRoots.read(this, Path.root(), granted);
    }

    private boolean awaitingPermission() {
        return permissionPending && dir == null && !isFinishing() && !isDestroyed();
    }

    private void checkPermission() {
        permissionPending = true;
        try {
            PermissionUtil.requestFile(this, this::awaitingPermission, this::resolvePermission,
                    () -> resolvePermission(false));
        } catch (RuntimeException failure) {
            // An initial permission check can also be refused synchronously.
            // Use the same limited display as a normal denial; never grant or retry.
            if (awaitingPermission()) resolvePermission(false);
            else if (!isFinishing() && !isDestroyed()) throw failure;
        }
    }

    private void resolvePermission(boolean allGranted) {
        if (!awaitingPermission()) return;
        permissionPending = false;
        granted = allGranted;
        volumes = readVolumes();
        String directory = pendingDirectory;
        String selection = pendingSelection;
        String selectionPath = pendingSelectionPath;
        String volumeId = pendingVolume;
        String volumePath = pendingVolumeRoot;
        pendingDirectory = pendingSelection = pendingSelectionPath = pendingVolume = pendingVolumeRoot = null;
        File root = Path.root();
        if (!granted || directory == null || directory.isEmpty()) {
            update(root, null, null);
        } else {
            File requested = new File(directory);
            TvStorageRoots.Volume restoredVolume = volumePath == null ? null : volumes.get(new File(volumePath));
            if (volumeId != null || volumePath != null) {
                if (restoredVolume != null && restoredVolume.uuid().equals(volumeId)) {
                    volume = restoredVolume;
                    root = volume.root();
                } else {
                    update(root, null, null);
                    watchVolumes();
                    return;
                }
            }
            File restored = restoreDirectory(root, requested);
            update(restored, restored.equals(requested) ? selection : null, restored.equals(requested) ? selectionPath : null);
        }
        watchVolumes();
    }

    private static File restoreDirectory(File root, File requested) {
        if (!TvStorageRoots.contains(root, requested)) return root;
        for (File folder = requested; !folder.equals(root); folder = folder.getParentFile()) {
            if (TvStorageRoots.readable(folder)) return folder;
        }
        return root;
    }

    private File selectedFile() {
        int row = mBinding.recycler.getSelectedPosition();
        return row >= 0 && row < entries.size() ? entries.get(row) : null;
    }

    private record DirectoryRows(List<File> files, Map<File, String> labels, Map<File, Boolean> directories) {}

    private DirectoryRows readRows(File dir) {
        Map<File, String> labels = new LinkedHashMap<>();
        List<File> files = new ArrayList<>();
        File root = volume == null ? Path.root() : volume.root();
        if (volume == null && dir.equals(root)) {
            for (TvStorageRoots.Volume removable : volumes.values()) {
                labels.put(removable.root(), removable.label());
                files.add(removable.root());
            }
        }
        if (TvStorageRoots.contains(root, dir)) {
            try {
                for (File child : Path.list(dir)) {
                    if (TvStorageRoots.contains(root, child) && !labels.containsKey(child)
                            && (child.isDirectory() || fileTypes.allows(child.getName()))) files.add(child);
                }
            } catch (SecurityException ignored) {
                // Storage can disappear while the directory is being listed.
            }
        }
        Map<File, Boolean> directories = new LinkedHashMap<>();
        for (File file : files) {
            try {
                directories.put(file, file.isDirectory());
            } catch (SecurityException ignored) {
                directories.put(file, false);
            }
        }
        return new DirectoryRows(List.copyOf(files), Map.copyOf(labels), Map.copyOf(directories));
    }

    private void update(File dir, String selection, String selectionPath) {
        showRows(dir, readRows(dir), selection, selectionPath);
    }

    private void refreshDirectory() {
        DirectoryRows fresh = readRows(dir);
        if (fresh.equals(displayedRows)) return;
        File selected = selectedFile();
        showRows(dir, fresh, null, selected == null ? null : selected.getPath());
    }

    private void showRows(File dir, DirectoryRows rows, String selection, String selectionPath) {
        this.dir = dir;
        displayedRows = rows;
        entries = rows.files();
        Map<File, String> labels = rows.labels();
        mAdapter.addAll(entries, labels);
        mBinding.progressLayout.showContent(true, entries.size());
        if (entries.isEmpty()) return;
        int selected = 0;
        for (int i = 0; i < entries.size(); i++) {
            if (selectionPath != null ? entries.get(i).getPath().equals(selectionPath)
                    : selection != null && !labels.containsKey(entries.get(i)) && entries.get(i).getName().equals(selection)) {
                selected = i;
                break;
            }
        }
        mBinding.recycler.setSelectedPosition(selected);
    }

    private boolean refreshVolumes() {
        Map<File, TvStorageRoots.Volume> fresh = readVolumes();
        if (volume != null) {
            TvStorageRoots.Volume mounted = fresh.get(volume.root());
            if (mounted == null || !mounted.uuid().equals(volume.uuid())) {
                volumes = fresh;
                volume = null;
                update(Path.root(), null, null);
                return false;
            }
            volume = mounted;
        }
        boolean changed = !fresh.equals(volumes);
        volumes = fresh;
        if (dir != null) {
            File root = volume == null ? Path.root() : volume.root();
            File restored = restoreDirectory(root, dir);
            if (!restored.equals(dir)) {
                update(restored, null, null);
                return false;
            }
            if (changed && volume == null && dir.equals(root)) {
                File selected = selectedFile();
                update(dir, null, selected == null ? null : selected.getPath());
                return false; // The old key must not select a different, newly displayed row.
            }
        }
        return true;
    }

    private void watchVolumes() {
        if (!resumed || !granted || stopWatching != null || isFinishing() || isDestroyed()) return;
        long epoch = ++watchEpoch;
        stopWatching = TvStorageRoots.observe(this, granted, () -> {
            if (resumed && watchEpoch == epoch && !isFinishing() && !isDestroyed() && refreshVolumes()) refreshDirectory();
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (dir != null && refreshVolumes()) refreshDirectory();
        watchVolumes();
    }

    @Override
    protected void onPause() {
        resumed = false;
        watchEpoch++;
        Runnable stop = stopWatching;
        stopWatching = null;
        if (stop != null) stop.run();
        super.onPause();
    }

    @Override
    public void onItemClick(File file, boolean directory) {
        if (dir == null || !resumed || isFinishing() || isDestroyed() || !refreshVolumes() || !entries.contains(file)) return;
        File root = volume == null ? Path.root() : volume.root();
        TvStorageRoots.Volume removable = volume == null && dir.equals(root) ? volumes.get(file) : null;
        if (removable != null && directory && TvStorageRoots.readable(removable.root())) {
            volume = removable;
            update(volume.root(), null, null);
            return;
        }
        if (!dir.equals(file.getParentFile()) || !TvStorageRoots.contains(root, file)) return;
        if (!directory && !fileTypes.allows(file.getName()) || !readableSelection(file, directory)) {
            update(dir, null, file.getPath());
        } else if (directory) {
            update(file, null, null);
        } else {
            setResult(RESULT_OK, new Intent().setData(Uri.fromFile(file)));
            finish();
        }
    }

    private static boolean readableSelection(File file, boolean directory) {
        try {
            return file.canRead() && (directory ? file.isDirectory() : file.isFile());
        } catch (SecurityException ignored) {
            return false;
        }
    }

    @Override
    protected void onBackInvoked() {
        if (dir == null) {
            super.onBackInvoked();
            return;
        }
        if (!refreshVolumes()) return;
        if (volume != null && dir.equals(volume.root())) {
            File selected = volume.root();
            volume = null;
            update(Path.root(), null, selected.getPath());
            return;
        }
        File parent = dir.getParentFile();
        if (parent == null || Path.root().equals(dir)) super.onBackInvoked();
        else update(parent, null, dir.getPath());
    }
}
