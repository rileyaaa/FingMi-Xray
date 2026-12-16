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
import java.io.IOException;
import java.util.List;

public class FileActivity extends BaseActivity implements FileAdapter.OnClickListener {

    private static final String STATE_DIRECTORY = "file_directory";
    private static final String STATE_SELECTION = "file_selection";

    private ActivityFileBinding mBinding;
    private FileAdapter mAdapter;
    private File dir;
    private List<File> entries = List.of();
    private String pendingDirectory;
    private String pendingSelection;

    private boolean isRoot() {
        return Path.root().equals(dir);
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityFileBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        if (savedInstanceState != null) {
            pendingDirectory = savedInstanceState.getString(STATE_DIRECTORY);
            pendingSelection = savedInstanceState.getString(STATE_SELECTION);
        }
        setRecyclerView();
        checkPermission();
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        // A second recreation may happen before the storage permission result arrives.
        String directory = dir == null ? pendingDirectory : dir.getPath();
        if (directory == null) return;
        outState.putString(STATE_DIRECTORY, directory);
        outState.putString(STATE_SELECTION, dir == null ? pendingSelection : selectedName());
    }

    private void setRecyclerView() {
        // Restore a file name, not a row number that may now point to another file.
        mBinding.recycler.setSaveFromParentEnabled(false);
        mBinding.recycler.setHasFixedSize(true);
        mBinding.recycler.setVerticalSpacing(ResUtil.dp2px(16));
        mBinding.recycler.setAdapter(mAdapter = new FileAdapter(this));
    }

    private void checkPermission() {
        PermissionUtil.requestFile(this, allGranted -> {
            if (dir != null || isFinishing() || isDestroyed()) return;
            String directory = pendingDirectory;
            String selection = pendingSelection;
            pendingDirectory = null;
            pendingSelection = null;
            File root = Path.root();
            if (!allGranted || directory == null || directory.isEmpty()) {
                update(root, null);
                return;
            }
            File requested = new File(directory);
            File restored = restoreDirectory(root, requested);
            update(restored, restored.equals(requested) ? selection : null);
        });
    }

    private static File restoreDirectory(File root, File requested) {
        if (!underRoot(root, requested)) return root;
        try {
            if (!underRoot(root.getCanonicalFile(), requested.getCanonicalFile())) return root;
            for (File folder = requested; !folder.equals(root); folder = folder.getParentFile()) {
                if (folder.isDirectory() && folder.canRead()) return folder;
            }
        } catch (IOException | SecurityException ignored) {
            return root;
        }
        return root;
    }

    private static boolean underRoot(File root, File folder) {
        for (File item = folder; item != null; item = item.getParentFile()) {
            if (item.equals(root)) return true;
        }
        return false;
    }

    private String selectedName() {
        int row = mBinding.recycler.getSelectedPosition();
        return row >= 0 && row < entries.size() ? entries.get(row).getName() : null;
    }

    private void update(File dir, String selection) {
        this.dir = dir;
        entries = Path.list(dir);
        mAdapter.addAll(entries);
        mBinding.progressLayout.showContent(true, entries.size());
        if (entries.isEmpty()) return;
        int selected = 0;
        for (int i = 0; selection != null && i < entries.size(); i++) {
            if (entries.get(i).getName().equals(selection)) {
                selected = i;
                break;
            }
        }
        mBinding.recycler.setSelectedPosition(selected);
    }

    @Override
    public void onItemClick(File file, boolean directory) {
        if (dir == null || isFinishing() || isDestroyed() || !dir.equals(file.getParentFile())) return;
        if (!file.canRead() || !(directory ? file.isDirectory() : file.isFile())) {
            update(dir, selectedName());
        } else if (directory) {
            update(file, null);
        } else {
            setResult(RESULT_OK, new Intent().setData(Uri.fromFile(file)));
            finish();
        }
    }

    @Override
    protected void onBackInvoked() {
        File parent = dir == null ? null : dir.getParentFile();
        if (parent == null || isRoot()) super.onBackInvoked();
        else update(parent, dir.getName());
    }
}
