package com.fongmi.android.tv.ui.fragment;

import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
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
        TypeFragment child = getChild();
        if (child != null) {
            // The child manager already restored the folder and its back stack.
            setChildVisible(child, getUserVisibleHint());
            return;
        }
        getChildFragmentManager().beginTransaction().replace(R.id.container, TypeFragment.newInstance(getKey(), mType.getTypeId(), mType.getStyle(), getExtend(), mType.isFolder())).commit();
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

    public void openFolder(String typeId, HashMap<String, String> extend) {
        TypeFragment next = TypeFragment.newInstance(getKey(), typeId, mType.getStyle(), new HashMap<>(extend), mType.isFolder());
        FragmentTransaction ft = getChildFragmentManager().beginTransaction();
        Optional.ofNullable(getParent()).ifPresent(VodActivity::closeFilter);
        Optional.ofNullable(getChild()).ifPresent(ft::hide);
        ft.add(R.id.container, next);
        ft.addToBackStack(null);
        ft.commit();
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
        return Optional.ofNullable(getChild()).map(TypeFragment::moveToTop).orElse(false);
    }

    public boolean canBack() {
        return isAdded() && getChildFragmentManager().getBackStackEntryCount() > 0;
    }

    public void goBack() {
        getChildFragmentManager().popBackStack();
    }

    @Override
    public void setUserVisibleHint(boolean isVisibleToUser) {
        super.setUserVisibleHint(isVisibleToUser);
        if (getView() != null) setChildVisible(getChild(), isVisibleToUser);
    }

    private void setChildVisible(TypeFragment child, boolean visible) {
        // A retained child can still have the previous tab's false visibility hint.
        if (child != null && !child.isHidden() && child.getUserVisibleHint() != visible) child.setUserVisibleHint(visible);
    }
}
