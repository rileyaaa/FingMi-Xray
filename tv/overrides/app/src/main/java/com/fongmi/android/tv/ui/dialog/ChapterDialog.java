package com.fongmi.android.tv.ui.dialog;

import android.app.Dialog;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.media3.common.MediaChapter;
import androidx.media3.common.Player;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogChapterBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
import com.fongmi.android.tv.ui.adapter.ChapterAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;

import java.util.List;

public final class ChapterDialog extends BaseBottomSheetDialog implements ChapterAdapter.OnClickListener {

    private static final String ARG_RETAIN_ON_REJECTION = "retain_on_rejection";

    private DialogChapterBinding binding;
    private PlayerManager player;
    private Object chapterRowsOwner;

    public static ChapterDialog create() {
        return new ChapterDialog();
    }

    public ChapterDialog retainOnRejectedSelection() {
        Bundle args = new Bundle(1);
        args.putBoolean(ARG_RETAIN_ON_REJECTION, true);
        setArguments(args);
        return this;
    }

    private boolean retainsOnRejectedSelection() {
        Bundle args = getArguments();
        return args != null && args.getBoolean(ARG_RETAIN_ON_REJECTION);
    }

    public void show(FragmentActivity activity) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof ChapterDialog) return;
        show(manager, null);
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return binding = DialogChapterBinding.inflate(inflater, container, false);
    }

    @Override
    protected void initView() {
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(true);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        binding.title.setText(R.string.dialog_select_chapter);
        PlaybackDialog.observe(this, this::bindPlayer);
    }

    private void bindPlayer(PlayerManager player) {
        this.player = player;
        chapterRowsOwner = null;
        if (player == null) return;
        bindChapters(player.getCurrentMediaChapters());
    }

    private void bindChapters(List<MediaChapter> chapters) {
        ChapterAdapter adapter;
        if (retainsOnRejectedSelection()) {
            Object owner = new Object();
            chapterRowsOwner = owner;
            adapter = new ChapterAdapter(item -> {
                if (chapterRowsOwner == owner) onItemClick(item);
            });
        } else adapter = new ChapterAdapter(this);
        binding.recycler.setAdapter(adapter.addAll(chapters));
        binding.recycler.scrollToPosition(adapter.getSelected());
        binding.recycler.setVisibility(adapter.getItemCount() == 0 ? View.GONE : View.VISIBLE);
    }

    @Override
    public void onItemClick(MediaChapter item) {
        PlayerManager selectedPlayer = player;
        if (!PlaybackDialog.isCurrentPlayer(this, selectedPlayer)) return;
        if (!retainsOnRejectedSelection()) {
            selectedPlayer.selectChapter(item);
            dismiss();
            return;
        }
        if (!ownsTvChapterView(selectedPlayer)) return;
        if (selectedPlayer.selectChapter(item)) {
            dismissTvChapters();
            return;
        }
        if (!ownsTvChapterView(selectedPlayer)) return;
        List<MediaChapter> current = selectedPlayer.getCurrentMediaChapters();
        if (current.isEmpty()) {
            // Loading, ads, or unavailable metadata commands may temporarily hide chapters.
            if (hasSettledChapterCatalog(selectedPlayer.getPlayer())) dismissTvChapters();
        } else if (current.stream().noneMatch(row -> row.sameEntry(item))) {
            // Refresh stale rows, but never turn the old click into a seek on the new list.
            bindChapters(current);
        }
    }

    private void dismissTvChapters() {
        chapterRowsOwner = null;
        dismiss();
    }

    private boolean ownsTvChapterView(PlayerManager selectedPlayer) {
        Dialog dialog = getDialog();
        return binding != null && dialog != null && dialog.isShowing()
                && PlaybackDialog.isCurrentPlayer(this, selectedPlayer)
                && ((PlaybackActivity) requireActivity()).ownsNativeTrackSelection(selectedPlayer);
    }

    private static boolean hasSettledChapterCatalog(Player engine) {
        if (engine == null || !engine.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                || !engine.isCommandAvailable(Player.COMMAND_GET_TRACKS)
                || engine.getCurrentMediaItem() == null || engine.isPlayingAd()) return false;
        int state = engine.getPlaybackState();
        return state == Player.STATE_READY || state == Player.STATE_ENDED;
    }

    @Override
    public void onDestroyView() {
        chapterRowsOwner = null;
        binding = null;
        player = null;
        super.onDestroyView();
    }
}
