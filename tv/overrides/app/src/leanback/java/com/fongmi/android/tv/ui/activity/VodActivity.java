package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.Parcel;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.fragment.app.FragmentManager;
import androidx.leanback.widget.OnChildViewHolderSelectedListener;
import androidx.lifecycle.ViewModelProvider;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;
import androidx.viewpager.widget.ViewPager;

import com.fongmi.android.tv.api.config.VodConfig;
import com.fongmi.android.tv.bean.Class;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.bean.Filter;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.bean.Site;
import com.fongmi.android.tv.bean.Value;
import com.fongmi.android.tv.databinding.ActivityVodBinding;
import com.fongmi.android.tv.event.RefreshEvent;
import com.fongmi.android.tv.model.SiteViewModel;
import com.fongmi.android.tv.ui.adapter.CategoryPagerAdapter;
import com.fongmi.android.tv.ui.adapter.TypeAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.fragment.FolderFragment;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.ResUtil;

import org.greenrobot.eventbus.Subscribe;
import org.greenrobot.eventbus.ThreadMode;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;

public class VodActivity extends BaseActivity implements TypeAdapter.OnClickListener {

    private static final String CATEGORY_FILTERS = "category_filters";
    private static final String CATEGORY_PROFILE = "category_profile";
    private static final String CATEGORY_SOURCE = "category_source";
    private static final String STATE_NAVIGATION = "tv_category_navigation";

    private ActivityVodBinding mBinding;
    private TypeAdapter mAdapter;
    private View mOldView;
    private final Runnable mSelectPage = this::selectPage;
    private final Runnable mApplyHomeUpdate = this::applyPendingHomeContent;
    private RefreshEvent.HomeContentLoaded mPendingHomeContent;
    private Config mHomeProfile;
    private Site mHomeSite;
    private boolean mReadyForHomeUpdate;
    private Bundle mRestoreNavigation;

    public static void start(Activity activity, Result result) {
        start(activity, VodConfig.get().getHome().getKey(), result, true);
    }

    public static void start(Activity activity, String key, Result result) {
        start(activity, key, result, false);
    }

    private static void start(Activity activity, String key, Result result, boolean home) {
        if (result == null || result.getTypes().isEmpty()) return;
        Intent intent = new Intent(activity, VodActivity.class);
        intent.putExtra("key", key);
        setContent(intent, result);
        intent.putExtra("home", home);
        Config profile = VodConfig.get().getSelectedConfig();
        if (profile != null) {
            intent.putExtra(CATEGORY_PROFILE, profile.getId());
            String source = TvHomeFocus.catalogSource(profile.getUrl());
            if (source != null) intent.putExtra(CATEGORY_SOURCE, source);
        }
        activity.startActivity(intent);
    }

    private static void setContent(Intent intent, Result result) {
        Bundle definitions = new Bundle();
        for (Class type : result.getTypes()) definitions.putParcelableArrayList(type.getTypeId(), copyFilters(type.getFilters()));
        intent.putExtra("result", result);
        intent.putExtra(CATEGORY_FILTERS, definitions);
    }

    private static ArrayList<Filter> copyFilters(List<Filter> definitions) {
        ArrayList<Filter> filters = new ArrayList<>();
        for (Filter filter : definitions) if (filter != null) filters.add(filter.copy());
        return filters;
    }

    public List<Filter> getCategoryFilters(String typeId, String parentId) {
        Bundle definitions = getIntent().getBundleExtra(CATEGORY_FILTERS);
        if (definitions != null) {
            definitions.setClassLoader(Filter.class.getClassLoader());
            List<Filter> filters = definitions.getParcelableArrayList(typeId);
            if (filters == null && !typeId.equals(parentId)) filters = definitions.getParcelableArrayList(parentId);
            return filters == null ? List.of() : filters;
        }
        // An existing screen opened before this extra was added can still
        // use its own definitions; never borrow another screen's filters.
        List<Class> types = getResult().getTypes();
        for (Class type : types) if (type.getTypeId().equals(typeId)) return copyFilters(type.getFilters());
        for (Class type : types) if (type.getTypeId().equals(parentId)) return copyFilters(type.getFilters());
        return List.of();
    }

    public boolean hasCurrentCategoryProfile() {
        Config profile = VodConfig.get().getSelectedConfig();
        if (isFinishing() || profile == null || !getIntent().hasExtra(CATEGORY_PROFILE)
                || getIntent().getIntExtra(CATEGORY_PROFILE, 0) != profile.getId()) return false;
        // Older ordinary intents retain their original behavior. New entries
        // also distinguish a normal edit of the source with the same DB id.
        return !getIntent().hasExtra(CATEGORY_SOURCE)
                || Objects.equals(getIntent().getStringExtra(CATEGORY_SOURCE), TvHomeFocus.catalogSource(profile.getUrl()));
    }

    private String getKey() {
        return getIntent().getStringExtra("key");
    }

    private Result getResult() {
        return getIntent().getParcelableExtra("result");
    }

    private Class getType() {
        return hasCategories() ? mAdapter.get(mBinding.pager.getCurrentItem()) : null;
    }

    private boolean hasCategories() {
        return mAdapter.getItemCount() > 0;
    }

    private FolderFragment getFragment() {
        return (FolderFragment) mBinding.pager.getAdapter().instantiateItem(mBinding.pager, mBinding.pager.getCurrentItem());
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivityVodBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        setRecyclerView();
        mRestoreNavigation = readNavigation(savedInstanceState);
        if (savedInstanceState != null && mRestoreNavigation == null) {
            // The framework can restore the old pager children by position.
            // Older saved state lacking our schema is also unverified.
            // Without the actual accepted layout do not attach the old pages
            // to a possibly different catalog. Return to the normal caller.
            finish();
            return;
        }
        setTypes();
        rememberHomeCatalog();
        setPager();
        setViewModel();
    }

    @Override
    protected void initEvent() {
        mBinding.pager.addOnPageChangeListener(new ViewPager.SimpleOnPageChangeListener() {
            @Override
            public void onPageSelected(int position) {
                selectCategory(position);
            }
        });
        mBinding.recycler.addOnChildViewHolderSelectedListener(new OnChildViewHolderSelectedListener() {
            @Override
            public void onChildViewHolderSelected(@NonNull RecyclerView parent, @Nullable RecyclerView.ViewHolder child, int position, int subposition) {
                onChildSelected(child);
            }
        });
    }

    private void setRecyclerView() {
        mBinding.recycler.requestFocus();
        mBinding.recycler.setHorizontalSpacing(ResUtil.dp2px(16));
        mBinding.recycler.setRowHeight(ViewGroup.LayoutParams.WRAP_CONTENT);
        mBinding.recycler.setAdapter(mAdapter = new TypeAdapter(this));
    }

    private void setTypes() {
        List<Class> types = new ArrayList<>();
        List<Class> definitions = getResult().getTypes();
        boolean restoring = ownsNavigation(mRestoreNavigation);
        ArrayList<String> opened = restoring ? mRestoreNavigation.getStringArrayList("filters") : null;
        for (Class type : definitions) {
            String id = type.getTypeId();
            Class copy = type.copyForCategory(getCategoryFilters(id, id));
            if (restoring) copy.setFilter(opened != null && opened.contains(id) && categoryIndex(definitions, id) >= 0);
            types.add(copy);
        }
        mAdapter.addAll(types);
    }

    private void setPager() {
        mBinding.pager.setAdapter(new PageAdapter(getSupportFragmentManager()));
    }

    private void setViewModel() {
        SiteViewModel viewModel = new ViewModelProvider(this).get(SiteViewModel.class);
        viewModel.getAction().observe(this, result -> WebActivity.handleAction(this, result));
    }

    private void rememberHomeCatalog() {
        VodConfig catalog = VodConfig.get();
        if (!getIntent().getBooleanExtra("home", false) || !hasCurrentCategoryProfile()
                || !catalog.getHome().getKey().equals(getKey())) {
            mHomeProfile = null;
            mHomeSite = null;
            return;
        }
        mHomeProfile = catalog.getSelectedConfig();
        mHomeSite = catalog.getHome();
    }

    private boolean sameHomeCatalog() {
        VodConfig catalog = VodConfig.get();
        return mHomeProfile != null && mHomeProfile == catalog.getSelectedConfig()
                && mHomeSite != null && mHomeSite == catalog.getHome();
    }

    private boolean sameFilterDefinitions(List<Filter> left, List<Filter> right) {
        if (left.size() != right.size()) return false;
        for (int i = 0; i < left.size(); i++) {
            Filter a = left.get(i);
            Filter b = right.get(i);
            if (!Objects.equals(a.getKey(), b.getKey()) || !a.getName().equals(b.getName())
                    || !Objects.equals(a.getInit(), b.getInit()) || a.getValue().size() != b.getValue().size()) return false;
            for (int j = 0; j < a.getValue().size(); j++) {
                Value av = a.getValue().get(j);
                Value bv = b.getValue().get(j);
                if (!av.getN().equals(bv.getN()) || !av.getV().equals(bv.getV())) return false;
            }
        }
        return true;
    }

    private boolean sameCategoryLayout(Result result) {
        List<Class> types = result.getTypes();
        if (types.size() != mAdapter.getItemCount()) return false;
        HashSet<String> ids = new HashSet<>();
        for (int i = 0; i < types.size(); i++) {
            Class old = mAdapter.get(i);
            Class next = types.get(i);
            String id = next.getTypeId();
            if (id.isEmpty() || !ids.add(id) || !old.getTypeId().equals(id)
                    || !old.getTypeName().equals(next.getTypeName()) || !old.getTypeFlag().equals(next.getTypeFlag())
                    || old.getLand() != next.getLand() || old.getCircle() != next.getCircle()
                    || Float.compare(old.getRatio(), next.getRatio()) != 0
                    || !sameFilterDefinitions(getCategoryFilters(id, id), copyFilters(next.getFilters()))) return false;
        }
        return true;
    }

    private int categoryIndex(List<Class> types, String id) {
        if (id == null || id.isEmpty()) return -1;
        int found = -1;
        for (int i = 0; i < types.size(); i++) {
            if (!id.equals(types.get(i).getTypeId())) continue;
            if (found >= 0) return -1;
            found = i;
        }
        return found;
    }

    private String currentCategoryId() {
        int position = mBinding.pager.getCurrentItem();
        int header = mBinding.recycler.getSelectedPosition();
        if (mBinding.recycler.hasFocus() && header >= 0 && header < mAdapter.getItemCount()) position = header;
        if (position < 0 || position >= mAdapter.getItemCount()) return null;
        String id = mAdapter.get(position).getTypeId();
        return categoryIndex(getResult().getTypes(), id) == position ? id : null;
    }

    private Bundle readNavigation(Bundle state) {
        if (state == null) return null;
        try {
            Bundle saved = state.getBundle(STATE_NAVIGATION);
            return ownsNavigation(saved) && boundedNavigation(saved)
                    && restoreCategoryLayout(saved.getBundle("layout")) ? saved : null;
        } catch (RuntimeException invalidState) {
            return null;
        }
    }

    private boolean ownsNavigation(Bundle state) {
        String source = getIntent().getStringExtra(CATEGORY_SOURCE);
        return state != null && source != null && hasCurrentCategoryProfile()
                && state.getInt("profile", -1) == getIntent().getIntExtra(CATEGORY_PROFILE, -2)
                && source.equals(state.getString("source")) && Objects.equals(getKey(), state.getString("site"));
    }

    private Bundle saveCategoryLayout() {
        Bundle layout = new Bundle();
        Bundle definitions = new Bundle();
        ArrayList<Class> types = new ArrayList<>();
        // Save the actual accepted pager layout, not the Activity launch
        // Intent that Android may deliver again after process recreation.
        for (Class type : getResult().getTypes()) {
            String id = type.getTypeId();
            Class metadata = type.copyForCategory(List.of());
            metadata.setFilter(false);
            metadata.setSelected(false);
            types.add(metadata);
            definitions.putParcelableArrayList(id, copyFilters(getCategoryFilters(id, id)));
        }
        layout.putParcelableArrayList("types", types);
        layout.putBundle("definitions", definitions);
        return layout;
    }

    private boolean restoreCategoryLayout(Bundle layout) {
        if (layout == null) return false;
        layout.setClassLoader(Class.class.getClassLoader());
        ArrayList<Class> types = layout.getParcelableArrayList("types");
        Bundle definitions = layout.getBundle("definitions");
        if (types == null || definitions == null) return false;
        definitions.setClassLoader(Filter.class.getClassLoader());
        for (Class type : types) {
            if (type == null) return false;
            ArrayList<Filter> filters = definitions.getParcelableArrayList(type.getTypeId());
            if (filters == null) return false;
            for (Filter filter : filters) if (filter == null) return false;
        }
        Result result = Result.empty();
        result.setTypes(types);
        getIntent().putExtra("result", result);
        getIntent().putExtra(CATEGORY_FILTERS, definitions);
        return true;
    }

    private boolean boundedNavigation(Bundle state) {
        Parcel parcel = Parcel.obtain();
        try {
            parcel.writeBundle(state);
            // Leave the framework's existing saved views ample Binder space.
            // An unusually large catalog returns normally instead of
            // truncating a positional schema or saving a partial definition.
            return parcel.dataSize() <= 64 * 1024;
        } catch (RuntimeException invalidState) {
            return false;
        } finally {
            parcel.recycle();
        }
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        // Preserve a marker even when there is no trusted/bounded layout.
        // An empty marker is never treated as permission to reuse old pages.
        outState.putBundle(STATE_NAVIGATION, new Bundle());
        // A second recreation can occur before the first view has resumed.
        if (ownsNavigation(mRestoreNavigation)) {
            outState.putBundle(STATE_NAVIGATION, mRestoreNavigation);
            return;
        }
        String source = getIntent().getStringExtra(CATEGORY_SOURCE);
        if (mAdapter == null || source == null || !hasCurrentCategoryProfile()) return;
        Bundle saved = new Bundle();
        saved.putInt("profile", getIntent().getIntExtra(CATEGORY_PROFILE, -1));
        saved.putString("source", source);
        saved.putString("site", getKey());
        saved.putString("category", currentCategoryId());
        ArrayList<String> opened = new ArrayList<>();
        for (int i = 0; i < mAdapter.getItemCount(); i++) {
            Class item = mAdapter.get(i);
            if (item.getFilter() && categoryIndex(getResult().getTypes(), item.getTypeId()) == i) opened.add(item.getTypeId());
        }
        saved.putStringArrayList("filters", opened);
        saved.putBundle("layout", saveCategoryLayout());
        if (boundedNavigation(saved)) outState.putBundle(STATE_NAVIGATION, saved);
    }

    private void restoreNavigation() {
        if (mRestoreNavigation == null || getSupportFragmentManager().isStateSaved()) return;
        Bundle saved = mRestoreNavigation;
        mRestoreNavigation = null;
        if (!ownsNavigation(saved)) {
            // The owner can change while the framework restores its views.
            // Retire only the old open-panel flags, without navigating.
            for (int i = 0; i < mAdapter.getItemCount(); i++) {
                Class item = mAdapter.get(i);
                if (item.getFilter()) {
                    item.setFilter(false);
                    mAdapter.notifyItemRangeChanged(i, 1);
                }
            }
            finish();
            return;
        }
        if (!hasCategories()) return;
        // Let FragmentStatePagerAdapter restore its own pages and back stack.
        // Only resolve the selected category by ID after normal view restoration.
        int position = Math.max(0, categoryIndex(getResult().getTypes(), saved.getString("category")));
        clearCategorySelection();
        if (mBinding.pager.getCurrentItem() != position) mBinding.pager.setCurrentItem(position, false);
        mBinding.recycler.setSelectedPosition(position);
    }

    private Class categoryForId(String id) {
        if (mAdapter == null || !hasCurrentCategoryProfile()) return null;
        int position = categoryIndex(getResult().getTypes(), id);
        return position >= 0 && position < mAdapter.getItemCount()
                && id.equals(mAdapter.get(position).getTypeId()) ? mAdapter.get(position) : null;
    }

    public boolean isCategoryFilterVisible(String id) {
        Class item = categoryForId(id);
        return item != null && item.getFilter();
    }

    public void clearCategoryFilterPanel(String id) {
        Class item = categoryForId(id);
        if (item == null || !item.getFilter()) return;
        item.setFilter(false);
        mAdapter.notifyItemRangeChanged(mAdapter.indexOf(item), 1);
    }

    private void applyHomeContent(Result result) {
        boolean sameCatalog = sameHomeCatalog();
        if (sameCatalog && sameCategoryLayout(result)) {
            // A home refresh with unchanged category definitions is not a
            // navigation command: keep the current folder, filter and focus.
            setContent(getIntent(), result);
            return;
        }
        String selected = sameCatalog ? currentCategoryId() : null;
        clearCategorySelection();
        ((PageAdapter) mBinding.pager.getAdapter()).clearPages(mBinding.pager);
        setContent(getIntent(), result);
        setTypes();
        rememberHomeCatalog();
        setPager();
        if (hasCategories()) {
            int position = Math.max(0, categoryIndex(result.getTypes(), selected));
            mBinding.pager.setCurrentItem(position, false);
            selectCategory(position);
        }
    }

    private void selectCategory(int position) {
        mBinding.recycler.setSelectedPosition(position);
        mBinding.recycler.requestFocus();
    }

    private void onChildSelected(@Nullable RecyclerView.ViewHolder child) {
        clearCategorySelection();
        if (child == null) return;
        mOldView = child.itemView;
        mOldView.setSelected(true);
        mBinding.recycler.postDelayed(mSelectPage, 100);
    }

    private void clearCategorySelection() {
        mBinding.recycler.removeCallbacks(mSelectPage);
        if (mOldView != null) mOldView.setSelected(false);
        mOldView = null;
    }

    private void selectPage() {
        int position = mBinding.recycler.getSelectedPosition();
        if (position >= 0 && position < mAdapter.getItemCount()) mBinding.pager.setCurrentItem(position);
    }

    private boolean isFilterVisible() {
        Class type = getType();
        return type != null && type.getFilter();
    }

    private boolean selectCategoryForAction(Class item, int position) {
        if (!hasCategory(item, position)) return false;
        if (position != mBinding.pager.getCurrentItem()) {
            // A remote confirmation can arrive before the delayed focus selection.
            mBinding.recycler.removeCallbacks(mSelectPage);
            mBinding.pager.setCurrentItem(position, false);
        }
        return position == mBinding.pager.getCurrentItem() && hasCategory(item, position);
    }

    private void updateFilter(Class item) {
        int position = mAdapter.indexOf(item);
        if (!hasCategory(item, position) || position != mBinding.pager.getCurrentItem()) return;
        FolderFragment fragment = getFragment();
        if (!item.getFilter() && !fragment.hasFilters()) return;
        item.setFilter(!item.getFilter());
        fragment.toggleFilter(item.getFilter());
        mAdapter.notifyItemRangeChanged(position, 1);
    }

    private boolean hasCategory(Class item, int position) {
        return position >= 0 && mAdapter.get(position) == item;
    }

    public void closeFilter() {
        if (isFilterVisible()) updateFilter(getType());
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onRefreshEvent(RefreshEvent event) {
        if (event.getType() == RefreshEvent.Type.CATEGORY && hasCategories()) getFragment().onRefresh();
    }

    private boolean currentHomeEvent(RefreshEvent.HomeContentLoaded event) {
        VodConfig catalog = VodConfig.get();
        return event != null && event.result() != null && !isFinishing() && !isDestroyed()
                && getIntent().getBooleanExtra("home", false) && hasCurrentCategoryProfile()
                && event.profile() == catalog.getSelectedConfig() && event.site() == catalog.getHome()
                && event.site().getKey().equals(getKey());
    }

    @Subscribe(threadMode = ThreadMode.MAIN)
    public void onHomeContentLoaded(RefreshEvent.HomeContentLoaded event) {
        if (!currentHomeEvent(event)) return;
        mPendingHomeContent = event;
        scheduleHomeUpdate();
    }

    private void scheduleHomeUpdate() {
        if (mBinding == null || !mReadyForHomeUpdate || getSupportFragmentManager().isStateSaved()) return;
        mBinding.recycler.removeCallbacks(mApplyHomeUpdate);
        mBinding.recycler.post(mApplyHomeUpdate);
    }

    private void applyPendingHomeContent() {
        if (!mReadyForHomeUpdate || getSupportFragmentManager().isStateSaved()) return;
        RefreshEvent.HomeContentLoaded event = mPendingHomeContent;
        mPendingHomeContent = null;
        if (currentHomeEvent(event)) applyHomeContent(event.result());
    }

    @Override
    protected void onPostResume() {
        super.onPostResume();
        restoreNavigation();
        if (isFinishing()) return;
        mReadyForHomeUpdate = true;
        if (mPendingHomeContent != null) scheduleHomeUpdate();
    }

    @Override
    protected void onPause() {
        mReadyForHomeUpdate = false;
        if (mBinding != null) mBinding.recycler.removeCallbacks(mApplyHomeUpdate);
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        mPendingHomeContent = null;
        mReadyForHomeUpdate = false;
        if (mBinding != null) {
            mBinding.recycler.removeCallbacks(mSelectPage);
            mBinding.recycler.removeCallbacks(mApplyHomeUpdate);
        }
        super.onDestroy();
    }

    @Override
    public void onItemClick(Class item) {
        if (selectCategoryForAction(item, mAdapter.indexOf(item))) updateFilter(item);
    }

    @Override
    public void onRefresh(Class item) {
        if (selectCategoryForAction(item, mAdapter.indexOf(item))) getFragment().onRefresh();
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (KeyUtil.isMenuKey(event) && !event.isCanceled() && hasCategories()) {
            int position = mBinding.recycler.getSelectedPosition();
            if (mBinding.recycler.hasFocus() && position >= 0 && position < mAdapter.getItemCount()) onItemClick(mAdapter.get(position));
            else updateFilter(getType());
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    protected void onBackInvoked() {
        if (!hasCategories()) super.onBackInvoked();
        else if (isFilterVisible()) closeFilter();
        else navigateCategoryBack();
    }

    private void navigateCategoryBack() {
        FolderFragment fragment = getFragment();
        if (fragment.moveToTop()) return;
        if (fragment.canBack()) fragment.goBack();
        else super.onBackInvoked();
    }

    class PageAdapter extends CategoryPagerAdapter {

        public PageAdapter(@NonNull FragmentManager fm) {
            super(fm);
        }

        @NonNull
        @Override
        public Fragment getItem(int position) {
            Class type = mAdapter.get(position);
            return FolderFragment.newInstance(getKey(), type);
        }

        @Override
        public int getCount() {
            return mAdapter.getItemCount();
        }
    }
}
