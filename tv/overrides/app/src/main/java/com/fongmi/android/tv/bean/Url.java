package com.fongmi.android.tv.bean;

import android.net.Uri;
import android.text.TextUtils;

import androidx.annotation.Nullable;

import com.fongmi.android.tv.App;
import com.github.catvod.utils.Auth;
import com.github.catvod.utils.UriUtil;
import com.google.gson.JsonElement;
import com.google.gson.annotations.SerializedName;

import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;

public class Url {

    @SerializedName("values")
    private List<Value> values;
    @SerializedName("position")
    private int position;

    private transient Map<Value, Auth.Context> smbAuth;

    public static Url objectFrom(JsonElement element) {
        try {
            return App.gson().fromJson(element, Url.class);
        } catch (Exception e) {
            return create();
        }
    }

    public static Url create() {
        return new Url();
    }

    public List<Value> getValues() {
        return values = values == null ? new ArrayList<>() : values;
    }

    public int getPosition() {
        return position;
    }

    public Uri uri() {
        return UriUtil.uri(v());
    }

    public boolean captureSmbAuth() {
        for (Value value : getValues()) {
            String source = value.getV();
            Uri uri = Uri.parse(source);
            Uri clean = Auth.stripSmbUserInfo(uri);
            if (clean == uri) continue;
            Auth.Context auth = Auth.captureSmb(source);
            if (auth == null) throw new IllegalArgumentException("Invalid SMB playback URL");
            if (smbAuth == null) smbAuth = new IdentityHashMap<>();
            smbAuth.put(value, auth);
            value.setV(clean.toString());
        }
        return smbAuth != null;
    }

    @Nullable
    public Auth.Context getSmbAuth() {
        if (smbAuth == null || position < 0) return null;
        List<Value> sources = getValues();
        return position < sources.size() ? smbAuth.get(sources.get(position)) : null;
    }

    public String v() {
        return v(getPosition());
    }

    private Value valueAt(int position) {
        return position < 0 || position >= getValues().size() ? null : getValues().get(position);
    }

    public String v(int position) {
        Value item = valueAt(position);
        return item == null ? "" : item.getV();
    }

    public String n(int position) {
        Value item = valueAt(position);
        return item == null ? "" : item.getN();
    }

    public Url add(String v) {
        getValues().add(Value.create(v));
        return this;
    }

    public Url add(String n, String v) {
        getValues().add(Value.create(n, v));
        return this;
    }

    public Url replace(String url) {
        Value item = valueAt(getPosition());
        if (item == null) {
            position = getValues().size();
            add(url);
        } else item.setV(url);
        return this;
    }

    public Url set(int position) {
        // Empty and incomplete quality lists have no selectable negative index.
        this.position = Math.max(0, Math.min(position, getValues().size() - 1));
        return this;
    }

    public boolean isEmpty() {
        return getValues().isEmpty() || TextUtils.isEmpty(v());
    }

    public boolean isMulti() {
        return getValues().size() > 1;
    }
}
