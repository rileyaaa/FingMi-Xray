// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicReference;

/** A single TV worker's read-only UDF volume. Does not load a library or select a player. */
final class TvUdfImage implements AutoCloseable {
    private static final int SECTOR = 2048;
    private static final int CHUNK = 64 * 1024;
    private static final int CONTRACT = 0x05930102;
    private final MpvProgressiveInput input;
    private final long imageSize;
    private final byte[] staged = new byte[CHUNK];
    private final AtomicReference<Thread> worker = new AtomicReference<>();
    private long image;
    private boolean closed;

    TvUdfImage(MpvProgressiveInput input) throws IOException {
        long bytes = input.declaredSize();
        // UDF callback size uses uint32 logical sectors; a partial terminal sector is not a volume.
        if (!input.declaredSeekable() || bytes < 257L * SECTOR || bytes % SECTOR != 0 ||
                bytes / SECTOR > 0xffff_ffffL || !input.claimForNative()) throw unavailable();
        this.input = input;
        imageSize = bytes;
    }

    void open() throws IOException {
        if (!worker.compareAndSet(null, Thread.currentThread())) throw new IllegalStateException("Optical worker already set");
        boolean ready = false;
        try {
            requireCurrent();
            try {
                if (nativeContract() != CONTRACT) throw unavailable();
            } catch (LinkageError notInstalled) {
                throw unavailable();
            }
            input.open();
            image = nativeOpen(imageSize / SECTOR);
            if (image == 0) throw unavailable();
            requireCurrent();
            ready = true;
        } finally {
            if (!ready) close();
        }
    }

    /** A missing file, or an invalid/unreadable volume, produces a sanitized failure. */
    long size(String path) throws IOException {
        checkOpen(path);
        long size = nativeFileSize(image, path);
        requireCurrent();
        if (size < 0) throw unavailable();
        return size;
    }

    /**
     * The native result contains only requested on-disc file bytes. Zero means EOF.
     * A failed, superseded or canceled read cannot publish a partial block.
     */
    int read(String path, long position, byte[] output, int offset, int count) throws IOException {
        checkOpen(path);
        if (position < 0 || output == null || offset < 0 || count < 0 || count > CHUNK ||
                offset > output.length - count) throw unavailable();
        if (count == 0) return 0;
        try {
            int observed = nativeReadFile(image, path, position, staged, count);
            requireCurrent();
            if (observed < 0 || observed > count) throw unavailable();
            System.arraycopy(staged, 0, output, offset, observed);
            return observed;
        } finally {
            Arrays.fill(staged, 0, count, (byte) 0);
        }
    }

    // Called synchronously by the pinned UDF C callback on this same worker. It may
    // perform short Media3 reads and reopens; none of the original URI/auth leaves Java.
    @SuppressWarnings("unused")
    private int readBlocks(long offset, byte[] output, int count) throws IOException {
        requireWorker();
        requireCurrent();
        if (offset < 0 || offset % SECTOR != 0 || count < SECTOR || count > CHUNK || count % SECTOR != 0 ||
                offset > imageSize - count || output.length < count || input.seek(offset) != offset) throw unavailable();
        int copied = 0;
        while (copied < count) {
            int n = input.read(output, copied, count - copied);
            if (n <= 0) throw unavailable();
            copied += n;
        }
        requireCurrent();
        return copied;
    }

    /** The owner may cancel an in-flight open/read; only the worker ever closes its lease. */
    void cancel() {
        input.cancel();
    }

    @Override public void close() throws IOException {
        if (worker.get() == null) worker.compareAndSet(null, Thread.currentThread());
        requireWorker();
        if (closed) return;
        closed = true;
        cancel();
        long owned = image;
        image = 0;
        try {
            if (owned != 0) nativeClose(owned);
        } finally {
            input.close();
        }
    }

    private void requireWorker() {
        if (worker.get() != Thread.currentThread()) throw new IllegalStateException("Wrong optical worker");
    }

    private void requireCurrent() throws IOException {
        if (closed || !input.stillOwned()) throw unavailable();
    }

    private void checkOpen(String path) throws IOException {
        requireWorker();
        requireCurrent();
        if (image == 0 || !discPath(path)) throw unavailable();
    }

    private static boolean discPath(String path) {
        if (path == null || path.length() > 240 || !(path.startsWith("/BDMV/") || path.startsWith("/VIDEO_TS/")))
            return false;
        for (String part : path.substring(1).split("/", -1)) {
            if (part.isEmpty() || part.equals(".") || part.equals("..")) return false;
            for (int i = 0; i < part.length(); i++) {
                char c = part.charAt(i);
                if (!(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' ||
                        c == '.' || c == '_' || c == '-')) return false;
            }
        }
        return true;
    }

    private static IOException unavailable() {
        return new IOException("Optical input unavailable");
    }

    private static native int nativeContract();
    private native long nativeOpen(long sectors);
    private static native long nativeFileSize(long image, String path);
    private static native int nativeReadFile(long image, String path, long offset, byte[] output, int count);
    private static native void nativeClose(long image);
}
