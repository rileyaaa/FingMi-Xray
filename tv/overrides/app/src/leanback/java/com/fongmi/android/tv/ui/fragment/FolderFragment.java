package com.fongmi.android.tv.ui.fragment;

import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.FragmentManager;
import androidx.fragment.app.FragmentTransaction;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Class;
import com.fongmi.android.tv.bean.Filter;
import com.fongmi.android.tv.databinding.FragmentFolderBinding;
import com.fongmi.android.tv.ui.activity.VodActivity;
import com.fongmi.android.tv.ui.base.BaseFragment;

import java.util.HashMap;
import java.util.List;
import java.util.Optional;

public class FolderFragment extends BaseFragment {

    private Class mType;
    private boolean filterVisible;
    private FragmentManager navigationManager;
    @Nullable private Object pendingNavigation;
    private boolean awaitingBackStack;
    private final FragmentManager.OnBackStackChangedListener navigationChanged = this::onNavigationChanged;

    public static FolderFragment newInstance(String key, Class type) {
        Bundle args = new Bundle();
        args.putString("key", key);
        args.putParcelable("type", type);
        FolderFragment fragment = new FolderFragment();
        fragment.setArguments(args);
        return fragment;
    }

    private String getKey() {
        return getArguments().getString("key");
    }

    public Class getType() {
        return getArguments().getParcelable("type");
    }

    private TypeFragment getChild() {
        return isAdded() ? (TypeFragment) getChildFragmentManager().findFragmentById(R.id.container) : null;
    }

    private VodActivity getParent() {
        return (VodActivity) getActivity();
    }

    @Override
    protected ViewBinding getBinding(@NonNull LayoutInflater inflater, @Nullable ViewGroup container) {
        return FragmentFolderBinding.inflate(inflater, container, false);
    }

    @Override
    protected void initView() {
        mType = getType();
        ensureRoot();
    }

    @Override
    public void onResume() {
        super.onResume();
        ensureRoot();
    }

    @Override
    public void onDestroy() {
        detachNavigationManager();
        super.onDestroy();
    }

    private FragmentManager observeNavigation() {
        FragmentManager manager = getChildFragmentManager();
        if (navigationManager != manager) {
            detachNavigationManager();
            navigationManager = manager;
            if (!manager.isDestroyed()) manager.addOnBackStackChangedListener(navigationChanged);
        }
        return manager;
    }

    private void detachNavigationManager() {
        if (navigationManager != null) navigationManager.removeOnBackStackChangedListener(navigationChanged);
        navigationManager = null;
        pendingNavigation = null;
        awaitingBackStack = false;
    }

    private boolean canUseManager(FragmentManager manager) {
        return navigationManager == manager && isAdded() && getView() != null
                && !manager.isDestroyed() && !manager.isStateSaved();
    }

    private void retireNavigation(FragmentManager manager, Object request) {
        if (navigationManager != manager || pendingNavigation != request) return;
        pendingNavigation = null;
        awaitingBackStack = false;
    }

    private void finishNavigation(FragmentManager manager, Object request) {
        if (navigationManager != manager || pendingNavigation != request) return;
        retireNavigation(manager, request);
        if (isAdded() && getView() != null) setChildVisible(getChild(), getUserVisibleHint());
    }

    private void onNavigationChanged() {
        FragmentManager manager = navigationManager;
        if (manager == null) return;
        // This child manager owns the ordinary folder stack. The callback is
        // delivered after push/pop has reached its final fragment state.
        if (awaitingBackStack && pendingNavigation != null) finishNavigation(manager, pendingNavigation);
        else if (isAdded() && getView() != null) setChildVisible(getChild(), getUserVisibleHint());
    }

    private void ensureRoot() {
        if (mType == null || !isAdded() || getView() == null) return;
        FragmentManager manager = observeNavigation();
        if (pendingNavigation != null) return;
        TypeFragment child = getChild();
        if (child != null) {
            // The child manager already restored the folder and its back stack.
            synchronizeFilter(child);
            setChildVisible(child, getUserVisibleHint());
            return;
        }
        if (!getUserVisibleHint() || !canUseManager(manager)) return;
        synchronizeFilter(null);
        Object request = new Object();
        pendingNavigation = request;
        boolean submitted = false;
        try {
            // A root replacement is NOT on the stack; use its normal commit
            // callback. Never use runOnCommit for the nested back-stack entry.
            manager.beginTransaction()
                    .replace(R.id.container, TypeFragment.newInstance(getKey(), mType.getTypeId(),
                            mType.getStyle(), getExtend(), mType.isFolder()))
                    .runOnCommit(() -> finishNavigation(manager, request)).commit();
            submitted = true;
        } catch (IllegalStateException failure) {
            if (canUseManager(manager)) throw failure;
        } finally {
            if (!submitted) retireNavigation(manager, request);
        }
    }

    private void synchronizeFilter(@Nullable TypeFragment child) {
        if (!getUserVisibleHint() || mType == null) return;
        VodActivity parent = getParent();
        if (parent == null) return;
        // The ordinary activity's category header owns the open/closed state
        // even when this page and its existing nested child are recreated.
        boolean visible = parent.isCategoryFilterVisible(mType.getTypeId());
        if (visible && !hasFilters()) {
            parent.clearCategoryFilterPanel(mType.getTypeId());
            visible = false;
        }
        filterVisible = visible;
        if (child != null) child.toggleFilter(visible);
    }

    private HashMap<String, String> getExtend() {
        HashMap<String, String> extend = new HashMap<>();
        for (Filter filter : getCategoryFilters(mType.getTypeId())) if (filter.getInit() != null) extend.put(filter.getKey(), filter.getInit());
        return extend;
    }

    boolean hasCurrentCategoryProfile() {
        VodActivity parent = getParent();
        return parent != null && parent.hasCurrentCategoryProfile();
    }

    List<Filter> getCategoryFilters(String typeId) {
        VodActivity parent = getParent();
        return parent == null ? getType().getFilters() : parent.getCategoryFilters(typeId, getType().getTypeId());
    }

    private boolean ownsFolderClick(FragmentManager manager, TypeFragment source) {
        return canUseManager(manager) && getUserVisibleHint() && hasCurrentCategoryProfile()
                && source != null && source == getChild() && source.isAdded() && source.getView() != null
                && !source.isHidden() && source.getUserVisibleHint();
    }

    // Other ordinary cards on this child have the same navigation owner.
    // A pending push/pop must not launch a movie or action from the retiring page.
    boolean ownsCategoryItem(TypeFragment source) {
        FragmentManager manager = navigationManager;
        return manager != null && pendingNavigation == null && ownsFolderClick(manager, source);
    }

    public boolean openFolder(TypeFragment source, String typeId, HashMap<String, String> extend) {
        if (mType == null || !isAdded() || getView() == null) return false;
        FragmentManager manager = observeNavigation();
        if (pendingNavigation != null || !ownsFolderClick(manager, source)) return false;
        Object request = new Object();
        pendingNavigation = request;
        awaitingBackStack = true;
        boolean submitted = false;
        try {
            TypeFragment next = TypeFragment.newInstance(getKey(), typeId, mType.getStyle(), new HashMap<>(extend), mType.isFolder());
            Optional.ofNullable(getParent()).ifPresent(VodActivity::closeFilter);
            if (!ownsFolderClick(manager, source)) return false;
            FragmentTransaction ft = manager.beginTransaction();
            ft.hide(source);
            ft.add(R.id.container, next);
            ft.addToBackStack(null);
            ft.commit();
            submitted = true;
            return true;
        } catch (IllegalStateException failure) {
            if (canUseManager(manager)) throw failure;
            return false;
        } finally {
            if (!submitted) retireNavigation(manager, request);
        }
    }

    public boolean hasFilters() {
        TypeFragment child = getChild();
        String typeId = child == null ? getType().getTypeId() : child.getTypeId();
        return !getCategoryFilters(typeId).isEmpty();
    }

    boolean isFilterVisible() {
        return filterVisible;
    }

    public void toggleFilter(boolean visible) {
        // The newly selected tab may not have created its child view yet.
        filterVisible = visible;
        Optional.ofNullable(getChild()).ifPresent(f -> f.toggleFilter(visible));
    }

    public void onRefresh() {
        Optional.ofNullable(getChild()).ifPresent(TypeFragment::onRefresh);
    }

    public boolean moveToTop() {
        // A repeated remote Back during an outstanding root/push/pop must
        // not operate on the retired page or fall through to Activity exit.
        if (pendingNavigation != null) return true;
        return Optional.ofNullable(getChild()).map(TypeFragment::moveToTop).orElse(false);
    }

    public boolean canBack() {
        return isAdded() && (pendingNavigation != null || getChildFragmentManager().getBackStackEntryCount() > 0);
    }

    public void goBack() {
        if (!isAdded() || getView() == null || !getUserVisibleHint()) return;
        FragmentManager manager = observeNavigation();
        if (pendingNavigation != null || !canUseManager(manager) || manager.getBackStackEntryCount() == 0) return;
        Object request = new Object();
        pendingNavigation = request;
        awaitingBackStack = true;
        boolean submitted = false;
        try {
            manager.popBackStack();
            submitted = true;
        } catch (IllegalStateException failure) {
            if (canUseManager(manager)) throw failure;
        } finally {
            if (!submitted) retireNavigation(manager, request);
        }
    }

    @Override
    public void setUserVisibleHint(boolean isVisibleToUser) {
        super.setUserVisibleHint(isVisibleToUser);
        if (getView() != null) {
            if (isVisibleToUser) ensureRoot();
            else setChildVisible(getChild(), false);
        }
    }

    private void setChildVisible(TypeFragment child, boolean visible) {
        // A retained child can still have the previous tab's false visibility hint.
        if (child != null && !child.isHidden() && child.getUserVisibleHint() != visible) child.setUserVisibleHint(visible);
    }
}
