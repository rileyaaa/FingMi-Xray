package com.fongmi.android.tv.ui.activity;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextUtils;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;
import androidx.viewbinding.ViewBinding;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Word;
import com.fongmi.android.tv.databinding.ActivitySearchBinding;
import com.fongmi.android.tv.impl.Callback;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.ui.adapter.RecordAdapter;
import com.fongmi.android.tv.ui.adapter.WordAdapter;
import com.fongmi.android.tv.ui.base.BaseActivity;
import com.fongmi.android.tv.ui.custom.CustomKeyboard;
import com.fongmi.android.tv.ui.custom.CustomTextListener;
import com.fongmi.android.tv.ui.dialog.LocalConnectDialog;
import com.fongmi.android.tv.ui.dialog.SiteDialog;
import com.fongmi.android.tv.utils.KeyUtil;
import com.fongmi.android.tv.utils.Util;
import com.fongmi.android.tv.utils.ZhuToPin;
import com.github.catvod.net.OkHttp;
import com.google.android.flexbox.FlexDirection;
import com.google.android.flexbox.FlexboxLayoutManager;
import com.google.common.net.HttpHeaders;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.Objects;

import okhttp3.Call;
import okhttp3.Response;

public class SearchActivity extends BaseActivity implements WordAdapter.OnClickListener, RecordAdapter.OnClickListener, CustomKeyboard.Callback {

    // Hot results share one app-wide cache even when two search screens coexist.
    private static long sHotRequest;
    private static long sHotSaved;

    private ActivitySearchBinding mBinding;
    private final TvScreenMenuInput menuInput = new TvScreenMenuInput();
    private RecordAdapter mRecordAdapter;
    private WordAdapter mWordAdapter;
    private Call mWordCall;
    private long mWordRevision;
    private long mWordRender;
    private boolean mWordSelectionReady;
    private boolean mOpeningCollect;
    private boolean mCollectCovered;
    private boolean mRestoringEditor;

    public static void start(Activity activity) {
        activity.startActivity(new Intent(activity, SearchActivity.class));
    }

    public static void start(Activity activity, String keyword) {
        Intent intent = new Intent(activity, SearchActivity.class);
        intent.putExtra("keyword", keyword);
        activity.startActivity(intent);
    }

    private String getKeyword() {
        String keyword = getIntent().getStringExtra("keyword");
        return keyword != null ? keyword : "";
    }

    private boolean empty() {
        return mBinding.keyword.getText().toString().trim().isEmpty();
    }

    @Override
    protected ViewBinding getBinding() {
        return mBinding = ActivitySearchBinding.inflate(getLayoutInflater());
    }

    @Override
    protected void initView(Bundle savedInstanceState) {
        mBinding.mic.restoreInputState(savedInstanceState);
        CustomKeyboard.init(this, mBinding);
        setRecyclerView();
        String keyword = getKeyword();
        setKeyword(keyword);
        // An Intent prefill auto-searches only on entry, not when Android restores this screen.
        if (savedInstanceState == null) {
            getWord(keyword);
            onSearch();
        }
    }

    @Override
    protected void onRestoreInstanceState(@NonNull Bundle savedInstanceState) {
        mRestoringEditor = true;
        try {
            super.onRestoreInstanceState(savedInstanceState);
        } finally {
            mRestoringEditor = false;
        }
        // Restoring the editor normally triggers its watcher. Cover an unchanged or absent editor state.
        if (mWordRevision == 0) getWord(mBinding.keyword.getText().toString());
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        mBinding.mic.saveInputState(outState);
        super.onSaveInstanceState(outState);
    }

    @Override
    protected void initEvent() {
        mBinding.keyword.setOnEditorActionListener((textView, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE) onSearch();
            return true;
        });
        mBinding.keyword.addTextChangedListener(new CustomTextListener() {
            @Override
            public void afterTextChanged(Editable s) {
                if (!mRestoringEditor) mBinding.mic.invalidateInput();
                getWord(s.toString());
            }
        });
        mBinding.mic.setOnClickListener(v -> mBinding.mic.start());
        mBinding.mic.setListener(this, new CustomTextListener() {
            @Override
            public void onResults(String result) {
                if (!result.isEmpty()) setKeyword(result);
                mBinding.keyword.requestFocus();
            }
        });
    }

    private void setRecyclerView() {
        mBinding.wordRecycler.setItemAnimator(null);
        mBinding.wordRecycler.setHasFixedSize(false);
        mBinding.wordRecycler.setLayoutManager(new FlexboxLayoutManager(this, FlexDirection.ROW));
        mBinding.wordRecycler.setAdapter(mWordAdapter = new WordAdapter(this::onWordClick));
        mBinding.recordRecycler.setHasFixedSize(false);
        mBinding.recordRecycler.setLayoutManager(new FlexboxLayoutManager(this, FlexDirection.ROW));
        mBinding.recordRecycler.setAdapter(mRecordAdapter = new RecordAdapter(this));
    }

    private void setKeyword(String text) {
        mBinding.keyword.setText(text);
        mBinding.keyword.setSelection(text.length());
    }

    private void getWord(String text) {
        String query = text.trim();
        long revision = ++mWordRevision;
        mWordSelectionReady = false;
        cancelWordCall();
        if (query.isEmpty()) getHot(revision);
        else getSuggest(query, revision);
    }

    private void cancelWordCall() {
        Call call = mWordCall;
        mWordCall = null;
        if (call != null) call.cancel();
    }

    private void getHot(long revision) {
        mBinding.word.setText(R.string.search_hot);
        showWords(usableWords(Setting.getHot()), "", revision);
        requestWords(OkHttp.newCall("https://api.web.360kan.com/v1/rank?cat=1", Map.of(HttpHeaders.REFERER, "https://www.360kan.com/rank/general")), "", revision, ++sHotRequest);
    }

    private void getSuggest(String query, long revision) {
        mBinding.word.setText(R.string.search_suggest);
        mWordAdapter.clear();
        requestWords(OkHttp.newCall("https://suggest.video.iqiyi.com/?if=mobile&key=" + Uri.encode(ZhuToPin.get(query))), query, revision, 0);
    }

    private void requestWords(Call call, String query, long revision, long hotRequest) {
        mWordCall = call;
        call.enqueue(getCallback(query, revision, hotRequest));
    }

    private Callback getCallback(String query, long revision, long hotRequest) {
        return new Callback() {
            @Override
            public void onResponse(@NonNull Call call, @NonNull Response response) throws IOException {
                try (response) {
                    if (!response.isSuccessful() || response.body() == null) return;
                    String result = response.body().string();
                    if (TextUtils.isEmpty(result)) return;
                    App.post(() -> setAdapter(call, result, query, revision, hotRequest));
                }
            }
        };
    }

    private boolean ownsWords(String query, long revision) {
        // Repeating the same text still represents a different request.
        return revision == mWordRevision && !isFinishing() && !isDestroyed()
                && query.equals(mBinding.keyword.getText().toString().trim());
    }

    private void setAdapter(Call call, String result, String query, long revision, long hotRequest) {
        if (mWordCall != call || !ownsWords(query, revision)) return;
        mWordCall = null;
        List<Word.Data> words = usableWords(result);
        if (query.isEmpty()) {
            // An empty or malformed public recommendation response must not erase a usable cache.
            if (words.isEmpty()) return;
            if (hotRequest > sHotSaved) {
                sHotSaved = hotRequest;
                Setting.putHot(result);
            } else {
                words = usableWords(Setting.getHot());
            }
        }
        showWords(words, query, revision);
    }

    private static List<Word.Data> usableWords(String result) {
        return Word.objectFrom(result).getData().stream().filter(Objects::nonNull)
                .filter(item -> !item.getTitle().trim().isEmpty()).toList();
    }

    private void showWords(List<Word.Data> words, String query, long revision) {
        long render = ++mWordRender;
        mWordSelectionReady = false;
        mWordAdapter.setItems(words, () -> {
            if (render == mWordRender && ownsWords(query, revision)) mWordSelectionReady = true;
        });
    }

    private void onWordClick(String text) {
        if (mWordSelectionReady && !isFinishing() && !isDestroyed()) onItemClick(text);
    }

    @Override
    public void onItemClick(String text) {
        if (text == null || mOpeningCollect || isFinishing() || isDestroyed()) return;
        setKeyword(text);
        onSearch();
    }

    @Override
    public void onDataChanged(int size) {
        mBinding.recordLayout.setVisibility(size == 0 ? View.GONE : View.VISIBLE);
        if (size == 0 && !focusFirst(mBinding.wordRecycler)) mBinding.keyword.requestFocus();
    }

    @Override
    public void onSearch() {
        if (mOpeningCollect || isFinishing() || isDestroyed() || empty()) return;
        String keyword = mBinding.keyword.getText().toString().trim();
        // The Activity launch is asynchronous. A second OK/IME action is not
        // a second search until this screen has actually been covered and resumed.
        mOpeningCollect = true;
        mBinding.mic.invalidateInput();
        try {
            Util.hideKeyboard(mBinding.keyword);
            CollectActivity.start(this, keyword);
        } catch (RuntimeException failure) {
            mOpeningCollect = false;
            throw failure;
        }
    }

    @Override
    public void showDialog() {
        SiteDialog.create().search().show(this);
    }

    @Override
    public void onRemote() {
        LocalConnectDialog.show(this, "search");
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (menuInput.handle(event, hasWindowFocus() && !isFinishing() && !isDestroyed(), this::showDialog)) return true;
        if (event.getKeyCode() == KeyEvent.KEYCODE_BACK && event.getAction() == KeyEvent.ACTION_DOWN) menuInput.retire();
        if (KeyUtil.isActionDown(event) && findFocus(event)) return true;
        return super.dispatchKeyEvent(event);
    }

    private boolean findFocus(KeyEvent event) {
        View current = getCurrentFocus();
        if (current == null) return false;
        if (current == mBinding.keyword) return handleKeywordKey(event);
        View inKeyboard = mBinding.keyboard.findContainingItemView(current);
        View inWord = mBinding.wordRecycler.findContainingItemView(current);
        View inRecord = mBinding.recordRecycler.findContainingItemView(current);
        if (inKeyboard != null) return handleKeyboardKey(event, inKeyboard);
        if (inRecord != null) return handleRecordKey(event, inRecord);
        if (inWord != null) return handleWordKey(event, inWord);
        return false;
    }

    private View findNearestInLastRow(RecyclerView rv, int targetLeft) {
        if (rv.getChildCount() == 0) return null;
        int lastTop = rv.getChildAt(rv.getChildCount() - 1).getTop();
        View nearest = null;
        int minDist = Integer.MAX_VALUE;
        for (int i = 0; i < rv.getChildCount(); i++) {
            View child = rv.getChildAt(i);
            if (child.getTop() == lastTop) {
                int dist = Math.abs(child.getLeft() - targetLeft);
                if (dist < minDist) {
                    minDist = dist;
                    nearest = child;
                }
            }
        }
        return nearest;
    }

    private boolean isFirstRow(RecyclerView rv, View item) {
        View first = rv.getChildAt(0);
        return first != null && item.getTop() == first.getTop();
    }

    private boolean isLastRow(RecyclerView rv, View item) {
        View last = rv.getChildAt(rv.getChildCount() - 1);
        return last != null && item.getTop() == last.getTop();
    }

    private boolean isFirstInRow(RecyclerView rv, View focused) {
        int top = focused.getTop();
        int left = focused.getLeft();
        for (int i = 0; i < rv.getChildCount(); i++) {
            View child = rv.getChildAt(i);
            if (child.getTop() == top && child.getLeft() < left) return false;
        }
        return true;
    }

    private boolean isLastInRow(RecyclerView rv, View focused) {
        int top = focused.getTop();
        int right = focused.getRight();
        for (int i = 0; i < rv.getChildCount(); i++) {
            View child = rv.getChildAt(i);
            if (child.getTop() == top && child.getRight() > right) return false;
        }
        return true;
    }

    private boolean handleKeywordKey(KeyEvent event) {
        if (!KeyUtil.isRightKey(event) || !event.hasNoModifiers()) return false;
        int length = mBinding.keyword.getText().length();
        if (mBinding.keyword.getSelectionStart() != length || mBinding.keyword.getSelectionEnd() != length) return false;
        boolean hasRecord = mBinding.recordLayout.getVisibility() == View.VISIBLE;
        return focusFirst(hasRecord ? mBinding.recordRecycler : mBinding.wordRecycler);
    }

    private boolean handleKeyboardKey(KeyEvent event, View item) {
        if (KeyUtil.isUpKey(event) && isFirstRow(mBinding.keyboard, item)) {
            mBinding.keyword.requestFocus();
            return true;
        }
        if (KeyUtil.isLeftKey(event) && isFirstInRow(mBinding.keyboard, item)) return true;
        return KeyUtil.isDownKey(event) && isLastRow(mBinding.keyboard, item);
    }

    private boolean handleWordKey(KeyEvent event, View item) {
        if (KeyUtil.isRightKey(event)) return isLastInRow(mBinding.wordRecycler, item);
        if (KeyUtil.isDownKey(event)) return isLastRow(mBinding.wordRecycler, item);
        if (KeyUtil.isUpKey(event) && isFirstRow(mBinding.wordRecycler, item)) {
            if (mBinding.recordLayout.getVisibility() == View.VISIBLE) {
                View child = findNearestInLastRow(mBinding.recordRecycler, item.getLeft());
                if (child != null && child.requestFocus()) {
                    mBinding.scroll.smoothScrollTo(0, 0);
                    return true;
                }
            }
            return mBinding.keyword.requestFocus();
        }
        return false;
    }

    private boolean handleRecordKey(KeyEvent event, View item) {
        if (KeyUtil.isRightKey(event)) return isLastInRow(mBinding.recordRecycler, item);
        if (KeyUtil.isUpKey(event)) return isFirstRow(mBinding.recordRecycler, item) && mBinding.keyword.requestFocus();
        if (KeyUtil.isDownKey(event) && isLastRow(mBinding.recordRecycler, item)) return focusFirst(mBinding.wordRecycler);
        return false;
    }

    private boolean focusFirst(RecyclerView rv) {
        View child = rv.getChildAt(0);
        return child != null && child.requestFocus();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) menuInput.retire();
    }

    @Override
    protected void onBackInvoked() {
        mBinding.mic.invalidateInput();
        menuInput.retire();
        super.onBackInvoked();
    }

    @Override
    protected void onPause() {
        if (mOpeningCollect) mCollectCovered = true;
        mBinding.mic.pauseInput();
        menuInput.retire();
        super.onPause();
        mBinding.mic.setFocusable(false);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (mCollectCovered) {
            mOpeningCollect = false;
            mCollectCovered = false;
        }
        mBinding.mic.setFocusable(true);
        mRecordAdapter.reload();
        mBinding.keyword.requestFocus();
        mBinding.mic.resumeInput();
    }

    @Override
    protected void onDestroy() {
        menuInput.retire();
        mWordRevision++;
        mWordSelectionReady = false;
        cancelWordCall();
        super.onDestroy();
        mBinding.mic.destroy();
    }
}
