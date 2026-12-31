package com.fongmi.android.tv.ui.custom;

import android.icu.text.BreakIterator;
import android.text.Editable;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.ActivitySearchBinding;
import com.fongmi.android.tv.ui.adapter.KeyboardAdapter;

import java.util.Locale;

public class CustomKeyboard implements KeyboardAdapter.OnClickListener {

    private static final int KEYBOARD_LIMIT = 20;

    private record TextRange(int start, int end) {
        boolean isEmpty() {
            return start == end;
        }
    }

    private final ActivitySearchBinding binding;
    private final Callback callback;
    private KeyboardAdapter adapter;

    public static void init(Callback callback, ActivitySearchBinding binding) {
        new CustomKeyboard(callback, binding).initView();
    }

    public CustomKeyboard(Callback callback, ActivitySearchBinding binding) {
        this.callback = callback;
        this.binding = binding;
    }

    private void initView() {
        binding.keyboard.setItemAnimator(null);
        binding.keyboard.setHasFixedSize(false);
        binding.keyboard.addItemDecoration(new SpaceItemDecoration(7, 8));
        binding.keyboard.setAdapter(adapter = new KeyboardAdapter(this));
    }

    @Override
    public void onTextClick(String text) {
        if (text.isEmpty()) return;
        Editable value = binding.keyword.getText();
        TextRange range = wholeCharacters(value, selection(value));
        int remaining = value.length() - (range.end() - range.start());
        // A title supplied by another search input may already exceed the on-screen keyboard's limit.
        if (remaining + text.length() > Math.max(KEYBOARD_LIMIT, value.length())) return;
        value.replace(range.start(), range.end(), text);
        placeEditedCursor(value, range.start() + Math.max(0, value.length() - remaining), true);
    }

    @Override
    public void onIconClick(int resId) {
        if (resId == R.drawable.ic_setting_home) callback.showDialog();
        else if (resId == R.drawable.ic_keyboard_remote) callback.onRemote();
        else if (resId == R.drawable.ic_keyboard_search) callback.onSearch();
        else if (resId == R.drawable.ic_keyboard_left) moveCursor(true);
        else if (resId == R.drawable.ic_keyboard_right) moveCursor(false);
        else if (resId == R.drawable.ic_keyboard_back) onBackspace();
        else if (resId == R.drawable.ic_keyboard) adapter.toggle();
    }

    private TextRange selection(Editable value) {
        int start = binding.keyword.getSelectionStart();
        int end = binding.keyword.getSelectionEnd();
        int length = value.length();
        if (start < 0 || end < 0) return new TextRange(length, length);
        return new TextRange(Math.min(Math.min(start, end), length), Math.min(Math.max(start, end), length));
    }

    private BreakIterator characters(Editable value) {
        BreakIterator iterator = BreakIterator.getCharacterInstance(Locale.ROOT);
        iterator.setText(value.toString());
        return iterator;
    }

    private TextRange wholeCharacters(Editable value, TextRange range) {
        BreakIterator iterator = characters(value);
        int start = range.start();
        int end = range.end();
        if (!iterator.isBoundary(end)) end = iterator.following(end);
        if (range.isEmpty()) return new TextRange(end, end);
        if (!iterator.isBoundary(start)) start = iterator.preceding(start);
        return new TextRange(start, end);
    }

    private void moveCursor(boolean left) {
        Editable value = binding.keyword.getText();
        TextRange range = selection(value);
        BreakIterator iterator = characters(value);
        int edge = left ? range.start() : range.end();
        int next = !range.isEmpty() && iterator.isBoundary(edge) ? edge : left ? iterator.preceding(edge) : iterator.following(edge);
        binding.keyword.setSelection(next == BreakIterator.DONE ? (left ? 0 : value.length()) : next);
    }

    private void onBackspace() {
        Editable value = binding.keyword.getText();
        TextRange range = selection(value);
        if (range.isEmpty() && range.start() == 0) return;
        int from;
        int to;
        if (range.isEmpty()) {
            BreakIterator iterator = characters(value);
            from = iterator.preceding(range.start());
            to = iterator.isBoundary(range.end()) ? range.end() : iterator.following(range.end());
        } else {
            TextRange adjusted = wholeCharacters(value, range);
            from = adjusted.start();
            to = adjusted.end();
        }
        value.delete(from, to);
        placeEditedCursor(value, from, false);
    }

    private void placeEditedCursor(Editable value, int offset, boolean forward) {
        int position = Math.min(value.length(), offset);
        if (position > 0 && position < value.length()) {
            // Editing can join the two sides into a new grapheme.
            BreakIterator iterator = characters(value);
            if (!iterator.isBoundary(position)) position = forward ? iterator.following(position) : iterator.preceding(position);
        }
        binding.keyword.setSelection(position);
    }

    @Override
    public boolean onLongClick(int resId) {
        if (resId != R.drawable.ic_keyboard_back) return false;
        binding.keyword.setText("");
        return true;
    }

    public interface Callback {

        void showDialog();

        void onRemote();

        void onSearch();
    }
}
