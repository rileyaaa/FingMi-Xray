package com.fongmi.android.tv.ui.dialog;

import android.os.Bundle;
import android.text.TextUtils;
import android.widget.TextView;

import androidx.fragment.app.FragmentActivity;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.databinding.DialogContentBinding;
import com.fongmi.android.tv.ui.custom.CustomMovement;
import com.github.bassaer.library.MDColor;
import com.google.android.material.dialog.MaterialAlertDialogBuilder;

public class ContentDialog extends BaseAlertDialog {

    private static final String ARG_SYNOPSIS = "video_synopsis";
    private static final int MAX_SAVED_CHARS = 16 * 1024;

    private DialogContentBinding binding;
    private CharSequence content;
    private boolean hasContent;

    public static ContentDialog create() {
        return new ContentDialog();
    }

    public ContentDialog content(CharSequence content) {
        this.content = content;
        Bundle args = null;
        // Keep the live view complete, but do not put a provider's unbounded text or spans in saved state.
        if (content instanceof String text && !text.isEmpty() && text.length() <= MAX_SAVED_CHARS) {
            args = new Bundle(1);
            args.putString(ARG_SYNOPSIS, text);
        }
        setArguments(args);
        return this;
    }

    public void show(FragmentActivity activity) {
        if (!TextUtils.isEmpty(content)) show(activity.getSupportFragmentManager(), null);
    }

    @Override
    protected ViewBinding getBinding() {
        return binding = DialogContentBinding.inflate(getLayoutInflater());
    }

    @Override
    protected MaterialAlertDialogBuilder getBuilder() {
        return builder().setView(getBinding().getRoot());
    }

    @Override
    protected void initView() {
        Bundle args = getArguments();
        CharSequence text = content == null && args != null ? args.getString(ARG_SYNOPSIS) : content;
        hasContent = !TextUtils.isEmpty(text);
        if (!hasContent) return;
        binding.text.setText(text, TextView.BufferType.SPANNABLE);
        binding.text.setLinkTextColor(MDColor.YELLOW_500);
        CustomMovement.bind(binding.text);
    }

    @Override
    public void onStart() {
        super.onStart();
        // An older or too-large synopsis can still be reopened from the video details.
        if (!hasContent) dismiss();
    }
}