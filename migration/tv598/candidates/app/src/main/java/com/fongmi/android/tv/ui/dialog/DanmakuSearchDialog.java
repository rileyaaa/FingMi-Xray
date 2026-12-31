package com.fongmi.android.tv.ui.dialog;

import static android.view.View.GONE;
import static android.view.View.VISIBLE;

import android.app.Dialog;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.media3.common.MediaMetadata;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.DanmakuApi;
import com.fongmi.android.tv.bean.Danmaku;
import com.fongmi.android.tv.databinding.DialogDanmakuSearchBinding;
import com.fongmi.android.tv.databinding.ViewPlaybackSearchBinding;
import com.fongmi.android.tv.impl.DanmakuListener;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.fongmi.android.tv.ui.adapter.DanmakuAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.fongmi.android.tv.utils.Notify;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Util;
import com.google.android.material.sidesheet.SideSheetDialog;

import java.util.List;
import java.util.Objects;

public final class DanmakuSearchDialog extends BaseBottomSheetDialog implements DanmakuAdapter.OnClickListener, DanmakuListener {

    private final DanmakuApi api = new DanmakuApi();
    private final DanmakuAdapter adapter;
    private DialogDanmakuSearchBinding binding;
    private PlayerManager player;
    private String playbackId;
    private String searchEndpoint;
    private okhttp3.Call.Factory playbackCalls;
    private boolean inputsInitialized;

    public DanmakuSearchDialog() {
        this.adapter = new DanmakuAdapter(this);
    }

    public static DanmakuSearchDialog create() {
        return new DanmakuSearchDialog();
    }

    public void show(FragmentActivity activity) {
        TvPlaybackSheetLaunch.enqueue(activity, DanmakuSearchDialog.class,
                fragment -> fragment instanceof DanmakuSearchDialog, () -> this, () -> {});
    }

    @Override
    public void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (savedInstanceState == null) return;
        inputsInitialized = savedInstanceState.getBoolean("inputsInitialized");
        playbackId = savedInstanceState.getString("playbackId");
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putBoolean("inputsInitialized", inputsInitialized);
        outState.putString("playbackId", playbackId);
    }

    @NonNull
    @Override
    public Dialog onCreateDialog(@Nullable Bundle savedInstanceState) {
        Dialog dialog = super.onCreateDialog(savedInstanceState);
        Window window = dialog.getWindow();
        if (window != null) window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN | WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        return dialog;
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return binding = DialogDanmakuSearchBinding.inflate(inflater, container, false);
    }

    @Override
    protected boolean usesSideSheet() {
        return PlaybackDialog.usesSideSheet(requireActivity());
    }

    @Override
    protected void initView() {
        if (requireDialog() instanceof SideSheetDialog) binding.recycler.setMaxHeight(0);
        binding.recycler.setAdapter(adapter);
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(false);
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        binding.searchBar.searchButton.setContentDescription(getText(R.string.dialog_action_search_danmaku));
        binding.searchBar.searchSource.setContentDescription(getText(R.string.dialog_action_search_settings));
        binding.searchBar.searchSource.setImageResource(R.drawable.ic_action_setting);
        PlaybackDialog.observe(this, this::bindPlayer);
    }

    private void bindPlayer(PlayerManager player) {
        if (this.player != null && this.player != player) {
            clearResults();
            inputsInitialized = false;
        }
        this.player = player;
        if (player == null) { playbackCalls = null; return; }
        if (!inputsInitialized) bindSearchInputs();
        else checkSearchPlayback();
    }

    private void bindSearchInputs() {
        playbackId = player.getPlaybackId();
        playbackCalls = player.getScopedPlaybackCalls();
        MediaMetadata metadata = player.getMetadata();
        ViewPlaybackSearchBinding searchBar = binding.searchBar;
        searchBar.keyword.setText(metadata == null ? null : metadata.title);
        searchBar.keyword.setSelection(searchBar.keyword.length());
        searchBar.episode.setText(metadata == null ? null : metadata.artist);
        searchBar.episode.setSelection(searchBar.episode.length());
        inputsInitialized = true;
    }

    @Override
    protected void initEvent() {
        ViewPlaybackSearchBinding searchBar = binding.searchBar;
        searchBar.searchButton.setOnClickListener(view -> search());
        searchBar.searchSource.setOnClickListener(view -> onSetting());
        searchBar.keyword.setOnEditorActionListener((view, actionId, event) -> onSearchAction(actionId));
        searchBar.episode.setOnEditorActionListener((view, actionId, event) -> onSearchAction(actionId));
    }

    private boolean onSearchAction(int actionId) {
        if (actionId != EditorInfo.IME_ACTION_SEARCH) return false;
        search();
        return true;
    }

    @Override
    public void onItemClick(Danmaku item) {
        if (binding == null || binding.recycler.getAdapter() != adapter || !binding.recycler.isAttachedToWindow()
                || !binding.recycler.isShown() || !binding.recycler.isEnabled() || !binding.recycler.hasWindowFocus()
                || !adapter.containsItem(item) || !checkSearchEndpoint()) return;
        DanmakuApi.cancelAutomaticSearch();
        player.setDanmaku(item);
        dismiss();
    }

    private String getKeyword() {
        return binding.searchBar.keyword.getText().toString().trim();
    }

    private void onSetting() {
        Util.hideKeyboard(binding.searchBar.keyword);
        DanmakuApiDialog.show(this);
    }

    private void showProgress() {
        binding.recycler.setVisibility(GONE);
        binding.progress.setVisibility(VISIBLE);
    }

    private void showResults(boolean empty) {
        binding.progress.setVisibility(GONE);
        binding.recycler.setVisibility(empty ? GONE : VISIBLE);
        if (!empty) binding.recycler.requestFocus();
    }

    private void search() {
        if (!checkSearchPlayback()) return;
        String keyword = getKeyword();
        if (keyword.isEmpty()) {
            clearResults();
            return;
        }
        String endpoint = DanmakuSetting.getEffectiveApiUrl();
        if (TextUtils.isEmpty(endpoint)) {
            if (searchEndpoint != null) clearResults();
            onSetting();
            return;
        }
        String episode = binding.searchBar.episode.getText().toString().trim();
        Util.hideKeyboard(binding.searchBar.keyword);
        searchEndpoint = endpoint;
        adapter.clear();
        showProgress();
        api.searchAt(endpoint, keyword, episode, playbackCalls, this::onSuccess, this::onError);
    }

    @Override
    public void setDanmakuApi(String url) {
        DanmakuSetting.putApiUrl(url);
        String endpoint = DanmakuSetting.getEffectiveApiUrl();
        if (searchEndpoint != null && !searchEndpoint.equals(endpoint)) clearResults();
        if (binding != null && !TextUtils.isEmpty(endpoint)) search();
    }

    private void onSuccess(List<Danmaku> items) {
        if (!checkSearchEndpoint()) return;
        adapter.addAll(items);
        showResults(items.isEmpty());
        if (items.isEmpty()) Notify.show(R.string.error_empty);
    }

    private void onError(Exception e) {
        if (!checkSearchEndpoint()) return;
        showResults(true);
        Notify.show(e instanceof java.net.SocketTimeoutException ? R.string.error_play_timeout : R.string.error_play_url);
    }

    private boolean checkSearchEndpoint() {
        if (!checkSearchPlayback() || searchEndpoint == null) return false;
        if (searchEndpoint.equals(DanmakuSetting.getEffectiveApiUrl())) return true;
        // A reply or row from the old provider cannot act on the current playback.
        clearResults();
        return false;
    }

    private boolean checkSearchPlayback() {
        if (!PlaybackDialog.ownsSearchPlayback(this, player)) return false;
        if (isCurrentPlayback()) return true;
        clearResults();
        bindSearchInputs();
        return false;
    }

    private boolean isCurrentPlayback() {
        return Objects.equals(playbackId, player.getPlaybackId()) && playbackCalls == player.getScopedPlaybackCalls();
    }

    private void clearResults() {
        searchEndpoint = null;
        api.cancel();
        adapter.clear();
        if (binding != null) showResults(true);
    }

    @Override
    public void onDestroyView() {
        searchEndpoint = null;
        api.cancel();
        binding.recycler.setAdapter(null);
        adapter.clear();
        binding = null;
        player = null;
        playbackCalls = null;
        super.onDestroyView();
    }
}
