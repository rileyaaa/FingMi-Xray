package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;

import androidx.annotation.NonNull;
import androidx.core.view.OneShotPreDrawListener;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.ViewSubtitleServicesBinding;
import com.fongmi.android.tv.setting.SubtitleServiceSetting.Service;
import com.fongmi.android.tv.ui.adapter.TranslationServiceAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.dialog.SubtitleServiceDialog;

public final class SubtitleServicesActivity extends BaseActivity {

    private static final String STATE_FOCUSED_SERVICE = "tv_focused_subtitle_service";

    private ViewSubtitleServicesBinding binding;
    private TranslationServiceAdapter<Service> adapter;
    private String pendingFocus;
    private boolean focusRequestPending;
    private long focusGeneration;
    private String pausedFocus;
    private boolean pausedFocusRequested;

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, SubtitleServicesActivity.class));
    }

    @Override
    protected ViewBinding getBinding() {
        binding = ViewSubtitleServicesBinding.inflate(getLayoutInflater());
        binding.getRoot().setFitsSystemWindows(true);
        return binding;
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        adapter = TranslationServiceAdapter.subtitleSources(this::openService);
        binding.services.setLayoutManager(new LinearLayoutManager(this));
        binding.services.setAdapter(adapter);
        binding.services.addOnScrollListener(new RecyclerView.OnScrollListener() {
            @Override
            public void onScrollStateChanged(@NonNull RecyclerView view, int newState) {
                if (newState == RecyclerView.SCROLL_STATE_DRAGGING) clearFocusRequest();
            }
        });
        requestServiceFocus(savedInstanceState == null ? null : savedInstanceState.getString(STATE_FOCUSED_SERVICE));
    }

    @Override
    protected void initEvent() {
        getSupportFragmentManager().setFragmentResultListener(SubtitleServiceDialog.RESULT, this, (key, result) -> adapter.refreshStatus());
    }

    @Override
    protected void onResume() {
        super.onResume();
        String target = pausedFocus;
        boolean interrupted = pausedFocusRequested;
        pausedFocus = null;
        pausedFocusRequested = false;
        adapter.refreshStatus();
        // The first layout or restoration scroll can be interrupted by a
        // normal background transition. Re-arm only that semantic request.
        if (interrupted || target != null) requestServiceFocus(target);
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle state) {
        super.onSaveInstanceState(state);
        String service = pausedFocusRequested || pausedFocus != null ? pausedFocus
                : focusRequestPending && pendingFocus != null ? pendingFocus : focusedService();
        if (service != null) state.putString(STATE_FOCUSED_SERVICE, service);
    }

    private String focusedService() {
        View focus = binding.services.findFocus();
        RecyclerView.ViewHolder row = focus == null ? null : binding.services.findContainingViewHolder(focus);
        if (row == null || !ownsRow(row, row.getBindingAdapterPosition())) return null;
        Service[] values = Service.values();
        long id = row.getItemId();
        return id >= 0 && id < values.length ? values[(int) id].name() : null;
    }

    private boolean ownsRow(RecyclerView.ViewHolder row, int position) {
        return binding.services.getAdapter() == adapter && row.getBindingAdapter() == adapter
                && row.getBindingAdapterPosition() == position && position >= 0 && position < adapter.getItemCount()
                && row.getItemId() == adapter.getItemId(position) && row.itemView.isAttachedToWindow()
                && row.itemView.isShown() && row.itemView.isEnabled();
    }

    private int focusPosition() {
        for (Service service : Service.values()) {
            if (!service.name().equals(pendingFocus)) continue;
            for (int i = 0; i < adapter.getItemCount(); i++) if (adapter.getItemId(i) == service.ordinal()) return i;
        }
        return 0;
    }

    private void requestServiceFocus(String target) {
        pendingFocus = target;
        focusRequestPending = true;
        focusGeneration++;
        scheduleServiceFocus(true);
    }

    private void scheduleServiceFocus(boolean mayScroll) {
        long owner = focusGeneration;
        OneShotPreDrawListener.add(binding.services, () -> {
            if (focusGeneration == owner) focusService(mayScroll);
        });
    }

    private void focusService(boolean mayScroll) {
        if (!focusRequestPending) return;
        if (isFinishing() || isDestroyed() || !binding.services.isAttachedToWindow()
                || !binding.services.isShown() || binding.services.getAdapter() != adapter || adapter.getItemCount() == 0) {
            clearFocusRequest();
            return;
        }
        String current = focusedService();
        if (current != null && (pendingFocus == null || pendingFocus.equals(current))) {
            clearFocusRequest();
            return;
        }
        int position = focusPosition();
        RecyclerView.ViewHolder row = binding.services.findViewHolderForAdapterPosition(position);
        if (row != null && ownsRow(row, position) && row.itemView.requestFocusFromTouch()) {
            clearFocusRequest();
        } else if (row == null && mayScroll && pendingFocus != null && position < adapter.getItemCount()) {
            // Keep the framework's scroll restoration when the target is already attached.
            binding.services.scrollToPosition(position);
            scheduleServiceFocus(false);
        } else {
            clearFocusRequest();
        }
    }

    private void clearFocusRequest() {
        focusGeneration++;
        focusRequestPending = false;
        pendingFocus = null;
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        // Never overwrite a selection the user just made while waiting for layout.
        if (focusRequestPending && event.getAction() == KeyEvent.ACTION_DOWN && !event.isCanceled()) {
            switch (event.getKeyCode()) {
                case KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN,
                     KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT,
                     KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_TAB,
                     KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_SPACE,
                     KeyEvent.KEYCODE_BUTTON_A, KeyEvent.KEYCODE_BACK -> clearFocusRequest();
            }
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    protected void onPause() {
        pausedFocusRequested = focusRequestPending;
        pausedFocus = focusRequestPending && pendingFocus != null ? pendingFocus : focusedService();
        clearFocusRequest();
        super.onPause();
    }

    @Override
    protected void onStop() {
        clearFocusRequest();
        super.onStop();
    }

    @Override
    protected void onBackInvoked() {
        clearFocusRequest();
        super.onBackInvoked();
    }

    private void openService(Service service) {
        clearFocusRequest();
        SubtitleServiceDialog.show(getSupportFragmentManager(), service);
    }
}
