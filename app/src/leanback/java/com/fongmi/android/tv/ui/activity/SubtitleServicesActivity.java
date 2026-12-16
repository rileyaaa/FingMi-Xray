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
        pendingFocus = savedInstanceState == null ? null : savedInstanceState.getString(STATE_FOCUSED_SERVICE);
        focusRequestPending = true;
        OneShotPreDrawListener.add(binding.services, () -> focusService(true));
    }

    @Override
    protected void initEvent() {
        getSupportFragmentManager().setFragmentResultListener(SubtitleServiceDialog.RESULT, this, (key, result) -> adapter.refreshStatus());
    }

    @Override
    protected void onResume() {
        super.onResume();
        adapter.refreshStatus();
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle state) {
        super.onSaveInstanceState(state);
        String service = focusRequestPending && pendingFocus != null ? pendingFocus : focusedService();
        if (service != null) state.putString(STATE_FOCUSED_SERVICE, service);
    }

    private String focusedService() {
        View focus = binding.services.findFocus();
        RecyclerView.ViewHolder row = focus == null ? null : binding.services.findContainingViewHolder(focus);
        if (row == null || row.getBindingAdapter() != adapter || row.getBindingAdapterPosition() == RecyclerView.NO_POSITION) return null;
        Service[] values = Service.values();
        long id = row.getItemId();
        return id >= 0 && id < values.length ? values[(int) id].name() : null;
    }

    private int focusPosition() {
        for (Service service : Service.values()) {
            if (!service.name().equals(pendingFocus)) continue;
            for (int i = 0; i < adapter.getItemCount(); i++) if (adapter.getItemId(i) == service.ordinal()) return i;
        }
        return 0;
    }

    private void focusService(boolean mayScroll) {
        if (!focusRequestPending || isFinishing() || isDestroyed() || !binding.services.isAttachedToWindow()) return;
        if (pendingFocus == null && focusedService() != null) {
            clearFocusRequest();
            return;
        }
        int position = focusPosition();
        RecyclerView.ViewHolder row = binding.services.findViewHolderForAdapterPosition(position);
        if (row != null && row.itemView.requestFocusFromTouch()) {
            clearFocusRequest();
        } else if (mayScroll && pendingFocus != null && position < adapter.getItemCount()) {
            // Keep the framework's scroll restoration when the target is already attached.
            if (row == null) binding.services.scrollToPosition(position);
            OneShotPreDrawListener.add(binding.services, () -> focusService(false));
        } else {
            clearFocusRequest();
        }
    }

    private void clearFocusRequest() {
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
                     KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_SPACE -> clearFocusRequest();
            }
        }
        return super.dispatchKeyEvent(event);
    }

    private void openService(Service service) {
        clearFocusRequest();
        SubtitleServiceDialog.show(getSupportFragmentManager(), service);
    }
}
