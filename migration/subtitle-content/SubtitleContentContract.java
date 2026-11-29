// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.util.Arrays;

public final class SubtitleContentContract {
  private static int checks;
  private static void check(boolean condition) {
    checks++;
    if (!condition) throw new AssertionError("check " + checks);
  }
  public static void main(String[] args) throws IOException {
    SubtitleContent.Builder b = new SubtitleContent.Builder(3, 12);
    StringBuilder mutable = new StringBuilder("hello");
    b.add(200, 400, mutable, false);
    mutable.setLength(0);
    b.add(100, 200, "world", false);
    b.add(200, 400, "hello", false);
    b.add(300, 500, "ignored pixels", true);
    SubtitleContent snapshot = b.build();
    check(snapshot.state == SubtitleContent.State.COMPLETE);
    check(snapshot.entries.size() == 3);
    check(snapshot.entries.get(0).startTimeUs == 100);
    check(snapshot.entries.get(1).text.equals("hello"));
    check(snapshot.entries.get(2).image && snapshot.entries.get(2).text.isEmpty());
    check(snapshot.equals(b.build()) && snapshot.hashCode() == b.build().hashCode());
    try { snapshot.entries.clear(); throw new AssertionError(); }
    catch (UnsupportedOperationException expected) { checks++; }
    b.add(500, 600, "z", false);
    check(b.build().state == SubtitleContent.State.TRUNCATED);
    check(snapshot.state == SubtitleContent.State.COMPLETE && snapshot.entries.size() == 3);
    b = new SubtitleContent.Builder(8, 3);
    b.add(1, 2, "abc", false); b.add(2, 3, "a", false);
    check(b.build().state == SubtitleContent.State.TRUNCATED && b.build().entries.size() == 1);
    b = new SubtitleContent.Builder(8, 8);
    b.add(SubtitleContent.TIME_UNSET, 5, "x", false);
    b.add(4, 3, "x", false); b.add(5, 5, "x", false);
    b.add(6, SubtitleContent.TIME_UNSET, "ok", false);
    check(b.build().state == SubtitleContent.State.PARTIAL && b.build().entries.size() == 1);
    check(b.build().entries.get(0).endTimeUs == SubtitleContent.TIME_UNSET);
    check(!SubtitleContent.LOADING.equals(SubtitleContent.UNSUPPORTED));
    check(SubtitleContent.ERROR.entries.isEmpty());
    b = new SubtitleContent.Builder(1, 1); b.add(0, 1, "", false);
    check(b.build().state == SubtitleContent.State.COMPLETE && b.build().entries.isEmpty());
    byte[] data = new byte[8193]; Arrays.fill(data, (byte) 7);
    check(Arrays.equals(data, SubtitleFileBytes.read(new ByteArrayInputStream(data), data.length)));
    check(SubtitleFileBytes.read(new ByteArrayInputStream(data), data.length - 1) == null);
    check(SubtitleFileBytes.read(new ByteArrayInputStream(new byte[0]), 1).length == 0);
    try { SubtitleFileBytes.read(new InputStream() {
      @Override public int read() { return 0; }
      @Override public int read(byte[] bytes, int offset, int length) { return 0; }
    }, 8); throw new AssertionError(); } catch (IOException expected) { checks++; }
    Thread.currentThread().interrupt();
    try { SubtitleFileBytes.read(new ByteArrayInputStream(data), 10); throw new AssertionError(); }
    catch (InterruptedIOException expected) { check(Thread.currentThread().isInterrupted()); }
    finally { Thread.interrupted(); }
    System.out.println("PASS_SUBTITLE_CONTENT_LOCAL " + checks + " VALUE_AND_BOUNDED_IO_NOT_ANDROID_PARSER");
  }
}
