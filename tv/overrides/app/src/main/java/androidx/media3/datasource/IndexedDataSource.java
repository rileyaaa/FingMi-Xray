package androidx.media3.datasource;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.PlaybackException;
import java.io.IOException;
import java.util.Objects;

/** Random-access byte windows supplied by a bounded, playback-owned chunk reader. */
public final class IndexedDataSource extends BaseDataSource {
    public record Chunk(long position, byte[] data) {
        public Chunk {
            Objects.requireNonNull(data);
            if (position < 0 || data.length == 0 || position > Long.MAX_VALUE - data.length)
                throw new IllegalArgumentException("Invalid indexed chunk");
        }
    }
    public interface Reader extends AutoCloseable {
        long getLength();
        Chunk getChunk(long position) throws IOException;
        default void checkReadable() throws IOException {}
        @Override default void close() throws IOException {}
    }
    @FunctionalInterface public interface Opener { Reader open(Uri uri) throws IOException; }
    private final Opener opener;
    private Reader reader;
    private Uri uri;
    private long position, remaining;
    private Chunk chunk;
    private boolean started;
    public IndexedDataSource(Opener opener, boolean network) { super(network); this.opener = Objects.requireNonNull(opener); }
    @Override public long open(DataSpec spec) throws IOException {
        if (reader != null) throw new IOException("Indexed source already open");
        transferInitializing(spec);
        reader = Objects.requireNonNull(opener.open(spec.uri));
        reader.checkReadable();
        long length = reader.getLength();
        if (length < 0 && length != C.LENGTH_UNSET || spec.position < 0 ||
                length != C.LENGTH_UNSET && spec.position > length)
            throw new DataSourceException(PlaybackException.ERROR_CODE_IO_READ_POSITION_OUT_OF_RANGE);
        position = spec.position;
        remaining = length == C.LENGTH_UNSET ? spec.length : length - position;
        if (spec.length != C.LENGTH_UNSET) remaining = remaining == C.LENGTH_UNSET ? spec.length : Math.min(remaining,spec.length);
        uri = spec.uri; chunk = null; started = true;
        transferStarted(spec);
        return remaining;
    }
    @Override public int read(byte[] buffer, int offset, int length) throws IOException {
        Objects.checkFromIndexSize(offset,length,buffer.length);
        if (length == 0) return 0;
        if (reader == null || !started) throw new IOException("Indexed source closed");
        reader.checkReadable();
        if (remaining == 0) return C.RESULT_END_OF_INPUT;
        if (chunk == null || position < chunk.position() || position >= chunk.position() + chunk.data().length)
            chunk = reader.getChunk(position);
        if (chunk == null) {
            if (remaining == C.LENGTH_UNSET) return C.RESULT_END_OF_INPUT;
            throw new IOException("Missing indexed bytes before declared end");
        }
        long at = position - chunk.position();
        if (at < 0 || at >= chunk.data().length) throw new IOException("Index returned an unrelated chunk");
        int count = Math.min(length,chunk.data().length - (int)at);
        if (remaining != C.LENGTH_UNSET) count = (int)Math.min(count,remaining);
        System.arraycopy(chunk.data(),(int)at,buffer,offset,count);
        position = Math.addExact(position,count);
        if (remaining != C.LENGTH_UNSET) remaining -= count;
        bytesTransferred(count);
        return count;
    }
    @Override public Uri getUri() { return uri; }
    @Override public void close() throws IOException {
        Reader previous = reader; reader = null; uri = null; chunk = null;
        boolean notify = started; started = false;
        try { if (previous != null) previous.close(); }
        finally { if (notify) transferEnded(); }
    }
}
