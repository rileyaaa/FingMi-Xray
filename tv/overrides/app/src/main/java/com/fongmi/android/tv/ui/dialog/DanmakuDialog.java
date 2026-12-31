package com.fongmi.android.tv.ui.dialog;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.bean.Danmaku;
import com.fongmi.android.tv.databinding.DialogDanmakuBinding;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.fongmi.android.tv.ui.adapter.DanmakuAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.fongmi.android.tv.utils.FileChooser;
import com.fongmi.android.tv.utils.FileUtil;

public final class DanmakuDialog extends BaseBottomSheetDialog implements DanmakuAdapter.OnClickListener {

    private DialogDanmakuBinding binding;
    private PlayerManager player;
    private DanmakuMenu menuOwner;
    private Object rowsOwner;

    private record DanmakuMenu(PlayerManager manager, androidx.media3.common.Player engine,
                               String document, String playback, long attempt) {
        boolean matches(PlayerManager current) {
            return current != null && manager == current && engine == current.getPlayer()
                    && document.equals(current.getDocumentId()) && playback.equals(current.getPlaybackId())
                    && attempt == current.getPlaybackAttempt();
        }
    }
    private final PlaybackDialog.DocumentTarget picker = new PlaybackDialog.DocumentTarget();
    private Uri pendingDanmaku;

    public static DanmakuDialog create() {
        return new DanmakuDialog();
    }

    public void show(FragmentActivity activity) {
        TvPlaybackSheetLaunch.enqueue(activity, DanmakuDialog.class,
                fragment -> fragment instanceof DanmakuDialog, () -> this, () -> {});
    }

    @Override
    public void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        picker.restore(savedInstanceState);
        if (savedInstanceState != null) pendingDanmaku = savedInstanceState.getParcelable("danmaku");
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        picker.save(outState);
        outState.putParcelable("danmaku", pendingDanmaku);
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return binding = DialogDanmakuBinding.inflate(inflater, container, false);
    }

    @Override
    protected void initView() {
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(true);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        PlaybackDialog.observe(this, this::bindPlayer);
    }

    private void bindPlayer(PlayerManager player) {
        this.player = player;
        rowsOwner = null;
        DialogDanmakuBinding render = binding;
        if (render == null || player == null) return;
        if (menuOwner == null && PlaybackDialog.isCurrentPlayer(this, player)) {
            var engine = player.getPlayer();
            String document = player.getDocumentId(), playback = player.getPlaybackId();
            if (engine != null && document != null && playback != null) {
                menuOwner = new DanmakuMenu(player, engine, document, playback, player.getPlaybackAttempt());
                for (View button : menuButtons(render)) {
                    button.cancelPendingInputEvents();
                    button.setPressed(false);
                }
            }
        }
        boolean matching = menuOwner != null && menuOwner.matches(player);
        for (View button : menuButtons(render)) {
            if (button.isEnabled() != matching) {
                button.cancelPendingInputEvents();
                button.setPressed(false);
                button.setEnabled(matching);
            }
        }
        if (!matching) {
            render.recycler.setVisibility(View.GONE);
            // A picker return already has its own document target; keep its
            // ordinary same-document return/recreation behavior unchanged.
            applyPendingDanmaku();
            return;
        }
        Object rowOwner = new Object();
        rowsOwner = rowOwner;
        var displayed = new PlaybackDialog.DocumentTarget();
        displayed.begin(this, player);
        DanmakuAdapter adapter = new DanmakuAdapter(item -> {
            if (rowsOwner != rowOwner || !ownsDanmakuMenu(render, player)) return;
            if (displayed.consume(player)) onItemClick(item);
            else bindPlayer(player);
        });
        binding.recycler.setAdapter(adapter.addAll(player.getDanmakus()));
        binding.recycler.scrollToPosition(adapter.getSelected());
        binding.recycler.setVisibility(adapter.getItemCount() == 0 ? View.GONE : View.VISIBLE);
        binding.search.setVisibility(player.getMetadata() == null || TextUtils.isEmpty(DanmakuSetting.getEffectiveApiUrl()) ? View.GONE : View.VISIBLE);
        applyPendingDanmaku();
    }

    @Override
    protected void initEvent() {
        bindMenuAction(binding.search, this::onSearch);
        bindMenuAction(binding.choose, this::onChoose);
        bindMenuAction(binding.setting, this::onSetting);
        bindMenuAction(binding.content, this::onContent);
    }

    private View[] menuButtons(DialogDanmakuBinding render) {
        return new View[] {render.search, render.choose, render.setting, render.content};
    }

    private void bindMenuAction(View button, View.OnClickListener action) {
        DialogDanmakuBinding render = binding;
        button.setOnClickListener(view -> {
            if (view == button && view.isAttachedToWindow() && view.isShown() && view.isEnabled()
                    && ownsDanmakuMenu(render, player)) action.onClick(view);
        });
    }

    private boolean ownsDanmakuMenu(DialogDanmakuBinding render, PlayerManager current) {
        return render != null && binding == render && player == current && menuOwner != null
                && menuOwner.matches(current) && PlaybackDialog.ownsSearchPlayback(this, current);
    }

    private void onSearch(View view) {
        FragmentActivity activity = requireActivity();
        dismissNow();
        DanmakuSearchDialog.create().show(activity);
    }

    private void onContent(View view) {
        FragmentActivity activity = requireActivity();
        dismissNow();
        PlaybackContentDialog.create().type(PlaybackContentDialog.DANMAKU).show(activity);
    }

    private void onChoose(View view) {
        PlayerManager target = player;
        if (pendingDanmaku != null || !picker.beginLocalPicker(this, target)) return;
        try {
            FileChooser.from(launcher).show(new String[]{"text/*"});
        } catch (android.content.ActivityNotFoundException | IllegalStateException e) {
            picker.cancelLocalPicker();
            com.fongmi.android.tv.utils.Notify.show(com.fongmi.android.tv.R.string.error_file_open);
            return;
        }
        if (PlaybackDialog.isCurrentPlayer(this, target) && picker.matchesLocalPicker(target)) target.pause();
    }

    private void onSetting(View view) {
        DanmakuSettingDialog.create().show(getActivity());
        dismiss();
    }

    @Override
    public void onItemClick(Danmaku item) {
        if (item == null || !ownsDanmakuMenu(binding, player)
                || player.getDanmakus().stream().noneMatch(current -> current == item)) return;
        player.toggleDanmaku(item);
        dismiss();
    }

    private final ActivityResultLauncher<Intent> launcher = registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), this::onLocalPickerResult);

    private void onLocalPickerResult(androidx.activity.result.ActivityResult result) {
        if (!picker.hasLocalPicker() || pendingDanmaku != null) return;
        if (!isAdded()) {
            picker.cancelLocalPicker();
            return;
        }
        // FileChooser.getUri delivers synchronously only for its existing
        // accepted file result. Cancel/empty/invalid results retire the request
        // without changing that URI validation or permission contract.
        boolean[] accepted = {false};
        FileChooser.getUri(result, uri -> {
            accepted[0] = true;
            setDanmaku(uri);
        });
        if (!accepted[0]) picker.cancelLocalPicker();
    }

    private void setDanmaku(Uri uri) {
        if (!isAdded()) return;
        pendingDanmaku = uri;
        applyPendingDanmaku();
    }

    private void applyPendingDanmaku() {
        if (pendingDanmaku == null || !PlaybackDialog.isCurrentPlayer(this, player)) return;
        Uri uri = pendingDanmaku;
        pendingDanmaku = null;
        if (!picker.consume(player)) return;
        player.setPickedDanmaku(FileUtil.getDisplayName(uri), uri);
        dismiss();
    }

    @Override
    public void onDestroyView() {
        rowsOwner = null;
        menuOwner = null;
        binding = null;
        player = null;
        super.onDestroyView();
    }
}
