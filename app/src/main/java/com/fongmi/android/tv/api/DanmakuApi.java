package com.fongmi.android.tv.api;

import android.net.Uri;
import android.text.TextUtils;

import androidx.collection.ArrayMap;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.bean.Danmaku;
import com.fongmi.android.tv.impl.ApiCallback;
import com.fongmi.android.tv.setting.DanmakuSetting;
import com.fongmi.android.tv.utils.ResUtil;
import com.github.catvod.net.OkHttp;
import com.github.catvod.utils.Trans;

import java.io.IOException;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Consumer;

import okhttp3.Call;
import okhttp3.Request;
import okhttp3.Response;

public final class DanmakuApi {

    private static final AtomicInteger NEXT_TAG = new AtomicInteger();
    private static final DanmakuApi AUTOMATIC = new DanmakuApi();

    private final String tag = DanmakuApi.class.getSimpleName() + NEXT_TAG.incrementAndGet();
    private final AtomicInteger requestId = new AtomicInteger();
    private final AtomicReference<Call> pending = new AtomicReference<>();

    public static boolean canSearch() {
        return DanmakuSetting.isLoad() && DanmakuSetting.isAuto() && !TextUtils.isEmpty(DanmakuSetting.getEffectiveApiUrl());
    }

    public static void cancelAutomaticSearch() {
        AUTOMATIC.cancel();
    }

    public static void search(String name, String episode, Consumer<Danmaku> found) {
        searchInPlayback(name, episode, null, found);
    }

    public static void searchInPlayback(String name, String episode, Call.Factory scope, Consumer<Danmaku> found) {
        AUTOMATIC.search(name, episode, scope, items -> items.stream().findFirst().ifPresent(found), error -> {});
    }

    public void cancel() {
        requestId.incrementAndGet();
        // Scoped players have their own dispatchers. Never cancel unrelated player traffic.
        Call current = pending.getAndSet(null);
        if (current != null) current.cancel();
    }

    public void search(String name, String episode, Consumer<List<Danmaku>> success, Consumer<Exception> error) {
        search(name, episode, null, success, error);
    }

    public void search(String name, String episode, Call.Factory scope, Consumer<List<Danmaku>> success, Consumer<Exception> error) {
        searchAt(DanmakuSetting.getEffectiveApiUrl(), name, episode, scope, success, error);
    }

    public void searchAt(String endpoint, String name, String episode, Call.Factory scope,
                         Consumer<List<Danmaku>> success, Consumer<Exception> error) {
        cancel();
        int id = requestId.get();
        Call call;
        try {
            call = newCall(endpoint, name, episode, scope);
        } catch (IllegalArgumentException e) {
            ApiCallback.post(id, requestId, () -> error.accept(new IOException(ResUtil.getString(R.string.error_play_url), e)));
            return;
        }
        pending.set(call);
        call.enqueue(new ApiCallback<>(id, requestId, response -> Danmaku.arrayFrom(read(response)), items -> {
            if (pending.compareAndSet(call, null)) success.accept(items);
        }, exception -> {
            if (pending.compareAndSet(call, null)) error.accept(exception);
        }));
    }

    private Call newCall(String url, String name, String episode, Call.Factory scope) {
        name = Trans.t2s(name);
        episode = Trans.t2s(episode);
        return url.contains("{name}") || url.contains("{episode}") ? getCall(url, name, episode, scope) : postCall(url, name, episode, scope);
    }

    private Call getCall(String url, String name, String episode, Call.Factory scope) {
        String address = url.replace("{name}", Uri.encode(name)).replace("{episode}", Uri.encode(episode));
        if (scope == null) return OkHttp.newCall(address, tag);
        return scope.newCall(new Request.Builder().url(address).tag(tag).build());
    }

    private Call postCall(String url, String name, String episode, Call.Factory scope) {
        ArrayMap<String, String> params = new ArrayMap<>();
        params.put("name", name);
        params.put("episode", episode);
        if (scope == null) return OkHttp.newCall(url, OkHttp.toBody(params), tag);
        return scope.newCall(new Request.Builder().url(url).post(OkHttp.toBody(params)).tag(tag).build());
    }

    private static String read(Response response) throws IOException {
        String text = response.body().string();
        if (!response.isSuccessful()) throw new IOException("HTTP " + response.code() + " " + response.message());
        if (TextUtils.isEmpty(text)) throw new IOException(ResUtil.getString(R.string.error_empty));
        return text;
    }
}
