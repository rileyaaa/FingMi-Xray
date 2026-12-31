package androidx.media3.datasource.okhttp;

import android.graphics.Bitmap;
import androidx.media3.common.util.BitmapLoader;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.MoreExecutors;
import com.google.common.util.concurrent.SettableFuture;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Objects;
import java.util.concurrent.ExecutionException;
import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.Response;

/** Bounded artwork download using the caller's already scoped OkHttp call. */
public final class OkHttpBitmapLoader {
    private final BitmapLoader decoder;
    private final int limit;
    public OkHttpBitmapLoader(BitmapLoader decoder, int maxBytes) {
        if (maxBytes <= 0) throw new IllegalArgumentException("Invalid artwork limit");
        this.decoder = Objects.requireNonNull(decoder); limit = maxBytes;
    }
    public ListenableFuture<Bitmap> loadBitmap(Call call) {
        Objects.requireNonNull(call);
        SettableFuture<Bitmap> result = SettableFuture.create();
        result.addListener(() -> { if (result.isCancelled()) call.cancel(); }, MoreExecutors.directExecutor());
        call.enqueue(new Callback() {
            @Override public void onFailure(Call call, IOException error) { result.setException(error); }
            @Override public void onResponse(Call call, Response response) {
                try (response) {
                    if (result.isCancelled()) return;
                    if (!response.isSuccessful() || response.body() == null) throw new IOException("Artwork HTTP failure");
                    long size = response.body().contentLength();
                    if (size > limit) throw new IOException("Artwork exceeds byte limit");
                    ByteArrayOutputStream out = new ByteArrayOutputStream(size >= 0 ? (int)size : Math.min(limit,8192));
                    try (InputStream input = response.body().byteStream()) {
                        byte[] buffer = new byte[8192];
                        for (int read; (read = input.read(buffer)) != -1;) {
                            if (result.isCancelled()) return;
                            if (read > limit - out.size()) throw new IOException("Artwork exceeds byte limit");
                            out.write(buffer,0,read);
                        }
                    }
                    ListenableFuture<Bitmap> decoded = decoder.decodeBitmap(out.toByteArray());
                    result.addListener(() -> { if (result.isCancelled()) decoded.cancel(false); }, MoreExecutors.directExecutor());
                    result.setFuture(decoded);
                } catch (IOException | RuntimeException error) { result.setException(error); }
            }
        });
        return result;
    }
}
