package com.fingmi593.tv;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.UUID;

/** One accepted TV source import. A stored source must not be rewritten by a
 * later picker result, nor be treated as disposable download cache. */
public final class TvImportedFile implements AutoCloseable {
    @FunctionalInterface
    public interface Writer {
        void write(File target) throws IOException;
    }

    private static final Object PUBLISH = new Object();
    private final File directory, payload, root, target;
    private final long length;
    private boolean closed, published;

    private TvImportedFile(File directory, File payload, File root, File target, long length) {
        this.directory = directory;
        this.payload = payload;
        this.root = root;
        this.target = target;
        this.length = length;
    }

    /** Called off the UI thread. The staged file is unique and not a config URL. */
    public static TvImportedFile stage(File store, String key, String name, Writer writer) throws IOException {
        if (key == null || !key.matches("[a-f0-9]{32}") || name == null || name.isEmpty()
                || name.equals(".") || name.equals("..") || name.indexOf('/') >= 0
                || name.indexOf('\\') >= 0 || name.indexOf('\0') >= 0) {
            throw new IOException("Invalid selected filename");
        }
        File root = store.getCanonicalFile();
        ensureDirectory(root);
        File directory = new File(root, ".pending-" + UUID.randomUUID());
        if (!directory.mkdir()) throw new IOException("Unable to stage selected file");
        File payload = new File(directory, "payload");
        try {
            writer.write(payload);
            if (!regular(payload)) throw new IOException("Selected file unavailable");
            String digest = digest(payload);
            File target = new File(new File(new File(root, key), digest), name);
            if (!inside(root, target)) throw new IOException("Invalid selected destination");
            // A pre-existing version is immutable. Verify the actual bytes in
            // the worker, never overwrite a discrepant or incomplete version.
            if (target.exists() && (!regular(target) || target.length() != payload.length()
                    || !digest.equals(digest(target)))) {
                throw new IOException("Stored selected file differs");
            }
            return new TvImportedFile(directory, payload, root, target, payload.length());
        } catch (IOException | RuntimeException failure) {
            discard(directory, payload);
            throw failure;
        }
    }

    /** Called only after the initiating UI owner is still current; no large I/O. */
    public File publish() throws IOException {
        synchronized (PUBLISH) {
            if (closed || published || !regular(payload) || payload.length() != length
                    || !inside(root, target)) throw new IOException("Selected file no longer available");
            File parent = target.getParentFile();
            ensureDirectory(parent);
            if (target.exists()) {
                // Existing bytes were checked before posting. Any version
                // concurrently created by this class has the same full digest.
                if (!regular(target) || target.length() != length) {
                    throw new IOException("Stored selected file differs");
                }
            } else if (!payload.renameTo(target)) {
                throw new IOException("Unable to retain selected file");
            }
            published = true;
            return target;
        }
    }

    File destination() { return target; }

    // Serialize the short publication/commit step with picker publication. No
    // other picker can adopt a newly published file before rollback finishes.
    static void commit(java.util.List<TvImportedFile> batch, Runnable restore) throws IOException {
        if (batch.isEmpty()) {
            restore.run();
            return;
        }
        synchronized (PUBLISH) {
            java.util.List<File> created = new java.util.ArrayList<>();
            boolean committed = false;
            try {
                for (TvImportedFile item : batch) {
                    if (Thread.currentThread().isInterrupted()) throw new java.io.InterruptedIOException();
                    boolean existed = item.target.exists();
                    File file = item.publish();
                    if (!existed) created.add(file);
                }
                restore.run();
                committed = true;
            } finally {
                if (!committed) for (File file : created) file.delete();
            }
        }
    }

    @Override public void close() {
        synchronized (PUBLISH) {
            if (closed) return;
            closed = true;
            discard(directory, payload);
        }
    }

    private static boolean inside(File root, File file) throws IOException {
        File absolute = file.getAbsoluteFile();
        return absolute.equals(file.getCanonicalFile())
                && absolute.getPath().startsWith(root.getPath() + File.separator);
    }

    private static boolean regular(File file) throws IOException {
        return file.isFile() && file.getAbsoluteFile().equals(file.getCanonicalFile());
    }

    private static void ensureDirectory(File dir) throws IOException {
        if ((!dir.isDirectory() && !dir.mkdirs() && !dir.isDirectory())
                || !dir.getAbsoluteFile().equals(dir.getCanonicalFile())) {
            throw new IOException("Selected file storage unavailable");
        }
    }

    static String digest(File file) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (FileInputStream input = new FileInputStream(file)) {
                byte[] chunk = new byte[65536];
                int n;
                while ((n = input.read(chunk)) != -1) digest.update(chunk, 0, n);
            }
            return hex(digest.digest());
        } catch (NoSuchAlgorithmException impossible) {
            throw new IOException("File digest unavailable", impossible);
        }
    }

    static String digest(byte[] bytes) throws IOException {
        try {
            return hex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IOException("File digest unavailable", impossible);
        }
    }

    private static String hex(byte[] hash) {
        StringBuilder text = new StringBuilder(64);
        final char[] hex = "0123456789abcdef".toCharArray();
        for (byte b : hash) text.append(hex[(b & 255) >>> 4]).append(hex[b & 15]);
        return text.toString();
    }

    private static void discard(File directory, File payload) {
        // Both objects are the unique staging path from this request. Do not
        // clear a stored version or traverse a directory belonging to another.
        payload.delete();
        directory.delete();
    }
}
