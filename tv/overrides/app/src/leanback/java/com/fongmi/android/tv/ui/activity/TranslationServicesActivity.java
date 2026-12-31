package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;

import androidx.annotation.Nullable;
import androidx.core.view.OneShotPreDrawListener;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.ViewTranslationServicesBinding;
import com.fongmi.android.tv.event.ConfigEvent;
import com.fongmi.android.tv.player.audio.AudioTranslationService;
import com.fongmi.android.tv.setting.SubtitleTranslationSetting.Service;
import com.fongmi.android.tv.ui.adapter.TranslationServiceAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.custom.TranslationServiceAutoSort;
import com.fongmi.android.tv.ui.custom.TranslationServiceTabs;
import com.fongmi.android.tv.ui.dialog.TranslationServiceDialog;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.Set;

public final class TranslationServicesActivity extends BaseActivity {

    private static final String AUDIO = "audio";
    private static final String STATE_FOCUS = "tv_translation_service_focus";
    private static final long SORT_FOCUS = -2;
    private static final int MAX_CONFIRM_HISTORY = 32;

    private record SortPress(int device, int key, long downTime) {
    }

    private ViewTranslationServicesBinding binding;
    private TranslationServiceAutoSort autoSort;
    private TranslationServiceTabs tabs;
    @Nullable private TranslationServiceAdapter<?> moving;
    private final Set<SortPress> interceptedConfirms = new LinkedHashSet<>();
    @Nullable private SortPress confirmation;
    @Nullable private RecyclerView initialFocusOwner;
    private long initialFocusGeneration;
    private final Set<RecyclerView> focusScrollOwners = new LinkedHashSet<>();
    private long initialFocusId = RecyclerView.NO_ID;
    private long pausedFocusId = RecyclerView.NO_ID;
    private boolean pausedAudio;
    private boolean pausedFocusRequested;

    public static void start(Activity activity) {
        start(activity, false);
    }

    public static void start(Activity activity, boolean audio) {
        activity.startActivity(new Intent(activity, TranslationServicesActivity.class).putExtra(AUDIO, audio));
    }

    @Override
    protected ViewBinding getBinding() {
        binding = ViewTranslationServicesBinding.inflate(getLayoutInflater());
        binding.getRoot().setFitsSystemWindows(true);
        return binding;
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        TranslationServiceAdapter<Service> subtitles = TranslationServiceAdapter.subtitles(this::openService, this::startSorting);
        TranslationServiceAdapter<AudioTranslationService> audio = TranslationServiceAdapter.audio(this::openAudioService, this::startSorting);
        tabs = new TranslationServiceTabs(binding, subtitles, audio, selected -> onTabChanged());
        tabs.disableTabFocus();
        autoSort = new TranslationServiceAutoSort(binding, subtitles, audio, tabs::currentList);
        tabs.show(savedInstanceState == null ? getIntent().getBooleanExtra(AUDIO, false) : savedInstanceState.getBoolean(AUDIO));
        requestInitialFocus(tabs.currentList(), savedInstanceState == null ? RecyclerView.NO_ID : savedInstanceState.getLong(STATE_FOCUS, RecyclerView.NO_ID));
    }

    private void onTabChanged() {
        clearInitialFocus();
        clearPausedFocus();
        autoSort.cancel();
        if (moving != null) finishSorting(false);
        autoSort.refreshAvailability();
        bindSortFocus();
    }

    private void bindSortFocus() {
        View action = binding.toolbar.findViewById(R.id.autoSort);
        if (action != null) action.setNextFocusDownId(tabs.currentList().getId());
    }

    private static boolean ownsServiceRow(RecyclerView list, RecyclerView.ViewHolder row, int position) {
        RecyclerView.Adapter<?> adapter = list.getAdapter();
        return adapter != null && row != null && row.getBindingAdapter() == adapter && position >= 0
                && position < adapter.getItemCount() && row.getBindingAdapterPosition() == position
                && row.getItemId() == adapter.getItemId(position)
                && row.itemView.isAttachedToWindow() && row.itemView.isShown() && row.itemView.isEnabled();
    }

    private long focusedTarget() {
        RecyclerView list = tabs.currentList();
        if (initialFocusOwner == list && initialFocusId != RecyclerView.NO_ID) return initialFocusId;
        return currentFocusedTarget();
    }

    private long currentFocusedTarget() {
        RecyclerView list = tabs.currentList();
        View focused = getCurrentFocus();
        View action = binding.toolbar.findViewById(R.id.autoSort);
        if (focused != null && focused == action && action.isAttachedToWindow() && action.isShown() && action.isEnabled()) return SORT_FOCUS;
        RecyclerView.ViewHolder row = focused == null ? null : list.findContainingViewHolder(focused);
        return row != null && ownsServiceRow(list, row, row.getBindingAdapterPosition()) ? row.getItemId() : RecyclerView.NO_ID;
    }

    private void requestInitialFocus(RecyclerView list, long target) {
        initialFocusOwner = list;
        initialFocusId = target;
        initialFocusGeneration++;
        if (focusScrollOwners.add(list)) list.addOnScrollListener(new RecyclerView.OnScrollListener() {
            @Override
            public void onScrollStateChanged(RecyclerView owner, int state) {
                if (initialFocusOwner == owner && state == RecyclerView.SCROLL_STATE_DRAGGING) clearInitialFocus();
            }
        });
        scheduleInitialFocus(list, true);
    }

    private void scheduleInitialFocus(RecyclerView list, boolean mayScroll) {
        long owner = initialFocusGeneration;
        OneShotPreDrawListener.add(binding.pager, () -> {
            if (initialFocusGeneration == owner) focusFirstService(list, mayScroll);
        });
    }

    private void focusFirstService(RecyclerView list, boolean mayScroll) {
        if (initialFocusOwner != list) return;
        if (isFinishing() || isDestroyed() || tabs.currentList() != list || !list.isAttachedToWindow() || !list.isShown()
                || !(list.getLayoutManager() instanceof LinearLayoutManager layout)) {
            clearInitialFocus();
            return;
        }
        long target = initialFocusId;
        long focused = currentFocusedTarget();
        if (focused != RecyclerView.NO_ID && (target == RecyclerView.NO_ID || target == focused)) {
            clearInitialFocus();
            return;
        }
        if (target == SORT_FOCUS) {
            View action = binding.toolbar.findViewById(R.id.autoSort);
            if (action != null && action.isAttachedToWindow() && action.isShown() && action.isEnabled()
                    && action.requestFocus()) {
                clearInitialFocus();
                return;
            }
        }
        int position = layout.findFirstVisibleItemPosition();
        RecyclerView.Adapter<?> adapter = list.getAdapter();
        if (target >= 0 && adapter != null) {
            // The provider order can change between Activity instances. Save the service,
            // not its former list position, and scroll only once if it is now offscreen.
            for (int i = 0; i < adapter.getItemCount(); i++) {
                if (adapter.getItemId(i) != target) continue;
                position = i;
                RecyclerView.ViewHolder row = list.findViewHolderForAdapterPosition(position);
                if (row == null && mayScroll) {
                    list.scrollToPosition(position);
                    scheduleInitialFocus(list, false);
                    return;
                }
                break;
            }
        }
        clearInitialFocus();
        RecyclerView.ViewHolder first = list.findViewHolderForAdapterPosition(position);
        if (ownsServiceRow(list, first, position))
            first.itemView.requestFocusFromTouch();
    }

    private void clearInitialFocus() {
        initialFocusGeneration++;
        initialFocusOwner = null;
        initialFocusId = RecyclerView.NO_ID;
    }

    private void clearPausedFocus() {
        pausedFocusId = RecyclerView.NO_ID;
        pausedFocusRequested = false;
    }

    @Override
    protected void initEvent() {
        getSupportFragmentManager().setFragmentResultListener(TranslationServiceDialog.RESULT, this, (key, result) -> tabs.refresh());
    }

    @Override
    protected void onResume() {
        super.onResume();
        boolean sameTab = pausedAudio == tabs.isAudio();
        long target = pausedFocusId;
        boolean interrupted = pausedFocusRequested;
        clearPausedFocus();
        if (moving != null) finishSorting(false);
        tabs.refresh();
        autoSort.refreshAvailability();
        if (sameTab && (interrupted || target != RecyclerView.NO_ID)) requestInitialFocus(tabs.currentList(), target);
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onConfigEvent(ConfigEvent event) {
        if (!event.isVod() || tabs == null) return;
        clearInitialFocus();
        clearPausedFocus();
        autoSort.cancel();
        if (moving != null) finishSorting(false);
        tabs.refresh();
        autoSort.refreshAvailability();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) retireConfirmation();
    }

    @Override
    protected void onPause() {
        pausedAudio = tabs.isAudio();
        pausedFocusRequested = initialFocusOwner != null;
        pausedFocusId = focusedTarget();
        clearInitialFocus();
        retireConfirmation();
        super.onPause();
    }

    @Override
    protected void onStop() {
        clearInitialFocus();
        if (moving != null) finishSorting(false);
        autoSort.cancel();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        if (tabs != null) tabs.release();
        super.onDestroy();
    }

    private void openService(Service service) {
        clearInitialFocus();
        autoSort.cancel();
        TranslationServiceDialog.show(getSupportFragmentManager(), service);
    }

    private void openAudioService(AudioTranslationService service) {
        clearInitialFocus();
        autoSort.cancel();
        TranslationServiceDialog.show(getSupportFragmentManager(), service);
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putBoolean(AUDIO, tabs.isAudio());
        long target = pausedAudio == tabs.isAudio() && (pausedFocusRequested || pausedFocusId != RecyclerView.NO_ID)
                ? pausedFocusId : focusedTarget();
        if (target != RecyclerView.NO_ID) state.putLong(STATE_FOCUS, target);
    }

    private void startSorting(TranslationServiceAdapter<?> adapter) {
        clearInitialFocus();
        autoSort.cancel();
        moving = adapter;
        autoSort.setEnabled(false);
    }

    private void finishSorting(boolean save) {
        TranslationServiceAdapter<?> adapter = moving;
        moving = null;
        retireConfirmation();
        adapter.finishMove(save);
        autoSort.setEnabled(true);
    }

    private void retireConfirmation() {
        confirmation = null;
    }

    @Nullable
    private SortPress sortPress(KeyEvent event) {
        return switch (event.getKeyCode()) {
            case KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_BUTTON_A ->
                    new SortPress(event.getDeviceId(), event.getKeyCode(), event.getDownTime());
            default -> null;
        };
    }

    private void trackConfirmation(SortPress press) {
        confirmation = press;
        interceptedConfirms.add(press);
        // Keep retired presses separate from the active one: their late releases cannot click a focused row.
        if (interceptedConfirms.size() > MAX_CONFIRM_HISTORY) {
            Iterator<SortPress> oldest = interceptedConfirms.iterator();
            oldest.next();
            oldest.remove();
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        int key = event.getKeyCode();
        if (initialFocusOwner != null && event.getAction() == KeyEvent.ACTION_DOWN && !event.isCanceled()) {
            switch (key) {
                case KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN,
                     KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT,
                     KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_TAB, KeyEvent.KEYCODE_ENTER,
                     KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_SPACE, KeyEvent.KEYCODE_BUTTON_A,
                     KeyEvent.KEYCODE_BACK -> clearInitialFocus();
            }
        }
        SortPress press = sortPress(event);
        if (press != null && interceptedConfirms.contains(press)) {
            if (event.getAction() == KeyEvent.ACTION_UP && press.equals(confirmation)) {
                retireConfirmation();
                if (moving != null && !event.isCanceled()) finishSorting(true);
            }
            return true;
        }
        if (moving == null) return dispatchBrowseKeyEvent(event);
        if (press != null) {
            // A release whose DOWN began the long press belongs to the original focused row.
            if (event.getAction() == KeyEvent.ACTION_UP) return super.dispatchKeyEvent(event);
            if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) trackConfirmation(press);
            return true;
        }
        switch (key) {
            case KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN -> {
                if (event.getAction() == KeyEvent.ACTION_DOWN) moveWithRemote(key);
                return true;
            }
            case KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT -> {
                return true;
            }
            default -> {
                return super.dispatchKeyEvent(event);
            }
        }
    }

    private boolean dispatchBrowseKeyEvent(KeyEvent event) {
        int key = event.getKeyCode();
        if (key == KeyEvent.KEYCODE_DPAD_LEFT || key == KeyEvent.KEYCODE_DPAD_RIGHT) {
            if (event.getAction() == KeyEvent.ACTION_DOWN) switchTab(key);
            return true;
        }
        if (key == KeyEvent.KEYCODE_DPAD_UP && event.getAction() == KeyEvent.ACTION_DOWN && focusSortFromList()) return true;
        return super.dispatchKeyEvent(event);
    }

    private void switchTab(int key) {
        int audioKey = binding.serviceTabs.getLayoutDirection() == View.LAYOUT_DIRECTION_RTL ? KeyEvent.KEYCODE_DPAD_LEFT : KeyEvent.KEYCODE_DPAD_RIGHT;
        boolean audio = key == audioKey;
        if (tabs.isAudio() != audio) tabs.show(audio, true);
    }

    private boolean focusSortFromList() {
        View focused = getCurrentFocus();
        if (focused == null) return false;
        RecyclerView.ViewHolder holder = tabs.currentList().findContainingViewHolder(focused);
        if (holder == null || holder.getBindingAdapterPosition() != 0) return false;
        View action = binding.toolbar.findViewById(R.id.autoSort);
        return action != null && action.requestFocus();
    }

    private void moveWithRemote(int key) {
        int position = moving.moveSelection(key == KeyEvent.KEYCODE_DPAD_UP ? -1 : 1);
        if (position != RecyclerView.NO_POSITION) {
            // The user moved to a different order before finishing the confirmation.
            retireConfirmation();
            tabs.currentList().scrollToPosition(position);
        }
    }

    @Override
    protected void onBackInvoked() {
        clearInitialFocus();
        if (moving != null) finishSorting(false);
        else super.onBackInvoked();
    }
}
