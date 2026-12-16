package com.fongmi.android.tv.ui.dialog;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.media3.common.DiscMenuController;
import androidx.media3.common.MediaEdition;
import androidx.media3.common.Player;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.DialogEditionBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
import com.fongmi.android.tv.ui.adapter.EditionAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;

import java.util.List;
import java.util.Objects;

public final class EditionDialog extends BaseBottomSheetDialog {

    private DialogEditionBinding binding;
    private Choices choices;
    private DiscMenuController disc;
    private final DiscMenuController.Listener discListener = new DiscMenuController.Listener() {
        @Override
        public void onMediaEditionsChanged(List<MediaEdition> editions) {
            Choices shown = choices;
            if (shown != null && shown.manager().getDiscMenuController() == disc) bindPlayer(shown.manager());
        }
    };

    private record Choices(PlayerManager manager, Player player, @Nullable String playbackId, long attempt) {}

    public static EditionDialog create() {
        return new EditionDialog();
    }

    public void show(FragmentActivity activity) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof EditionDialog) return;
        show(manager, null);
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return binding = DialogEditionBinding.inflate(inflater, container, false);
    }

    @Override
    protected void initView() {
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(true);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        binding.title.setText(R.string.dialog_select_edition);
        PlaybackDialog.observe(this, this::bindPlayer);
    }

    private void bindPlayer(@Nullable PlayerManager manager) {
        if (binding == null) return;
        if (manager == null || manager.isReleased()) {
            choices = null;
            observeDisc(null);
            binding.recycler.setAdapter(null);
            binding.recycler.setVisibility(View.GONE);
            return;
        }
        Choices shown = new Choices(manager, manager.getPlayer(), manager.getPlaybackId(), manager.getPlaybackAttempt());
        choices = shown;
        observeDisc(manager.getDiscMenuController());
        EditionAdapter adapter = new EditionAdapter(item -> selectEdition(shown, item)).addAll(manager.getCurrentMediaEditions());
        binding.recycler.setAdapter(adapter);
        boolean empty = adapter.getItemCount() == 0;
        binding.recycler.setVisibility(empty ? View.GONE : View.VISIBLE);
        if (!empty) binding.recycler.scrollToPosition(adapter.getSelected());
    }

    private void observeDisc(@Nullable DiscMenuController next) {
        if (disc == next) return;
        if (disc != null) disc.detach(discListener);
        disc = next;
        if (disc != null) disc.observe(discListener);
    }

    private void selectEdition(Choices shown, MediaEdition edition) {
        if (binding == null || choices != shown) return;
        PlayerManager manager = shown.manager();
        if (!PlaybackDialog.isCurrentPlayer(this, manager) ||
                !((PlaybackActivity) requireActivity()).ownsNativeTrackSelection(manager) ||
                getParentFragmentManager().isStateSaved()) return;
        // The manager may already be displaying a different title list without a new LiveData value.
        if (manager.getPlayer() != shown.player() || !Objects.equals(manager.getPlaybackId(), shown.playbackId()) ||
                manager.getPlaybackAttempt() != shown.attempt() ||
                manager.getDiscMenuController() != disc || !manager.getCurrentMediaEditions().contains(edition)) {
            bindPlayer(manager);
            return;
        }
        choices = null;
        manager.selectEdition(edition);
        dismiss();
    }

    @Override
    public void onDestroyView() {
        choices = null;
        observeDisc(null);
        if (binding != null) binding.recycler.setAdapter(null);
        binding = null;
        super.onDestroyView();
    }
}
