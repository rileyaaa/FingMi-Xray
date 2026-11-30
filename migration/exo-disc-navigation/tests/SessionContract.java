// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

public final class SessionContract {
  static int checks;
  static void check(boolean ok, String label) {
    checks++; if (!ok) throw new AssertionError(label);
  }
  interface Op { void run() throws Exception; }
  static void reject(Op operation, String token) throws Exception {
    try { operation.run(); throw new AssertionError("accepted: " + token); }
    catch (IOException e) { check(e.getMessage().contains(token), token + " got " + e); }
  }
  public static void main(String[] args) throws Exception {
    File disc = new File(args[0]).getCanonicalFile();
    System.out.println("ACTUAL_LIBBLURAY_VERSION " + HdmvNavigationSession.getBackendVersion());
    byte[] data = new byte[HdmvNavigationSession.READ_LIMIT];
    HdmvNavigationSession a = new HdmvNavigationSession(disc);
    HdmvNavigationSession b = new HdmvNavigationSession(disc);
    check(!a.isClosed() && !b.isClosed(), "two independent native sessions");
    Set<Integer> events = new HashSet<>();
    boolean realFailure = false;
    for (int i = 0; i < 40; i++) {
      try {
        HdmvNavigationSession.ReadResult r = a.read(data);
        check(r.bytes == 0, "authored NOP fixture has no media; no fake bytes");
        events.add(r.event);
      } catch (IOException e) {
        check(e.getMessage().equals("DISC_NAVIGATION_READ_FAILED"), "native no-playlist failure");
        realFailure = true; break;
      }
    }
    check(events.contains(5), "real HDMV title event");
    check(realFailure, "native read error not converted to EOF");
    a.close(); a.close();
    check(a.isClosed(), "idempotent close");
    reject(() -> a.read(data), "DISC_SESSION_CLOSED");
    reject(() -> a.send(HdmvNavigationSession.Action.MENU, -1), "DISC_SESSION_CLOSED");
    HdmvNavigationSession.ReadResult br = b.read(data);
    check(br.event != 0, "retiring one session preserves the other");
    b.close();
    try (HdmvNavigationSession c = new HdmvNavigationSession(disc)) {
      check(c.read(data).event != 0, "new session has new native state");
      try { c.send(HdmvNavigationSession.Action.UP, -2); throw new AssertionError("negative pts"); }
      catch (IllegalArgumentException expected) { checks++; }
      try { c.read(new byte[10]); throw new AssertionError("short read buffer"); }
      catch (IllegalArgumentException expected) { checks++; }
    }
    reject(() -> new HdmvNavigationSession(new File(disc, "missing")), "DISC_CANONICAL_LOCAL_INPUT_REQUIRED");
    Path link = disc.toPath().resolveSibling("disc-link");
    Files.deleteIfExists(link); Files.createSymbolicLink(link, disc.toPath());
    reject(() -> new HdmvNavigationSession(link.toFile()), "DISC_CANONICAL_LOCAL_INPUT_REQUIRED");
    Files.delete(link);
    File invalid = new File(disc, "invalid.bin");
    Files.write(invalid.toPath(), new byte[8192]);
    reject(() -> new HdmvNavigationSession(invalid), "DISC_");
    List<HdmvNavigationSession> many = new ArrayList<>();
    try {
      for (int i = 0; i < 16; i++) many.add(new HdmvNavigationSession(disc));
      reject(() -> new HdmvNavigationSession(disc), "DISC_SESSION_CAPACITY");
    } finally { for (HdmvNavigationSession s : many) s.close(); }
    // Real concurrent native reads versus close, repeated; no fake native object.
    for (int round = 0; round < 32; round++) {
      HdmvNavigationSession s = new HdmvNavigationSession(disc);
      ExecutorService executor = Executors.newSingleThreadExecutor();
      Future<?> f = executor.submit(() -> {
        try { for (int i = 0; i < 16; i++) s.read(new byte[HdmvNavigationSession.READ_LIMIT]); }
        catch (IOException expected) { /* retirement or genuine NOP fixture error */ }
      });
      s.close(); f.get(3, TimeUnit.SECONDS); executor.shutdown();
      check(executor.awaitTermination(3, TimeUnit.SECONDS), "reader closes without deadlock");
    }
    framing();
    System.out.println("PASS_DISC_SESSION_NATIVE_AND_FRAMING checks=" + checks + " NOT_ANDROID_NOT_PLAYBACK");
  }
  static void framing() throws Exception {
    byte[] m2ts = new byte[192 * 7], expected = new byte[188 * 7];
    Random r = new Random(61); r.nextBytes(m2ts);
    for (int i=0;i<7;i++) { m2ts[i*192+4]=0x47; System.arraycopy(m2ts,i*192+4,expected,i*188,188); }
    for (int size : new int[]{1, 3, 187, 188, 191, 192, 193, 6144}) {
      M2tsPacketReader reader = new M2tsPacketReader(); ByteArrayOutputStream out = new ByteArrayOutputStream();
      byte[] buffer = new byte[size]; int offset=0;
      while (offset < m2ts.length) {
        int n=reader.drain(buffer,0,buffer.length); if(n>0) { out.write(buffer,0,n); continue; }
        offset+=reader.push(m2ts,offset,Math.min(size,m2ts.length-offset));
      }
      int n; while ((n=reader.drain(buffer,0,buffer.length))>0) out.write(buffer,0,n);
      reader.finish(); check(Arrays.equals(out.toByteArray(),expected), "lossless packet framing "+size);
    }
    M2tsPacketReader reader = new M2tsPacketReader(); byte[] bad=new byte[192];
    reject(() -> reader.push(bad,0,192), "DISC_M2TS_SYNC_LOST");
    reader.reset(); reader.push(m2ts,0,191);
    reject(reader::finish,"DISC_TRUNCATED_M2TS_PACKET");
    reader.reset(); reader.finish(); checks++;
  }
}
