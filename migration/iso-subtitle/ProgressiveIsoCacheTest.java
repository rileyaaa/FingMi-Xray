package androidx.media3.datasource;

import static org.junit.Assert.*;

import android.net.Uri;
import androidx.media3.database.StandaloneDatabaseProvider;
import androidx.media3.datasource.cache.CacheDataSource;
import androidx.media3.datasource.cache.LeastRecentlyUsedCacheEvictor;
import androidx.media3.datasource.cache.SimpleCache;
import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public final class ProgressiveIsoCacheTest {
    @Rule public final TemporaryFolder temp = new TemporaryFolder();
    private static final Uri REMOTE = Uri.parse("https://example.invalid/disc.iso?token=fixture#edition=2");

    private SimpleCache cache() throws IOException {
        return new SimpleCache(temp.newFolder(), new LeastRecentlyUsedCacheEvictor(8 * 1024 * 1024),
                new StandaloneDatabaseProvider(RuntimeEnvironment.getApplication()));
    }

    private static byte[] fixture(int salt) {
        byte[] bytes = new byte[256 * 1024];
        for (int i = 0; i < bytes.length; i++) bytes[i] = (byte) (i * 17 + salt);
        return bytes;
    }

    private static DataSource.Factory factory(SimpleCache cache, byte[] data, AtomicInteger opens) {
        CacheDataSource.Factory base = new CacheDataSource.Factory().setCache(cache)
                .setCacheWriteDataSinkFactory(null)
                .setFlags(CacheDataSource.FLAG_IGNORE_CACHE_ON_ERROR)
                .setUpstreamDataSourceFactory(() -> new ByteArrayDataSource(uri -> {
                    opens.incrementAndGet();
                    return data;
                }));
        return ProgressiveIsoCache.withDiskCache(base, cache);
    }

    private static void sector(DataSource.Factory factory, Uri uri, byte[] expected, int at)
            throws IOException {
        try (IsoDataReader reader = new IsoDataReader(factory, uri)) {
            byte[] actual = new byte[2048];
            assertEquals(actual.length, reader.read(at, actual, 0, actual.length));
            assertArrayEquals(Arrays.copyOfRange(expected, at, at + actual.length), actual);
        }
    }

    @Test public void actualIsoReaderReopensFromDisk() throws Exception {
        SimpleCache cache = cache();
        try {
            byte[] data = fixture(1);
            AtomicInteger opens = new AtomicInteger();
            DataSource.Factory f = factory(cache, data, opens);
            sector(f, REMOTE, data, 0);
            assertEquals(1, opens.get());
            assertTrue(cache.getCacheSpace() >= 64 * 2048);
            assertEquals(1, cache.getKeys().size());
            assertFalse(cache.getKeys().iterator().next().contains("token"));
            sector(f, REMOTE, data, 0);
            assertEquals(1, opens.get());
            try (IsoDataReader reader = new IsoDataReader(f, REMOTE)) {
                reader.prefetchRange(2048, 4096);
                byte[] actual = new byte[2048];
                assertEquals(2048, reader.read(2048, actual, 0, actual.length));
                assertArrayEquals(Arrays.copyOfRange(data, 2048, 4096), actual);
            }
            assertEquals(1, opens.get());
        } finally { cache.release(); }
    }

    @Test public void distinctFactoriesCannotReuseAuthenticatedBytes() throws Exception {
        SimpleCache cache = cache();
        try {
            AtomicInteger a = new AtomicInteger(), b = new AtomicInteger();
            sector(factory(cache, fixture(1), a), REMOTE, fixture(1), 0);
            sector(factory(cache, fixture(2), b), REMOTE, fixture(2), 0);
            assertEquals(1, a.get());
            assertEquals(1, b.get());
            assertEquals(2, cache.getKeys().size());
        } finally { cache.release(); }
    }

    @Test public void ordinaryAndLocalReadsStayReadOnly() throws Exception {
        SimpleCache cache = cache();
        try {
            byte[] data = fixture(3);
            AtomicInteger opens = new AtomicInteger();
            DataSource.Factory f = factory(cache, data, opens);
            DataSource ordinary = f.createDataSource();
            try {
                ordinary.open(new DataSpec.Builder().setUri(REMOTE).setLength(2048).build());
                assertEquals(2048, ordinary.read(new byte[2048], 0, 2048));
            } finally { ordinary.close(); }
            try (IsoDataReader reader = new IsoDataReader(f, REMOTE)) {
                assertEquals(data.length, reader.length());
            }
            sector(f, Uri.parse("file:///fixture.iso"), data, 0);
            assertEquals(3, opens.get());
            assertTrue(cache.getKeys().isEmpty());
        } finally { cache.release(); }
    }

    @Test public void mismatchedCacheRejected() throws Exception {
        SimpleCache cache = cache();
        try {
            assertThrows(IllegalArgumentException.class,
                    () -> ProgressiveIsoCache.withDiskCache(new CacheDataSource.Factory(), cache));
        } finally { cache.release(); }
    }
}
