package com.fongmi.android.tv.ui.dialog;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.annotation.StringRes;
import androidx.core.view.OneShotPreDrawListener;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.media3.common.C;
import androidx.media3.common.ColorInfo;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Player;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.ui.DefaultTrackNameProvider;
import androidx.media3.ui.TrackNameProvider;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Sub;
import com.fongmi.android.tv.bean.Track;
import com.fongmi.android.tv.bean.Url;
import com.fongmi.android.tv.databinding.DialogTrackBinding;
import com.fongmi.android.tv.playback.vod.VodPlaybackController;
import com.fongmi.android.tv.player.PlayerManager;
import com.fongmi.android.tv.player.track.TrackUtil;
import com.fongmi.android.tv.ui.activity.PlaybackActivity;
import com.fongmi.android.tv.ui.activity.VideoActivity;
import com.fongmi.android.tv.ui.adapter.TrackAdapter;
import com.fongmi.android.tv.ui.custom.SpaceItemDecoration;
import com.fongmi.android.tv.utils.FileChooser;
import com.fongmi.android.tv.utils.FileUtil;
import com.fongmi.android.tv.utils.ResUtil;
import com.fongmi.android.tv.utils.Util;

import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;

public final class TrackDialog extends BaseBottomSheetDialog implements Player.Listener {

    private final TrackNameProvider provider;
    private DialogTrackBinding binding;
    @Nullable private DialogTrackBinding pendingTrackFocus;
    private PlayerManager player;
    @Nullable private PinnedRows pinnedRows;
    @Nullable private TrackActions trackActions;
    @Nullable private Player observedPlayer;
    private final PlaybackDialog.DocumentTarget picker = new PlaybackDialog.DocumentTarget();
    private Uri pendingSubtitle;
    private final PlaybackDialog.DocumentTarget ordinarySubtitlePicker = new PlaybackDialog.DocumentTarget();
    private Uri pendingOrdinarySubtitle;
    private int type;

    public TrackDialog() {
        this.provider = new DefaultTrackNameProvider(App.get().getResources());
    }

    public static TrackDialog create() {
        return new TrackDialog();
    }

    public TrackDialog type(int type) {
        Bundle arguments = new Bundle();
        arguments.putInt("type", type);
        setArguments(arguments);
        return this;
    }

    @Override
    public void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        picker.restore(savedInstanceState);
        type = requireArguments().getInt("type");
        if (savedInstanceState != null) pendingSubtitle = savedInstanceState.getParcelable("subtitle");
        if (savedInstanceState != null) {
            ordinarySubtitlePicker.restore(savedInstanceState.getBundle("ordinarySubtitleTarget"));
            pendingOrdinarySubtitle = savedInstanceState.getParcelable("ordinarySubtitle");
        }
    }

    @Override
    public void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        picker.save(outState);
        outState.putParcelable("subtitle", pendingSubtitle);
        Bundle ordinary = new Bundle();
        ordinarySubtitlePicker.save(ordinary);
        outState.putBundle("ordinarySubtitleTarget", ordinary);
        outState.putParcelable("ordinarySubtitle", pendingOrdinarySubtitle);
    }

    public void show(FragmentActivity activity) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof TrackDialog) return;
        showNow(manager, null);
    }

    private boolean hasSetting() {
        return type == C.TRACK_TYPE_AUDIO || type == C.TRACK_TYPE_VIDEO || type == C.TRACK_TYPE_TEXT;
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return binding = DialogTrackBinding.inflate(inflater, container, false);
    }

    @Override
    protected void initView() {
        binding.recycler.addItemDecoration(new SpaceItemDecoration(1, 16));
        PlaybackDialog.observe(this, this::bindPlayer);
    }

    private void bindPlayer(PlayerManager player) {
        stopObservingPlayer();
        this.player = player;
        pinnedRows = null;
        if (player == null) return;
        if (Util.isLeanback() && trackActions == null) {
            // A visible TV menu stays attached to the first playback it was opened for.
            var guard = PlaybackDialog.captureSubtitleSettings(this, player);
            trackActions = new TrackActions(guard, guard.optical() ? player.getDocumentId() : null,
                    guard.optical() ? player.getPlaybackId() : null, guard.optical() ? player.getPlaybackAttempt() : 0);
        }
        if (Util.isLeanback() && !ownsTrackActions(binding)) {
            dismissAllowingStateLoss();
            return;
        }
        setRecyclerView(true);
        int actionVisibility = type == C.TRACK_TYPE_TEXT && player.isVod() ? View.VISIBLE : View.GONE;
        binding.search.setVisibility(actionVisibility);
        binding.choose.setVisibility(actionVisibility);
        binding.setting.setVisibility(hasSetting() ? View.VISIBLE : View.GONE);
        binding.setting.setContentDescription(getString(getSettingText()));
        binding.content.setVisibility(type == C.TRACK_TYPE_TEXT ? View.VISIBLE : View.GONE);
        binding.translate.setContentDescription(getText(type == C.TRACK_TYPE_AUDIO ? R.string.translation_current_audio : R.string.translation_current_subtitles));
        binding.title.setText(ResUtil.getStringArray(R.array.select_track)[type - 1]);
        updateTranslationVisibility();
        observePlayer();
        applyPendingSubtitle();
        applyPendingOrdinarySubtitle();
    }

    private boolean isTranslationTrackType() {
        return type == C.TRACK_TYPE_TEXT || type == C.TRACK_TYPE_AUDIO;
    }

    private void observePlayer() {
        if (player.isReleased()) return;
        observedPlayer = player.getPlayer();
        observedPlayer.addListener(this);
    }

    private void stopObservingPlayer() {
        if (observedPlayer != null) observedPlayer.removeListener(this);
        observedPlayer = null;
    }

    @Override
    public void onEvents(Player source, Player.Events events) {
        if (source != observedPlayer || !events.containsAny(Player.EVENT_TRACKS_CHANGED,
                Player.EVENT_TRACK_SELECTION_PARAMETERS_CHANGED, Player.EVENT_PLAYBACK_STATE_CHANGED,
                Player.EVENT_TIMELINE_CHANGED, Player.EVENT_MEDIA_ITEM_TRANSITION)) return;
        if (type == C.TRACK_TYPE_TEXT || type == C.TRACK_TYPE_AUDIO) updateTranslationVisibility();
        refreshPinnedInventory(source);
    }

    private void refreshPinnedInventory(@Nullable Player source) {
        if (source == null || source != observedPlayer) return;
        PinnedRows rows = pinnedRows;
        if (rows == null || !isPinnedRender(rows) || !rows.guard().isCurrent() || matchesPinnedInventory(rows)) return;
        DialogTrackBinding render = binding;
        // Player listeners can run during layout or while a row click is still dispatching.
        render.recycler.post(() -> {
            if (source != observedPlayer || binding != render || !isPinnedRender(rows) ||
                    !rows.guard().isCurrent() || matchesPinnedInventory(rows) || !rows.guard().isCurrent()) return;
            setRecyclerView(render.recycler.hasFocus() || render.getRoot().isFocused());
        });
    }

    private void updateTranslationVisibility() {
        if (binding == null || player == null) return;
        boolean visible = TrackTranslationDialog.canShow(player, type);
        boolean restoreFocus = !visible && binding.translate.hasFocus();
        binding.translate.setVisibility(visible ? View.VISIBLE : View.GONE);
        if (restoreFocus) binding.setting.requestFocus();
    }

    private int getSettingText() {
        return switch (type) {
            case C.TRACK_TYPE_AUDIO -> R.string.audio_setting;
            case C.TRACK_TYPE_VIDEO -> R.string.video_setting;
            default -> R.string.subtitle_setting;
        };
    }

    @Override
    protected void initEvent() {
        bindTrackAction(binding.search, this::onSearch);
        bindTrackAction(binding.choose, this::onChoose);
        bindTrackAction(binding.setting, this::onSetting);
        bindTrackAction(binding.content, this::onContent);
        bindTrackAction(binding.translate, this::onTranslate);
    }

    private void refreshTrackRows() {
        if (binding != null) setRecyclerView(binding.recycler.hasFocus() || binding.getRoot().isFocused());
    }

    private void setRecyclerView(boolean focusTracks) {
        if (binding == null || player == null || Util.isLeanback() && !ownsTrackActions(binding)) return;
        PlaybackDialog.TrackSelectionGuard guard = PlaybackDialog.captureTrackSelection(this, player);
        Tracks tracks = player.getCurrentTracks();
        SubtitleSelectionState subtitles = readSubtitleSelection();
        pinnedRows = new PinnedRows(guard, visibleInventory(tracks), captureSubtitleRoles(tracks, subtitles));
        binding.recycler.setAdapter(null);
        binding.recycler.setRecycledViewPool(new RecyclerView.RecycledViewPool());
        TrackAdapter adapter = new TrackAdapter(getTrack(tracks, subtitles));
        binding.recycler.setItemAnimator(null);
        binding.recycler.setHasFixedSize(true);
        binding.recycler.setAdapter(adapter);
        binding.recycler.setVisibility(adapter.getItemCount() == 0 ? View.GONE : View.VISIBLE);
        if (adapter.getItemCount() == 0) {
            releaseTrackFocus(binding);
            return;
        }
        if (!focusTracks) releaseTrackFocus(binding);
        int selected = adapter.getSelected();
        binding.recycler.getLayoutManager().scrollToPosition(selected);
        if (Util.isLeanback() && focusTracks) {
            DialogTrackBinding render = binding;
            PinnedRows rows = pinnedRows;
            pendingTrackFocus = render;
            render.getRoot().setFocusableInTouchMode(true);
            render.getRoot().requestFocus();
            OneShotPreDrawListener.add(render.recycler, () -> onTrackPreDraw(render, adapter, rows, selected, true));
        }
    }

    private void onTrackPreDraw(DialogTrackBinding render, TrackAdapter adapter, @Nullable PinnedRows rows,
                                int selected, boolean mayRetry) {
        if (binding != render || render.recycler.getAdapter() != adapter) return;
        if (rows != null && (!isPinnedRender(rows) || !rows.guard().isCurrent())) {
            releaseTrackFocus(render);
            return;
        }
        View root = render.getRoot();
        if (rows != null && !matchesPinnedInventory(rows)) {
            // Layout may run before the posted inventory refresh. Do not focus
            // a stale row, but let the fresh render finish a still-owned handoff.
            if (!root.isFocused()) releaseTrackFocus(render);
            refreshPinnedInventory(observedPlayer);
            if (pendingTrackFocus == render) render.recycler.post(() -> {
                // An A -> B -> A selection change can make refresh a no-op.
                // Finish only the same handoff, never a newer render's focus.
                if (binding != render || render.recycler.getAdapter() != adapter || pendingTrackFocus != render) return;
                if (isPinnedRender(rows) && rows.guard().isCurrent() && matchesPinnedInventory(rows)) {
                    onTrackPreDraw(render, adapter, rows, selected, false);
                } else {
                    releaseTrackFocus(render);
                }
            });
            return;
        }
        if (root.isFocused()) {
            var layout = render.recycler.getLayoutManager();
            View view = layout.findViewByPosition(selected);
            if ((view == null || !view.requestFocus()) && mayRetry) {
                // CustomRecyclerView.scrollToPosition posts an unowned focus
                // request. Scroll directly and guard our single retry instead.
                layout.scrollToPosition(selected);
                OneShotPreDrawListener.add(render.recycler, () -> onTrackPreDraw(render, adapter, rows, selected, false));
                return;
            }
        }
        releaseTrackFocus(render);
    }

    private void releaseTrackFocus(DialogTrackBinding render) {
        if (pendingTrackFocus != render) return;
        pendingTrackFocus = null;
        render.getRoot().setFocusableInTouchMode(false);
        render.getRoot().setFocusable(false);
    }

    private void bindTrackAction(View button, View.OnClickListener action) {
        DialogTrackBinding render = binding;
        button.setOnClickListener(view -> {
            if (!Util.isLeanback() || ownsTrackActions(render)) action.onClick(view);
        });
    }

    private boolean ownsTrackActions(DialogTrackBinding render) {
        return binding == render && trackActions != null && player == trackActions.guard().player()
                && trackActions.isCurrent();
    }

    private record TrackActions(PlaybackDialog.TrackSelectionGuard guard, @Nullable String documentId,
                                @Nullable String playbackId, long attempt) {
        boolean isCurrent() {
            // This settings guard does not require the embedded track inventory.
            if (!guard.optical()) return guard.isSettingsCurrent();
            // Disc tracks use a different admission path, but their menu is still item-specific.
            PlayerManager player = guard.player();
            return documentId != null && playbackId != null && guard.isCurrent() && guard.ownsNativeSettingsView()
                    && documentId.equals(player.getDocumentId()) && playbackId.equals(player.getPlaybackId())
                    && attempt == player.getPlaybackAttempt();
        }
    }

    private void onSearch(View view) {
        FragmentActivity activity = requireActivity();
        dismissNow();
        SubtitleSearchDialog.create().show(activity);
    }

    private void onContent(View view) {
        FragmentActivity activity = requireActivity();
        dismissNow();
        PlaybackContentDialog.create().type(PlaybackContentDialog.SUBTITLE).show(activity);
    }

    private void onTranslate(View view) {
        if (!PlaybackDialog.isCurrentPlayer(this, player)) return;
        if (TrackTranslationDialog.show((PlaybackActivity) requireActivity(), player, type)) dismissNow();
        else updateTranslationVisibility();
    }

    private void onChoose(View view) {
        if (ordinarySubtitleTarget(player)) {
            onChooseOrdinarySubtitle();
            return;
        }
        if (!picker.begin(this, player)) return;
        FileChooser.from(launcher).show(new String[]{MimeTypes.APPLICATION_SUBRIP, MimeTypes.TEXT_SSA, MimeTypes.TEXT_VTT, MimeTypes.APPLICATION_TTML, "audio/*", "text/*", "application/octet-stream"});
        player.pause();
    }

    private void onSetting(View view) {
        FragmentActivity activity = requireActivity();
        dismissNow();
        showSetting(activity);
    }

    private void showSetting(FragmentActivity activity) {
        switch (type) {
            case C.TRACK_TYPE_AUDIO -> AudioSettingDialog.create().show(activity);
            case C.TRACK_TYPE_VIDEO -> VideoSettingDialog.create().show(activity);
            case C.TRACK_TYPE_TEXT -> SubtitleSettingDialog.create().show(activity);
        }
    }

    private SubtitleSelectionState readSubtitleSelection() {
        return type == C.TRACK_TYPE_TEXT ? player.getSubtitleSelectionState() : SubtitleSelectionState.EMPTY;
    }

    private List<TrackAdapter.TrackItem> getTrack() {
        SubtitleSelectionState subtitleState = readSubtitleSelection();
        return getTrack(player.getCurrentTracks(), subtitleState);
    }

    private List<TrackAdapter.TrackItem> getTrack(Tracks tracks, SubtitleSelectionState subtitleState) {
        List<TrackAdapter.TrackItem> items = new ArrayList<>();
        VodPlaybackController vod = getVideoQualityController();
        Result result = vod == null ? null : vod.getYouTubeVideoQualities();
        boolean playingSabr = result != null && player.isSabrPlayback();
        if (result != null && !playingSabr) {
            int videos = tracks.getGroups().stream().filter(group -> group.getType() == C.TRACK_TYPE_VIDEO).mapToInt(group -> group.length).sum();
            if (videos <= 1) items.add(createVideoQualityItem(vod, result, Result.YOUTUBE_DIRECT_QUALITY));
            items.add(createVideoQualityItem(vod, result, Result.YOUTUBE_SABR_QUALITY));
            if (videos <= 1) return items;
        }
        int ordinal = 0;
        for (Tracks.Group trackGroup : tracks.getGroups()) {
            if (trackGroup.getType() != type) continue;
            for (int j = 0; j < trackGroup.length; j++) items.add(createTrackItem(trackGroup, j, ordinal++, subtitleState));
        }
        if (playingSabr) items.add(createVideoQualityItem(vod, result, Result.YOUTUBE_DIRECT_QUALITY));
        return items;
    }

    @Nullable
    private VodPlaybackController getVideoQualityController() {
        return type == C.TRACK_TYPE_VIDEO && requireActivity() instanceof VideoActivity activity ? activity.getVodPlaybackController() : null;
    }

    private TrackAdapter.TrackItem createVideoQualityItem(VodPlaybackController vod, Result result, int position) {
        Url url = result.getUrl();
        PinnedRows rows = pinnedRows;
        return new TrackAdapter.TrackItem(url.n(position), url.getPosition() == position, 0, () -> {}, ownsRowView -> {
            if (!isPinnedRender(rows) || !ownsRowView.getAsBoolean() || !rows.guard().isCurrent()) return;
            if (!matchesPinnedInventory(rows)) {
                refreshPinnedInventory(observedPlayer);
                return;
            }
            selectVideoQuality(vod, result, position);
        });
    }

    private void selectVideoQuality(VodPlaybackController vod, Result result, int position) {
        if (PlaybackDialog.isCurrentPlayer(this, player) && vod.selectYouTubeVideoQuality(result, position)) dismiss();
    }

    private TrackAdapter.TrackItem createTrackItem(Tracks.Group trackGroup, int index, int ordinal, SubtitleSelectionState subtitleState) {
        Format format = trackGroup.getTrackFormat(index);
        boolean selected = trackGroup.isTrackSelected(index);
        String name = getTrackName(provider, format, type);
        if (type == C.TRACK_TYPE_AUDIO && player.getYouTubeVideoId() != null) name = withAudioRole(name, format.roleFlags);
        Track track = TrackUtil.createTrack(type, name, format, ordinal);
        track.setSelected(selected);
        int role = selected ? getSubtitleRole(subtitleState, trackGroup, index) : 0;
        track.setRole(role == R.string.subtitle_secondary_role ? Track.ROLE_SECONDARY : Track.ROLE_PRIMARY);
        long attempt = player.getPlaybackAttempt();
        PinnedRows rows = pinnedRows;
        return new TrackAdapter.TrackItem(name, selected, role, () -> {}, ownsRowView -> selectTrack(rows, track, attempt, ownsRowView));
    }

    static String getTrackName(TrackNameProvider provider, Format format, @C.TrackType int type) {
        if (type == C.TRACK_TYPE_VIDEO && (format.roleFlags & C.ROLE_FLAG_ALTERNATE) != 0) format = format.buildUpon().setRoleFlags(format.roleFlags & ~C.ROLE_FLAG_ALTERNATE).build();
        String name = provider.getTrackName(format);
        if (!MimeTypes.isVideo(format.sampleMimeType) || format.colorInfo != null && !ColorInfo.isTransferHdr(format.colorInfo)) return name;
        String label = format.label;
        if (!"HDR (PQ)".equals(label) && !"HLG".equals(label) && !"HDR".equals(label)) return name;
        return name.contains(label) ? name : name + ", " + label;
    }

    private String withAudioRole(String name, @C.RoleFlags int roleFlags) {
        if ((roleFlags & C.ROLE_FLAG_DESCRIBES_VIDEO) != 0) return name + " · " + getString(R.string.play_audio_role_description);
        if ((roleFlags & C.ROLE_FLAG_DUB) != 0) return name + " · " + getString(R.string.play_audio_role_dub);
        if ((roleFlags & C.ROLE_FLAG_MAIN) != 0) return name + " · " + getString(R.string.play_audio_role_original);
        return name;
    }

    @StringRes
    private static int getSubtitleRole(SubtitleSelectionState state, Tracks.Group group, int trackIndex) {
        if (state.activeSecondarySelection == null) return 0;
        TrackSelectionOverride selection = new TrackSelectionOverride(group.getMediaTrackGroup(), trackIndex);
        if (state.isPrimary(selection)) return R.string.subtitle_primary_role;
        return state.isActiveSecondary(selection) ? R.string.subtitle_secondary_role : 0;
    }

    private void onPinnedRowClick(PinnedRows rows, Track item, BooleanSupplier ownsRowView) {
        if (!isPinnedRender(rows)) return;
        if (!rows.guard().isCurrent()) {
            if (isAdded()) dismissAllowingStateLoss();
            return;
        }
        BooleanSupplier stillOwned = () -> isPinnedRender(rows) && ownsRowView.getAsBoolean() && rows.guard().isCurrent();
        if (!stillOwned.getAsBoolean()) return;
        if (!matchesPinnedInventory(rows)) {
            // An old click can arrive before the queued refresh. Keep the
            // current document's menu open, without applying that old row.
            if (stillOwned.getAsBoolean()) refreshPinnedInventory(observedPlayer);
            return;
        }
        if (!stillOwned.getAsBoolean()) return;
        boolean saved = player.setScopedTrackChoice(rows.guard().scope(), stillOwned, item);
        if (!isPinnedRender(rows)) return;
        if (saved) dismiss();
        else if (!rows.guard().isCurrent() && isAdded()) dismissAllowingStateLoss();
    }

    private boolean isPinnedRender(PinnedRows rows) {
        return pinnedRows == rows && binding != null && player == rows.guard().player()
                && (!Util.isLeanback() || ownsTrackActions(binding));
    }

    private boolean matchesPinnedInventory(PinnedRows rows) {
        Tracks tracks = player.getCurrentTracks();
        return rows.groups().equals(visibleInventory(tracks)) &&
                rows.roles().equals(captureSubtitleRoles(tracks, readSubtitleSelection()));
    }

    private List<VisibleGroup> visibleInventory(Tracks tracks) {
        List<VisibleGroup> groups = new ArrayList<>();
        for (Tracks.Group group : tracks.getGroups()) {
            if (group.getType() != type) continue;
            List<Boolean> selected = new ArrayList<>(group.length);
            for (int index = 0; index < group.length; index++) selected.add(group.isTrackSelected(index));
            groups.add(new VisibleGroup(group.getMediaTrackGroup(), List.copyOf(selected)));
        }
        return List.copyOf(groups);
    }

    private record VisibleGroup(TrackGroup identity, List<Boolean> selected) {
    }

    private SubtitleRoles captureSubtitleRoles(Tracks tracks, SubtitleSelectionState state) {
        if (type != C.TRACK_TYPE_TEXT || state.activeSecondarySelection == null) return SubtitleRoles.NONE;
        List<Integer> roles = new ArrayList<>();
        for (Tracks.Group group : tracks.getGroups()) {
            if (group.getType() != C.TRACK_TYPE_TEXT) continue;
            for (int index = 0; index < group.length; index++) {
                if (group.isTrackSelected(index)) roles.add(getSubtitleRole(state, group, index));
            }
        }
        return new SubtitleRoles(state.activeSecondarySelection, List.copyOf(roles));
    }

    private record SubtitleRoles(@Nullable TrackSelectionOverride secondary, List<Integer> visibleRoles) {
        private static final SubtitleRoles NONE = new SubtitleRoles(null, List.of());
    }

    private record PinnedRows(PlaybackDialog.TrackSelectionGuard guard, List<VisibleGroup> groups, SubtitleRoles roles) {
    }

    private void selectTrack(PinnedRows rows, Track item, long attempt, BooleanSupplier ownsRowView) {
        if (!isPinnedRender(rows) || !ownsRowView.getAsBoolean()) return;
        if (!rows.guard().isCurrent() || attempt != player.getPlaybackAttempt()) {
            if (isAdded()) dismissAllowingStateLoss();
            return;
        }
        if (rows.guard().tv() && !rows.guard().optical()) {
            onPinnedRowClick(rows, item, ownsRowView);
            return;
        }
        if (!matchesPinnedInventory(rows)) {
            refreshPinnedInventory(observedPlayer);
            return;
        }
        player.setTrack(item.toggle());
        dismiss();
    }

    private final ActivityResultLauncher<Intent> launcher = registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), result -> FileChooser.getUri(result, this::setSubtitle));

    private final ActivityResultLauncher<Intent> ordinarySubtitleLauncher = registerForActivityResult(
            new ActivityResultContracts.StartActivityForResult(), this::onOrdinarySubtitleResult);

    private boolean ordinarySubtitleTarget(PlayerManager target) {
        return target != null && type == C.TRACK_TYPE_TEXT && target.isVod() &&
                !target.isOpticalTrackPlayback() && target.getScopedPlaybackCalls() == null;
    }

    private void onChooseOrdinarySubtitle() {
        PlayerManager target = player;
        if (!ordinarySubtitleTarget(target) || pendingOrdinarySubtitle != null
                || !ordinarySubtitlePicker.beginLocalPicker(this, target)) return;
        try {
            FileChooser.from(ordinarySubtitleLauncher).show(new String[]{MimeTypes.APPLICATION_SUBRIP, MimeTypes.TEXT_SSA, MimeTypes.TEXT_VTT, MimeTypes.APPLICATION_TTML, "audio/*", "text/*", "application/octet-stream"});
        } catch (IllegalStateException | android.content.ActivityNotFoundException e) {
            ordinarySubtitlePicker.cancelLocalPicker();
            com.fongmi.android.tv.utils.Notify.show(R.string.error_file_open);
            return;
        }
        if (PlaybackDialog.isCurrentPlayer(this, target) && ordinarySubtitleTarget(target)
                && ordinarySubtitlePicker.matchesLocalPicker(target)) target.pause();
    }

    private void onOrdinarySubtitleResult(androidx.activity.result.ActivityResult result) {
        if (!ordinarySubtitlePicker.hasLocalPicker() || pendingOrdinarySubtitle != null) return;
        if (!isAdded()) {
            ordinarySubtitlePicker.cancelLocalPicker();
            return;
        }
        boolean[] accepted = {false};
        FileChooser.getUri(result, uri -> {
            accepted[0] = true;
            pendingOrdinarySubtitle = uri;
            applyPendingOrdinarySubtitle();
        });
        if (!accepted[0]) ordinarySubtitlePicker.cancelLocalPicker();
    }

    private void applyPendingOrdinarySubtitle() {
        PlayerManager target = player;
        if (pendingOrdinarySubtitle == null || !PlaybackDialog.isCurrentPlayer(this, target)) return;
        Uri uri = pendingOrdinarySubtitle;
        pendingOrdinarySubtitle = null;
        if (!ordinarySubtitlePicker.consume(target) || !ordinarySubtitleTarget(target)) return;
        target.setSub(Sub.from(FileUtil.getDisplayName(uri), uri.toString()));
        dismiss();
    }

    private void setSubtitle(Uri uri) {
        if (!isAdded()) return;
        pendingSubtitle = uri;
        applyPendingSubtitle();
    }

    private void applyPendingSubtitle() {
        if (pendingSubtitle == null || !PlaybackDialog.isCurrentPlayer(this, player)) return;
        Uri uri = pendingSubtitle;
        pendingSubtitle = null;
        if (!picker.consume(player)) return;
        player.setSub(Sub.from(FileUtil.getDisplayName(uri), uri.toString()));
        dismiss();
    }

    @Override
    public void onDestroyView() {
        stopObservingPlayer();
        pendingTrackFocus = null;
        trackActions = null;
        binding = null;
        pinnedRows = null;
        player = null;
        super.onDestroyView();
    }
}
