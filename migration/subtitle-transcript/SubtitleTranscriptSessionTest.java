// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import static org.junit.Assert.*;

import android.net.Uri;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Player;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleParser;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Supplier;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/** Real Media3 player-state/listener APIs, synthetic media/selection, real file parser. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class SubtitleTranscriptSessionTest {
  private static final Uri PRIMARY = Uri.parse("file:///primary.srt");
  private static final Uri SECONDARY = Uri.parse("file:///secondary.vtt");
  private static final String SRT = "1\n00:00:01,000 --> 00:00:02,500\nprimary\n\n";
  private static final String VTT = "WEBVTT\n\n00:00:03.000 --> 00:00:04.000\nsecondary\n\n";
  private static MediaItem.SubtitleConfiguration config(Uri uri, String id, String mime) {
    return new MediaItem.SubtitleConfiguration.Builder(uri).setId(id).setMimeType(mime).build();
  }
  private static MediaItem media() {
    return new MediaItem.Builder().setMediaId("same").setUri("file:///movie.mkv")
        .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build())
        .setSubtitleConfigurations(Arrays.asList(config(PRIMARY, "external:one", MimeTypes.APPLICATION_SUBRIP),
            config(SECONDARY, "external:two", MimeTypes.TEXT_VTT))).build();
  }
  private static Format selected(String id, String mime) {
    return new Format.Builder().setId(id).setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES)
        .setCodecs(mime).build();
  }
  private static Format primary() { return selected("1:external:one", MimeTypes.APPLICATION_SUBRIP); }
  private static Format secondary() { return selected("2:external:two", MimeTypes.TEXT_VTT); }
  private static SubtitleContent value(String label) {
    SubtitleContent.Builder b = new SubtitleContent.Builder(10, 100);
    b.add(1000000L, 2000000L, label, false);
    return b.build();
  }
  private static SubtitleContent result(Supplier<SubtitleContent> poll) throws Exception {
    long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
    do {
      SubtitleContent content = poll.get();
      if (content.state != SubtitleContent.State.LOADING) return content;
      Thread.sleep(1);
    } while (System.nanoTime() < end);
    throw new AssertionError("content timed out");
  }

  private static final class Fixture extends SimpleBasePlayer {
    private final Map<MediaItem.RequestMetadata, Object> uids = new IdentityHashMap<>();
    private State state = new State.Builder().setAvailableCommands(
        new Player.Commands.Builder().addAllCommands().build()).build();
    Fixture() { super(Looper.getMainLooper()); }
    @Override protected State getState() { return state; }
    void show(MediaItem item, boolean dynamic, int playbackState, Format... formats) {
      List<Tracks.Group> groups = new ArrayList<>();
      for (Format format : formats) groups.add(new Tracks.Group(new TrackGroup(format.id, format), false,
          new int[] {C.FORMAT_HANDLED}, new boolean[] {true}));
      MediaItemData data = new MediaItemData.Builder(uids.computeIfAbsent(item.requestMetadata, unused -> new Object())).setMediaItem(item)
          .setDurationUs(10000000L).setIsDynamic(dynamic).setTracks(new Tracks(groups)).build();
      state = new State.Builder().setAvailableCommands(new Player.Commands.Builder().addAllCommands().build())
          .setPlaylist(Collections.singletonList(data)).setCurrentMediaItemIndex(0)
          .setPlaybackState(playbackState).build();
      invalidateState();
    }
  }

  @Test public void actualFileLoaderAndIndependentOffsets() throws Exception {
    Fixture player = new Fixture(); MediaItem item = media();
    AtomicInteger reads = new AtomicInteger();
    try (SubtitleTranscriptSession session = new SubtitleTranscriptSession()) {
      session.setPlayer(player);
      session.setLoader(new DefaultSubtitleContentLoader(() -> new ByteArrayDataSource(uri -> {
        reads.incrementAndGet();
        if (PRIMARY.equals(uri)) return SRT.getBytes(StandardCharsets.UTF_8);
        if (SECONDARY.equals(uri)) return VTT.getBytes(StandardCharsets.UTF_8);
        throw new IOException("unexpected uri");
      })));
      session.forMediaItem(item);
      player.show(item, false, Player.STATE_READY, primary(), secondary());
      session.setContentEnabled(true);
      SubtitleContent first = result(() -> session.getContent(primary(), 100));
      SubtitleContent second = result(() -> session.getContent(secondary(), -200));
      assertEquals(SubtitleContent.State.COMPLETE, first.state);
      assertEquals(SubtitleContent.State.COMPLETE, second.state);
      assertEquals("primary", first.entries.get(0).text);
      assertEquals(1100000L, first.entries.get(0).startTimeUs);
      assertEquals("secondary", second.entries.get(0).text);
      assertEquals(2800000L, second.entries.get(0).startTimeUs);
      assertSame(first, session.getContent(primary(), 100));
      assertSame(second, session.getContent(secondary(), -200));
      assertEquals(1000000L, session.getContent(primary(), 0).entries.get(0).startTimeUs);
      assertEquals(2, reads.get());
    }
  }

  @Test public void exactGenerationAndPreloadPromotion() throws Exception {
    Fixture player = new Fixture(); MediaItem a = media(), b = media();
    assertEquals(a, b); assertNotSame(a.requestMetadata, b.requestMetadata);
    assertFalse(SubtitleTranscript.sameMedia(a, b));
    assertTrue(SubtitleTranscript.sameMedia(a, a.buildUpon().build()));
    CountDownLatch entered = new CountDownLatch(1), interrupted = new CountDownLatch(1), release = new CountDownLatch(1);
    try (SubtitleTranscriptSession session = new SubtitleTranscriptSession()) {
      session.setPlayer(player);
      session.setLoader((item, uri, format) -> {
        if (item.requestMetadata == a.requestMetadata) {
          entered.countDown();
          for (;;) {
            try {
              if (!release.await(5, TimeUnit.SECONDS)) throw new IOException("fixture timed out");
              return value("old");
            } catch (InterruptedException ignored) { interrupted.countDown(); }
          }
        }
        assertSame(b.requestMetadata, item.requestMetadata);
        return value("new");
      });
      session.forMediaItem(a); player.show(a, false, Player.STATE_READY, primary());
      session.setContentEnabled(true);
      assertSame(SubtitleContent.LOADING, session.getContent(primary(), 0));
      assertTrue(entered.await(5, TimeUnit.SECONDS));
      session.setPreloadMediaItem(b); session.forMediaItem(b);
      assertSame(SubtitleContent.LOADING, session.getContent(primary(), 0));
      player.show(b, false, Player.STATE_READY, primary());
      session.setPreloadMediaItem(null);
      assertTrue(interrupted.await(5, TimeUnit.SECONDS));
      SubtitleContent fresh = result(() -> session.getContent(primary(), 0));
      assertEquals("new", fresh.entries.get(0).text);
      release.countDown();
      assertSame(fresh, session.getContent(primary(), 0));
      player.show(b, false, Player.STATE_IDLE, primary());
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(primary(), 0));
    } finally { release.countDown(); }
  }

  @Test public void wrongTrackAndUnprovenTimeBaseNeverLoad() throws Exception {
    Fixture player = new Fixture(); MediaItem item = media(); AtomicInteger reads = new AtomicInteger();
    try (SubtitleTranscriptSession session = new SubtitleTranscriptSession()) {
      session.setPlayer(player); session.setLoader((media, uri, format) -> { reads.incrementAndGet(); return value("unexpected"); });
      session.forMediaItem(item); session.setContentEnabled(true);
      Format raw = selected("external:one", MimeTypes.APPLICATION_SUBRIP);
      Format wrong = selected("2:external:one", MimeTypes.APPLICATION_SUBRIP);
      Format embedded = primary().buildUpon().setContainerMimeType(MimeTypes.VIDEO_MATROSKA).build();
      player.show(item, false, Player.STATE_READY, raw, wrong, embedded);
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(raw, 0));
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(wrong, 0));
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(embedded, 0));
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(primary(), 0));
      player.show(item, true, Player.STATE_READY, primary());
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(primary(), 0));
      assertEquals(0, reads.get());
    }
  }

  @Test public void retryPanelDisableAndLoaderReplacement() throws Exception {
    Fixture player = new Fixture(); MediaItem item = media(); AtomicInteger reads = new AtomicInteger();
    try (SubtitleTranscriptSession session = new SubtitleTranscriptSession()) {
      session.setPlayer(player);
      session.setLoader((media, uri, format) -> {
        if (reads.incrementAndGet() == 1) throw new IOException("fixture");
        return value("retried");
      });
      session.forMediaItem(item); player.show(item, false, Player.STATE_READY, primary()); session.setContentEnabled(true);
      assertSame(SubtitleContent.ERROR, result(() -> session.getContent(primary(), 0)));
      assertTrue(session.canRetryContent(primary()));
      session.retryContent(primary());
      assertEquals("retried", result(() -> session.getContent(primary(), 0)).entries.get(0).text);
      assertFalse(session.canRetryContent(primary()));
      session.setContentEnabled(false);
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(primary(), 0));
      session.setLoader((media, uri, format) -> value("replacement"));
      session.setContentEnabled(true);
      assertEquals("replacement", result(() -> session.getContent(primary(), 0)).entries.get(0).text);
      session.close();
      assertSame(SubtitleContent.UNSUPPORTED, session.getContent(primary(), 0));
    }
  }

  @Test public void ordinaryRenderingParserRemainsGenuine() {
    try (SubtitleTranscriptSession session = new SubtitleTranscriptSession()) {
      SubtitleParser.Factory source = session.forMediaItem(media());
      SubtitleParser.Factory fallback = new SubtitleTranscriptParserFactory((SubtitleTranscript) source);
      SubtitleParser.Factory fixed = DefaultSubtitleParserFactory.createForExtraction();
      Format raw = new Format.Builder().setSampleMimeType(MimeTypes.APPLICATION_SUBRIP).build();
      Format bitmap = new Format.Builder().setSampleMimeType(MimeTypes.APPLICATION_PGS).build();
      assertEquals(fixed.supportsFormat(raw), source.supportsFormat(raw));
      assertEquals(fixed.getCueReplacementBehavior(raw), source.getCueReplacementBehavior(raw));
      assertEquals(fixed.create(raw).getClass(), fallback.create(raw).getClass());
      assertEquals(fixed.supportsFormat(bitmap), source.supportsFormat(bitmap));
      assertEquals(fixed.supportsFormat(bitmap), fallback.supportsFormat(bitmap));
    }
  }
}
