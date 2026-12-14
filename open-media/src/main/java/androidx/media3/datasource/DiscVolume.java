// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.datasource;

import androidx.media3.common.C;
import androidx.media3.common.MediaEdition;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.regex.Pattern;

/**
 * Read-only edition adapter for clear UDF titles. No native URL, disk mount,
 * directory extraction or disc code execution. Never guess a different title
 * if the user's edition is absent. Read and validate whole packets even for
 * unaligned reads and seeks, then project M2TS onto a regular MPEG-TS stream.
 */
public final class DiscVolume implements AutoCloseable {
    public interface Blocks {
        void readFully(long position, byte[] target, int length) throws IOException;
    }

    private static final Pattern BD = Pattern.compile("[0-9]{5}\\.m2ts", Pattern.CASE_INSENSITIVE);
    private static final Pattern DVD = Pattern.compile("VTS_[0-9]{2}_[1-9]\\.VOB", Pattern.CASE_INSENSITIVE);
    private static final int SECTOR = 2048;
    private final Thread worker = Thread.currentThread();
    private final Blocks source;
    private final long bytes;
    private final byte[] packets = new byte[61440]; // 30 DVD sectors or 320 M2TS packets
    private final Map<Integer, Title> titles = new TreeMap<>();
    private long image;
    private Title current;
    private long buffered = -1;
    private int available;
    private record Part(String path, long start, long size) {}

    private static final class Title {
        final int index;
        final String label;
        final boolean bluray;
        final List<Part> parts = new ArrayList<>();
        long length;

        Title(int number, boolean bluray, String label) {
            this.index = number;
            this.bluray = bluray;
            this.label = label;
        }

        void append(String file, long extent) throws IOException {
            int unit = bluray ? 192 : SECTOR;
            if (extent <= 0 || extent % unit != 0 || parts.size() >= 9) throw invalid();
            long size = bluray ? extent / unit * 188 : extent;
            parts.add(new Part(file, length, size));
            length = Math.addExact(length, size);
        }
    }

    private DiscVolume(Blocks source, long bytes) {
        this.source = source;
        this.bytes = bytes;
    }

    public static DiscVolume open(Blocks source, long length, int selected) throws IOException {
        if (source == null || length < 257L * SECTOR || length % SECTOR != 0 ||
                length / SECTOR > 0xffffffffL || selected < -1) throw invalid();
        DiscVolume disc = new DiscVolume(source, length);
        boolean ready = false;
        try {
            if (nativeContract() != 0x05930102) throw invalid();
            disc.image = disc.nativeOpen(length / SECTOR);
            if (disc.image == 0) throw invalid();
            disc.scan(true);
            if (disc.titles.isEmpty()) disc.scan(false);
            if (disc.titles.isEmpty()) throw invalid();
            for (Title title : disc.titles.values()) {
                if (selected == -1 ? disc.current == null || title.length > disc.current.length :
                        selected == title.index) disc.current = title;
            }
            if (disc.current == null) throw invalid();
            ready = true;
            return disc;
        } catch (LinkageError missing) {
            throw new IOException("UDF reader unavailable", missing);
        } finally {
            if (!ready) disc.close();
        }
    }

    private void scan(boolean bd) throws IOException {
        String[] paths = nativeEntries(image, bd ? 0 : 1);
        if (paths == null) throw invalid();
        ArrayList<String> names = new ArrayList<>();
        for (String name : paths) {
            if (name == null) break;
            if ((bd ? BD : DVD).matcher(name).matches()) names.add(name);
        }
        Collections.sort(names, String.CASE_INSENSITIVE_ORDER);
        for (String name : names) {
            int index = Integer.parseInt(bd ? name.substring(0, 5) : name.substring(4, 6));
            String path = (bd ? "/BDMV/STREAM/" : "/VIDEO_TS/") + name;
            Title title = titles.get(index);
            if (title == null) {
                title = new Title(index, bd, bd ? name : name.substring(0, 6));
                titles.put(index, title);
            }
            if (bd ? !title.parts.isEmpty() : title.parts.size() + 1 != name.charAt(7) - '0') throw invalid();
            long size = nativeFileSize(image, path);
            if (size > bytes) throw invalid();
            title.append(path, size);
        }
    }

    public List<MediaEdition> editions() {
        check();
        ArrayList<MediaEdition> list = new ArrayList<>();
        for (Title title : titles.values())
            list.add(new MediaEdition(title.index, title.label, title == current, C.TIME_UNSET));
        return Collections.unmodifiableList(list);
    }

    public long size() { check(); return current.length; }

    public int read(long position, byte[] target, int offset, int length) throws IOException {
        check();
        if (position < 0 || position > size() || target == null || length < 0 ||
                offset < 0 || offset > target.length - length) throw invalid();
        if (length == 0) return 0;
        if (position == size()) return -1;
        if (position < buffered || position >= buffered + available) fill(position);
        int start = (int) (position - buffered);
        int copied = Math.min(available - start, length);
        System.arraycopy(packets, start, target, offset, copied);
        return copied;
    }

    private void fill(long position) throws IOException {
        available = 0;
        for (Part part : current.parts) {
            long relative = position - part.start;
            if (relative < 0 || relative >= part.size) continue;
            int unit = current.bluray ? 188 : SECTOR;
            int stride = current.bluray ? 192 : SECTOR;
            long packet = relative / unit;
            int count = (int) Math.min(packets.length / stride, part.size / unit - packet);
            int wanted = count * stride;
            if (nativeReadFile(image, part.path, packet * stride, packets, wanted) != wanted) throw invalid();
            for (int p = 0; p < count; p++) {
                int at = stride * p;
                if (current.bluray) {
                    if (packets[at + 4] != 0x47 || (packets[at + 7] & 0xc0) != 0) throw invalid();
                    System.arraycopy(packets, at + 4, packets, p * unit, unit);
                } else {
                    checkSector(at);
                }
            }
            buffered = part.start + packet * unit;
            available = count * unit;
            return;
        }
        throw invalid();
    }

    private void checkSector(int start) throws IOException {
        int end = start + SECTOR;
        if (packets[start] != 0 || packets[start+1] != 0 || packets[start+2] != 1 ||
                (packets[start+3] & 255) != 0xba || (packets[start+4] & 0xc0) != 0x40) throw invalid();
        int p = start + 14 + (packets[start+13] & 7);
        while (p + 6 <= end) {
            if (packets[p] != 0 || packets[p+1] != 0 || packets[p+2] != 1) throw invalid();
            int stream = packets[p+3] & 255;
            int size = (packets[p+4] & 255) * 256 + (packets[p+5] & 255);
            if (p + 6 + size > end) throw invalid();
            if (stream == 0xbd || (stream >= 0xc0 && stream <= 0xef)) {
                if (size < 3 || (packets[p+6] & 0xf0) != 0x80) throw invalid();
            }
            p += 6 + size;
        }
        if (p != end) throw invalid();
    }

    @SuppressWarnings("unused") // called by the bounded libudfread callback on this thread
    private int readBlocks(long position, byte[] output, int count) throws IOException {
        if (Thread.currentThread() != worker || position < 0 || position % SECTOR != 0 ||
                count < SECTOR || count % SECTOR != 0 || count > 65536 || position > bytes - count ||
                output.length < count) throw invalid();
        source.readFully(position, output, count);
        return count;
    }

    private void check() {
        if (Thread.currentThread() != worker || image == 0) throw new IllegalStateException("Inactive disc worker");
    }

    @Override public void close() {
        if (Thread.currentThread() != worker) throw new IllegalStateException("Wrong disc worker");
        if (image != 0) {
            nativeClose(image);
            image = 0;
        }
        Arrays.fill(packets, (byte) 0);
    }

    private static IOException invalid() { return new IOException("Clear optical title unavailable"); }
    private static native int nativeContract();
    private native long nativeOpen(long count);
    private static native String[] nativeEntries(long image, int type);
    private static native long nativeFileSize(long image, String path);
    private static native int nativeReadFile(long image, String path, long offset, byte[] output, int count);
    private static native void nativeClose(long image);
}
