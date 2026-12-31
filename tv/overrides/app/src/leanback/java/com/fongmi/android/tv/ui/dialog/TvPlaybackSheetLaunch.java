package com.fongmi.android.tv.ui.dialog;

import androidx.fragment.app.DialogFragment;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentActivity;
import androidx.fragment.app.FragmentManager;
import androidx.fragment.app.FragmentTransaction;

import java.util.HashMap;
import java.util.Map;
import java.util.WeakHashMap;
import java.util.function.Predicate;
import java.util.function.Supplier;

/** The asynchronous ordinary playback-sheet transaction belongs to one UI request. */
final class TvPlaybackSheetLaunch {

    // All ordinary sheet actions and committed callbacks execute on the UI
    // thread. A manager that dies before commit is not retained by this map.
    private static final Map<FragmentManager, Map<Class<?>, Object>> pending = new WeakHashMap<>();

    private TvPlaybackSheetLaunch() {}

    static boolean enqueue(FragmentActivity activity, Class<?> kind, Predicate<Fragment> present,
                           Supplier<? extends DialogFragment> create, Runnable prepare) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (!available(activity, manager)) return false;
        for (Fragment fragment : manager.getFragments()) if (present.test(fragment)) return false;
        Map<Class<?>, Object> requests = pending.computeIfAbsent(manager, ignored -> new HashMap<>());
        if (requests.containsKey(kind)) return false;
        Object request = new Object();
        requests.put(kind, request);
        boolean enqueued = false;
        try {
            FragmentTransaction transaction = manager.beginTransaction()
                    .runOnCommit(() -> retire(manager, kind, request));
            DialogFragment fragment = create.get();
            if (!available(activity, manager)) return false;
            prepare.run();
            fragment.show(transaction, null);
            enqueued = true;
            return true;
        } catch (IllegalStateException failure) {
            if (available(activity, manager)) throw failure;
            return false;
        } finally {
            if (!enqueued) retire(manager, kind, request);
        }
    }

    private static boolean available(FragmentActivity activity, FragmentManager manager) {
        return !activity.isFinishing() && !activity.isDestroyed() && !manager.isDestroyed() && !manager.isStateSaved();
    }

    private static void retire(FragmentManager manager, Class<?> kind, Object request) {
        Map<Class<?>, Object> requests = pending.get(manager);
        if (requests == null || requests.get(kind) != request) return;
        requests.remove(kind);
        if (requests.isEmpty()) pending.remove(manager);
    }
}
