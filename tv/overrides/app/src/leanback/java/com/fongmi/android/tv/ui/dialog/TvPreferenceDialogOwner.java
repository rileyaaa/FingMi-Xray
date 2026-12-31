package com.fongmi.android.tv.ui.dialog;

import android.app.Dialog;
import android.content.DialogInterface;
import android.view.View;

import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;

/** Ownership of ordinary TV preference inputs, never the preference itself. */
final class TvPreferenceDialogOwner {
    private FragmentActivity activity;
    private Fragment parent;
    private Dialog dialog;

    void begin(BaseAlertDialog fragment) {
        activity = fragment.getActivity();
        parent = fragment.getParentFragment();
        dialog = fragment.getDialog();
    }

    boolean current(BaseAlertDialog fragment) {
        return activity != null && dialog != null && fragment.getActivity() == activity
                && fragment.getParentFragment() == parent && fragment.getDialog() == dialog
                && !activity.isFinishing() && !activity.isDestroyed() && !fragment.isStateSaved()
                && dialog.isShowing()
                && (parent == null || parent.isAdded() && !parent.isRemoving() && !parent.isDetached());
    }

    boolean currentFocused(BaseAlertDialog fragment) {
        return current(fragment) && dialog.getWindow() != null
                && dialog.getWindow().getDecorView().hasWindowFocus();
    }

    static void cancelInput(View... views) {
        for (View view : views) {
            if (view == null) continue;
            view.cancelPendingInputEvents();
            view.setPressed(false);
        }
    }

    void retire(DialogInterface closed) {
        if (closed == dialog) retire();
    }

    void retire() {
        activity = null;
        parent = null;
        dialog = null;
    }
}
