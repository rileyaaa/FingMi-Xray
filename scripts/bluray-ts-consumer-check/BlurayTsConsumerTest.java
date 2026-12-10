// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.net.Uri;

import androidx.media3.common.C;
import androidx.media3.common.DataReader;
import androidx.media3.common.Format;
import androidx.media3.common.util.ParsableByteArray;
import androidx.media3.common.util.TimestampAdjuster;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;
import androidx.media3.extractor.DefaultExtractorInput;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.PositionHolder;
import androidx.media3.extractor.SeekMap;
import androidx.media3.extractor.TrackOutput;
import androidx.media3.extractor.text.SubtitleParser;
import androidx.media3.extractor.ts.DefaultTsPayloadReaderFactory;
import androidx.media3.extractor.ts.TsExtractor;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

public final class BlurayTsConsumerTest {
    private static final long TITLE_END = 5_474_304;
    private static final long FORWARD_MARK = 2_698_560;
    private static final long FORWARD_START = 2_697_984;
    private static final int VIDEO = 0x1011, ENGLISH = 0x1100, JAPANESE = 0x1101;
    private static final byte SENTINEL = 0x36;

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        var input = Path.of(args[1]);
        var full = read(input.resolve("full.m2ts"), "13b9f012e1ea54be8fbc8598f622c57f29571e848e70ad44986211562024d829");
        var active = read(input.resolve("seek-active.m2ts"), "a27b0acb1d84a69f069703813b2007a937b09b226f3d193b0faf4a6a15786617");
        var fresh = read(input.resolve("seek-fresh.m2ts"), "a27b0acb1d84a69f069703813b2007a937b09b226f3d193b0faf4a6a15786617");
        require(FORWARD_MARK - FORWARD_START == 3 * BlurayM2tsDataReader.M2TS &&
                Arrays.equals(active, Arrays.copyOfRange(full, (int) FORWARD_START, full.length)) &&
                Arrays.equals(active, fresh), "actual authored forward/backward ranges");
        require(!sniff(new Raw(active)), "stock TsExtractor must not sniff direct 192-byte Blu-ray packets");
        byte[] window = new byte[3300];
        Arrays.fill(window, SENTINEL);
        var owner = new Owner();
        var front = owner.position(full, 0, 576);
        require(front.read(window, 7, 17) == 17, "buffer old packets before next epoch");
        var advance = owner.position(active, FORWARD_START, FORWARD_MARK);
        rejectedWithoutCopy(front, window, "retire buffered chapter zero");
        var second = extract(advance, active, true);
        var backwards = owner.position(full, 0, 576); // genuine native seekChapter(0) output
        rejectedWithoutCopy(advance, window, "retire old forward EOF");
        var first = extract(backwards, full, false);
        var repeated = extract(owner.position(fresh, FORWARD_START, FORWARD_MARK), fresh, true);
        require(second.tracks.keySet().equals(first.tracks.keySet()), "track identity across chapter change");
        require(snapshot(second).equals(snapshot(repeated)), "active and fresh forward output match exactly");
        require(first.tracks.get(VIDEO).samples.get(0).timeUs + 3_003_000 ==
                second.tracks.get(VIDEO).samples.get(0).timeUs, "held original PTS across chapter seek, no fake timestamp origin");
        var toCancel = owner.position(active, FORWARD_START, FORWARD_MARK);
        require(toCancel.read(window, 7, 17) == 17, "buffer current packets before cancellation");
        owner.revoked = true;
        rejectedWithoutCopy(toCancel, window, "owner cancellation blocks current buffered bytes");
        negatives(active, window);
        BlurayM2tsDataReader retired;
        try (var title = realTitle(read(input.resolve("clear.iso"),
                "a94e756ccc0effeaae4a6823901b23f37607cdeb6dfa8d137c78a9af6902a9bd"), args[2])) {
            var info = title.open();
            require(info.tracks().equals(List.of(new TvBlurayTitle.Track(VIDEO, 0x1b, true, ""),
                    new TvBlurayTitle.Track(ENGLISH, 0x81, false, "eng"),
                    new TvBlurayTitle.Track(JAPANESE, 0x81, false, "jpn"))),
                    "official CLPI labels match stock extractor PIDs which lack language");
            var firstReader = title.transport();
            denied(() -> title.transport(), "duplicate transport");
            denied(() -> title.read(title.epoch(), new byte[192], 0, 192), "cannot bypass an attached reader");
            require(firstReader.read(window, 0, 17) == 17, "native callbacks feed actual title reader");
            require(title.seekChapter(1).markByte() == FORWARD_MARK, "actual native forward marker");
            rejectedWithoutCopy(firstReader, window, "old native reader before further JNI access");
            var current = title.transport();
            require(snapshot(extract(current, active, true)).equals(snapshot(second)), "same actual native reader and captured output");
            require(title.seekChapter(0).markByte() == 576, "actual native backward marker");
            rejectedWithoutCopy(current, window, "old native EOF after backward seek");
            var home = title.transport();
            require(home.read(window, 0, 17) == 17, "backward epoch produces original transport");
            title.cancel();
            rejectedWithoutCopy(home, window, "revoked actual native lease");
            retired = home;
        }
        rejectedWithoutCopy(retired, window, "closed native lease");
        System.out.println("BLURAY_TS_SCOPE_PASS source epoch, endpoint-free packet adapter, real PAT/PMT and timestamp preroll");
    }

    private static TvBlurayTitle realTitle(byte[] iso, String driver) throws IOException {
        System.load(driver);
        var request = new DataSpec.Builder().setUri("memory://authored-hdmv-consumer").setLength(iso.length).build();
        return new TvBlurayTitle(new MpvProgressiveInput(() -> new MpvProgressiveInput.SourceLease() {
            private final ByteArrayDataSource data = new ByteArrayDataSource(iso);
            @Override public long open(DataSpec spec) throws IOException {
                require(request.uri.equals(spec.uri), "never substitute media locator");
                return data.open(spec);
            }
            @Override public int read(byte[] bytes, int offset, int count) throws IOException {
                return data.read(bytes, offset, Math.min(count, 701));
            }
            @Override public Uri getUri() { return data.getUri(); }
            @Override public void addTransferListener(TransferListener listener) { data.addTransferListener(listener); }
            @Override public void close() throws IOException { data.close(); }
            @Override public void abort() {}
        }, request, () -> true, true));
    }

    private interface Checked { void run() throws IOException; }

    private static void denied(Checked action, String why) throws IOException {
        try { action.run(); }
        catch (IOException expected) { return; }
        throw new AssertionError(why + ": accepted");
    }

    private static Capture extract(DataReader source, byte[] exactM2ts, boolean forward) throws Exception {
        var observed = new ByteArrayOutputStream(exactM2ts.length);
        DataReader audited = (b, o, n) -> {
            int k = source.read(b, o, Math.min(n, 1739));
            if (k > 0) observed.write(b, o, k);
            return k;
        };
        var input = new DefaultExtractorInput(audited, 0, C.LENGTH_UNSET);
        var extractor = extractor();
        var capture = new Capture();
        try {
            require(extractor.sniff(input), "188-byte TS discovered by stock extractor");
            input.resetPeekPosition();
            extractor.init(capture);
            var position = new PositionHolder();
            for (int k = 0; k < 100_000; ++k) {
                int result = extractor.read(input, position);
                if (result == Extractor.RESULT_END_OF_INPUT) break;
                require(result == Extractor.RESULT_CONTINUE && k < 99_999, "native chapters control seek, no stock byte seek");
            }
        } finally { extractor.release(); }
        require(Arrays.equals(observed.toByteArray(), onlyTs(exactM2ts)), "every supplied TS byte equals original 192 packet without its 4-byte ATS");
        require(capture.ended == 1 && capture.maps == 1 && capture.tracks.keySet().equals(java.util.Set.of(VIDEO, ENGLISH, JAPANESE)),
                "recognizes exactly three official PIDs, no 0x1fff ghost");
        var v = capture.tracks.get(VIDEO);
        require(v.type == C.TRACK_TYPE_VIDEO && "video/avc".equals(v.fmt.sampleMimeType) &&
                v.fmt.width == 1920 && v.fmt.height == 1080, "actual H264 SPS");
        for (int pid : new int[]{ENGLISH, JAPANESE}) {
            var a = capture.tracks.get(pid);
            require(a.type == C.TRACK_TYPE_AUDIO && "audio/ac3".equals(a.fmt.sampleMimeType) &&
                    a.fmt.sampleRate == 48_000 && a.fmt.channelCount == 2, "actual AC3 frame headers");
        }
        for (Stream t : capture.tracks.values()) {
            require(t.samples.size() > 50 && t.samples.getFirst().timeUs != C.TIME_UNSET && t.bytes.size() > 10_000,
                    "not just format: real timestamped elementary samples");
            if (t.type == C.TRACK_TYPE_AUDIO)
                require(t.samples.get(1).timeUs - t.samples.getFirst().timeUs == 32_000, "AC3 1536 samples per 48kHz frame");
        }
        require(v.samples.size() == (forward ? 72 : 144) &&
                (v.samples.getFirst().flags & C.BUFFER_FLAG_KEY_FRAME) != 0 && v.fmt.id.equals("1/4113"),
                "native AUD framing yields the real count and first coded keyframe");
        for (int pid : new int[]{ENGLISH, JAPANESE}) {
            var a = capture.tracks.get(pid);
            require(a.samples.size() == (forward ? 95 : 185) && a.fmt.id.equals("1/" + pid) &&
                    a.fmt.language == null, "bounded clip receipts: label audio using the native PID, not missing PMT language");
        }
        System.out.printf(Locale.ROOT, "BLURAY_TS_%s bytes=%d packets=%d %s%n",
                forward ? "FORWARD" : "BACKWARD", observed.size(), exactM2ts.length / 192, snapshot(capture));
        return capture;
    }

    private static String snapshot(Capture c) {
        var items = new ArrayList<String>();
        c.tracks.forEach((pid, track) -> {
            var f = track.fmt;
            items.add(Integer.toHexString(pid) + "=" + f.id + "/" + f.sampleMimeType + "/" + f.language + "/" +
                    track.samples.size() + "/" + track.samples.getFirst().timeUs + "/" + track.samples.getLast().timeUs +
                    "/" + sha(track.bytes.toByteArray()).substring(0, 12));
        });
        return String.join(" ", items);
    }

    private static boolean sniff(DataReader r) throws IOException {
        var e = extractor();
        try { return e.sniff(new DefaultExtractorInput(r, 0, C.LENGTH_UNSET)); }
        finally { e.release(); }
    }

    private static TsExtractor extractor() {
        return new TsExtractor(TsExtractor.MODE_SINGLE_PMT, TsExtractor.FLAG_EMIT_RAW_SUBTITLE_DATA,
                SubtitleParser.Factory.UNSUPPORTED, new TimestampAdjuster(TimestampAdjuster.MODE_NO_OFFSET),
                new DefaultTsPayloadReaderFactory(0),
                TsExtractor.DEFAULT_TIMESTAMP_SEARCH_BYTES);
    }

    private static byte[] onlyTs(byte[] m2ts) {
        int packets = m2ts.length / 192;
        byte[] ts = new byte[packets * 188];
        for (int i = 0; i < packets; ++i) System.arraycopy(m2ts, i * 192 + 4, ts, i * 188, 188);
        return ts;
    }

    private static void negatives(byte[] transport, byte[] dst) throws Exception {
        var sync = transport.clone();
        sync[4 + 192 * 2] = 0;
        rejectedWithoutCopy(new Owner().position(sync, FORWARD_START, FORWARD_MARK), dst, "invalid packet in same batch");
        var end = Arrays.copyOf(transport, 3 * 192 + 6);
        var truncated = new Owner().position(end, FORWARD_START, FORWARD_MARK);
        require(truncated.read(dst, 0, 3 * 188) == 3 * 188, "initial packets from deliberately partial capture");
        rejectedWithoutCopy(truncated, dst, "partial trailing packet");
        var foreign = new BlurayM2tsDataReader(3, FORWARD_MARK, TITLE_END, epoch -> {},
                (epoch, out, off, n) -> new TvBlurayTitle.Range(4, FORWARD_START, FORWARD_START + 192, 192));
        rejectedWithoutCopy(foreign, dst, "foreign native range epoch");
        var missing = new BlurayM2tsDataReader(3, FORWARD_MARK, TITLE_END, epoch -> {},
                (epoch, out, off, n) -> new TvBlurayTitle.Range(epoch, FORWARD_START, FORWARD_START, 0));
        rejectedWithoutCopy(missing, dst, "premature EOF");
        final boolean[] current = {true};
        var revokedMidread = new BlurayM2tsDataReader(3, FORWARD_MARK, TITLE_END, epoch -> {
            if (!current[0]) throw new IOException("expired fixture");
        }, (epoch, out, off, n) -> {
            System.arraycopy(transport, 0, out, off, 192);
            current[0] = false;
            return new TvBlurayTitle.Range(epoch, FORWARD_START, FORWARD_START + 192, 192);
        });
        rejectedWithoutCopy(revokedMidread, dst, "retire while staging");
        current[0] = true;
        rejectedWithoutCopy(revokedMidread, dst, "failed reader never resumes");
        var scrambled = transport.clone();
        scrambled[7] |= (byte) 0x80;
        rejectedWithoutCopy(new Owner().position(scrambled, FORWARD_START, FORWARD_MARK), dst, "scrambled TS denied");
    }

    private static void rejectedWithoutCopy(DataReader input, byte[] dst, String why) throws Exception {
        Arrays.fill(dst, SENTINEL);
        try { input.read(dst, 1, dst.length - 2); }
        catch (IOException expected) {
            for (byte b : dst) require(b == SENTINEL, why + ": modified destination");
            return;
        }
        throw new AssertionError(why + ": accepted");
    }

    private static byte[] read(Path path, String expected) throws Exception {
        var data = Files.readAllBytes(path);
        require(sha(data).equals(expected), "not the exact prior owned native fixture");
        return data;
    }

    private static String sha(byte[] bytes) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes)); }
        catch (java.security.NoSuchAlgorithmException impossible) { throw new AssertionError(impossible); }
    }

    private record Sample(long timeUs, int size, int flags) {}

    private static final class Stream implements TrackOutput {
        final int type;
        final ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        final List<Sample> samples = new ArrayList<>();
        Format fmt;
        int claimed;
        Stream(int type) { this.type = type; }
        @Override public void format(Format f) { fmt = f; }
        @Override public int sampleData(DataReader r, int n, boolean allowEof, int part) throws IOException {
            byte[] b = new byte[n];
            int k = r.read(b, 0, n);
            if (k == -1 && !allowEof) throw new java.io.EOFException();
            if (k > 0) {
                require(part == SAMPLE_DATA_PART_MAIN, "clear main sample data");
                bytes.write(b, 0, k);
            }
            return k;
        }
        @Override public void sampleData(ParsableByteArray from, int n, int part) {
            require(part == SAMPLE_DATA_PART_MAIN, "clear main sample data");
            bytes.write(from.getData(), from.getPosition(), n);
            from.skipBytes(n);
        }
        @Override public void sampleMetadata(long time, int flags, int size, int offset, CryptoData crypto) {
            require(crypto == null && size > 0 && offset >= 0 && bytes.size() - offset - size >= claimed,
                    "sample points to original clear bytes");
            claimed = bytes.size() - offset;
            samples.add(new Sample(time, size, flags));
        }
    }

    private static final class Capture implements ExtractorOutput {
        final Map<Integer, Stream> tracks = new TreeMap<>();
        int ended, maps;
        @Override public TrackOutput track(int id, int type) {
            require(ended == 0 && !tracks.containsKey(id), "track identity registered once");
            var t = new Stream(type);
            tracks.put(id, t);
            return t;
        }
        @Override public void endTracks() { ++ended; }
        @Override public void seekMap(SeekMap map) {
            require(!map.isSeekable(), "do not seek stripped intermediate bytes");
            ++maps;
        }
    }

    private static final class Raw implements DataReader {
        final byte[] bytes;
        int cursor;
        Raw(byte[] bytes) { this.bytes = bytes; }
        @Override public int read(byte[] out, int offset, int n) {
            int k = Math.min(n, bytes.length - cursor);
            if (k <= 0) return -1;
            System.arraycopy(bytes, cursor, out, offset, k);
            cursor += k;
            return k;
        }
    }

    private static final class Owner {
        long epoch;
        boolean revoked;
        BlurayM2tsDataReader position(byte[] bytes, long start, long mark) {
            var cursor = new long[]{start};
            return new BlurayM2tsDataReader(++epoch, mark, TITLE_END, expected -> {
                if (revoked || epoch != expected) throw new IOException("retired fixture");
            }, (generation, target, offset, count) -> {
                int len = Math.min(3 * 192, Math.min(count, bytes.length - Math.toIntExact(cursor[0] - start)));
                // Tests can also feed a deliberately truncated final native range.
                long first = cursor[0];
                System.arraycopy(bytes, Math.toIntExact(first - start), target, offset, len);
                cursor[0] += len;
                return new TvBlurayTitle.Range(generation, first, cursor[0], len);
            });
        }
    }

    private static void require(boolean ok, String issue) {
        if (!ok) throw new AssertionError(issue);
    }
}
