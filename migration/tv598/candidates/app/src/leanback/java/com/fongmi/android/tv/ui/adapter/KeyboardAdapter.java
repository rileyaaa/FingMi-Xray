package com.fongmi.android.tv.ui.adapter;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.databinding.AdapterKeyboardIconBinding;
import com.fongmi.android.tv.databinding.AdapterKeyboardTextBinding;
import com.fongmi.android.tv.setting.Setting;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Objects;


public class KeyboardAdapter extends RecyclerView.Adapter<RecyclerView.ViewHolder> {

    private final List<Integer> icons = Arrays.asList(R.drawable.ic_keyboard_remote, R.drawable.ic_keyboard_left, R.drawable.ic_keyboard_right, R.drawable.ic_keyboard_back, R.drawable.ic_keyboard_search, R.drawable.ic_keyboard, R.drawable.ic_setting_home);
    private final List<String> enList = Arrays.asList("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X", "Y", "Z", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9");
    private final List<String> twList = Arrays.asList("ㄅ", "ㄆ", "ㄇ", "ㄈ", "ㄉ", "ㄊ", "ㄋ", "ㄌ", "ㄍ", "ㄎ", "ㄏ", "ㄐ", "ㄑ", "ㄒ", "ㄓ", "ㄔ", "ㄕ", "ㄖ", "ㄗ", "ㄘ", "ㄙ", "ㄧ", "ㄨ", "ㄩ", "ㄚ", "ㄛ", "ㄜ", "ㄝ", "ㄞ", "ㄟ", "ㄠ", "ㄡ", "ㄢ", "ㄣ", "ㄤ", "ㄥ", "ㄦ", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9");
    private final OnClickListener listener;
    private final List<Object> mItems;
    private boolean zhuyin;
    private long textGeneration;

    public KeyboardAdapter(OnClickListener listener) {
        this.mItems = new ArrayList<>();
        this.listener = listener;
        zhuyin = Setting.isZhuyin();
        this.mItems.addAll(icons);
        this.mItems.addAll(zhuyin ? twList : enList);
    }

    public interface OnClickListener {

        void onTextClick(String text);

        void onIconClick(int resId);

        boolean onLongClick(int resId);
    }

    public void toggle() {
        // Another search screen may have changed the preference since this layout was bound.
        zhuyin = !zhuyin;
        Setting.putZhuyin(zhuyin);
        textGeneration++;
        int start = icons.size();
        int removed = mItems.size() - start;
        mItems.subList(start, mItems.size()).clear();
        notifyItemRangeRemoved(start, removed);
        List<String> keys = zhuyin ? twList : enList;
        mItems.addAll(keys);
        notifyItemRangeInserted(start, keys.size());
    }

    @Override
    public int getItemViewType(int position) {
        return mItems.get(position) instanceof String ? 0 : 1;
    }

    @Override
    public int getItemCount() {
        return mItems.size();
    }

    @NonNull
    @Override
    public RecyclerView.ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        if (viewType == 0) return new TextHolder(AdapterKeyboardTextBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
        else return new IconHolder(AdapterKeyboardIconBinding.inflate(LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull RecyclerView.ViewHolder holder, int position) {
        Object key = mItems.get(position);
        switch (getItemViewType(position)) {
            case 0:
                TextHolder text = (TextHolder) holder;
                text.bindKey(key, position, textGeneration);
                text.binding.text.setText(key.toString());
                break;
            case 1:
                IconHolder icon = (IconHolder) holder;
                icon.bindKey(key, position, 0);
                icon.binding.icon.setImageResource((int) key);
                break;
        }
    }

    @Override
    public void onViewRecycled(@NonNull RecyclerView.ViewHolder holder) {
        if (holder instanceof KeyHolder key) key.bindKey(null, RecyclerView.NO_POSITION, -1);
        super.onViewRecycled(holder);
    }

    private Object getClickedKey(KeyHolder holder, View view) {
        int position = holder.getBindingAdapterPosition();
        // Text input belongs to the language and key displayed at key-down;
        // icon rows are unchanged by a language switch.
        if (view != holder.itemView || holder.getBindingAdapter() != this
                || !view.isAttachedToWindow() || !view.isShown() || !view.isEnabled()
                || position < 0 || position >= mItems.size() || holder.position != position
                || !Objects.equals(holder.key, mItems.get(position))
                || holder.key instanceof String && holder.owner != textGeneration) return null;
        return holder.key;
    }

    abstract static class KeyHolder extends RecyclerView.ViewHolder {
        Object key;
        int position = RecyclerView.NO_POSITION;
        long owner;

        KeyHolder(@NonNull View view) {
            super(view);
        }

        void bindKey(Object next, int row, long generation) {
            if (Objects.equals(key, next) && position == row && owner == generation) return;
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            key = next;
            position = row;
            owner = generation;
        }
    }

    class TextHolder extends KeyHolder implements View.OnClickListener {

        private final AdapterKeyboardTextBinding binding;

        TextHolder(@NonNull AdapterKeyboardTextBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
            itemView.setOnClickListener(this);
        }

        @Override
        public void onClick(View view) {
            if (getClickedKey(this, view) instanceof String text) listener.onTextClick(text);
        }
    }

    class IconHolder extends KeyHolder implements View.OnClickListener, View.OnLongClickListener {

        private final AdapterKeyboardIconBinding binding;

        IconHolder(@NonNull AdapterKeyboardIconBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
            itemView.setOnClickListener(this);
            itemView.setOnLongClickListener(this);
        }

        @Override
        public void onClick(View view) {
            if (getClickedKey(this, view) instanceof Integer resId) listener.onIconClick(resId);
        }

        @Override
        public boolean onLongClick(View view) {
            return !(getClickedKey(this, view) instanceof Integer resId) || listener.onLongClick(resId);
        }
    }
}
