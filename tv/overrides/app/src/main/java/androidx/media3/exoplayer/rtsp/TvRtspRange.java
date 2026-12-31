/*
 * Copyright 2026 FingMi-Xray contributors
 * Licensed under the Apache License, Version 2.0.
 */
package androidx.media3.exoplayer.rtsp;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeFormatterBuilder;
import java.time.format.ResolverStyle;
import java.time.temporal.ChronoField;
import java.util.Locale;
import java.util.function.Function;
import java.util.regex.Pattern;

/** Immutable, validated RTSP range. Values are playback metadata, never HTTP headers.
 * The source exposes a zero-based catch-up window and maps seeks back to server time. */
public final class TvRtspRange {
  private static final Pattern CLOCK = Pattern.compile("[0-9]{8}T[0-9]{6}(?:\\.[0-9]{1,3})?Z");
  private static final Pattern SECONDS = Pattern.compile("[0-9]{1,12}(?:\\.[0-9]{1,3})?");
  private static final DateTimeFormatter CLOCK_FORMAT = new DateTimeFormatterBuilder()
      .appendPattern("uuuuMMdd'T'HHmmss")
      .optionalStart().appendFraction(ChronoField.NANO_OF_SECOND, 1, 3, true).optionalEnd()
      .appendLiteral('Z').toFormatter(Locale.ROOT).withResolverStyle(ResolverStyle.STRICT);
  private static final DateTimeFormatter CLOCK_OUTPUT =
      DateTimeFormatter.ofPattern("uuuuMMdd'T'HHmmss", Locale.ROOT).withZone(ZoneOffset.UTC);
  public final boolean clock, now;
  public final long startMs;
  /** -1 means an open end, not a media duration. */
  public final long endMs;

  private TvRtspRange(boolean clock, boolean now, long start, long end) {
    if (start < 0 || end != -1 && end < start) throw new IllegalArgumentException("Invalid RTSP range bounds");
    this.clock=clock;this.now=now;this.startMs=start;this.endMs=end;
  }
  public static TvRtspRange parse(String value) {
    if (value == null || value.length() > 96 || value.indexOf('\r') >= 0 || value.indexOf('\n') >= 0)
      throw new IllegalArgumentException("Invalid RTSP range");
    boolean clock=value.startsWith("clock=");
    if (!clock && !value.startsWith("npt=") && !value.startsWith("npt:"))
      throw new IllegalArgumentException("Unsupported RTSP range");
    String[] bounds=value.substring(clock?6:4).split("-", -1);
    if (bounds.length!=2 || bounds[0].isEmpty()) throw new IllegalArgumentException("Invalid RTSP range");
    boolean now=!clock && bounds[0].equals("now");
    if (now && !bounds[1].isEmpty()) throw new IllegalArgumentException("A live RTSP range cannot have a fixed end");
    long start=now?0:clock?parseClock(bounds[0]):parseSeconds(bounds[0]);
    long end=bounds[1].isEmpty()?-1:clock?parseClock(bounds[1]):parseSeconds(bounds[1]);
    return new TvRtspRange(clock,now,start,end);
  }
  private static long parseSeconds(String text) {
    if (!SECONDS.matcher(text).matches()) throw new IllegalArgumentException("Invalid NPT timestamp");
    return new BigDecimal(text).movePointRight(3).longValueExact();
  }
  static long parseClock(String text) {
    if (!CLOCK.matcher(text).matches()) throw new IllegalArgumentException("Invalid UTC timestamp");
    try { return LocalDateTime.parse(text,CLOCK_FORMAT).toInstant(ZoneOffset.UTC).toEpochMilli(); }
    catch (java.time.DateTimeException e) { throw new IllegalArgumentException("Invalid UTC timestamp",e); }
  }
  private static String seconds(long millis) {
    return BigDecimal.valueOf(millis,3).setScale(3,RoundingMode.UNNECESSARY).toPlainString();
  }
  private static String clock(long millis) {
    if(millis<0)throw new IllegalArgumentException("Invalid UTC timestamp");
    String base=CLOCK_OUTPUT.format(Instant.ofEpochMilli(millis));
    long fraction=millis%1000;
    return base+(fraction==0?"":String.format(Locale.ROOT,".%03d",fraction))+"Z";
  }
  public String header(long offsetMs) {
    if(offsetMs<0)throw new IllegalArgumentException("Negative RTSP seek");
    if(now) {
      if(offsetMs!=0)throw new IllegalArgumentException("Cannot map a live RTSP seek");
      return "npt=now-";
    }
    long start=Math.addExact(startMs,offsetMs);
    if(endMs!=-1)start=Math.min(start,endMs);
    return (clock?"clock="+clock(start):"npt="+seconds(start))+"-"+
        (endMs==-1?"":clock?clock(endMs):seconds(endMs));
  }
  public long durationMs() {return endMs==-1?-1:endMs-startMs;}
  public long responsePositionMs(String response, long requestedOffsetMs) {
    if(response==null)return requestedOffsetMs;
    TvRtspRange actual=parse(response);
    // A server answering in another time domain cannot identify the requested window.
    if(actual.clock!=clock)throw new IllegalArgumentException("RTSP range time domain changed");
    if(now)return requestedOffsetMs;
    if(actual.now)throw new IllegalArgumentException("Server replaced a fixed range with live playback");
    long position=actual.startMs-startMs;
    if(position<0 || durationMs()!=-1 && position>durationMs())
      throw new IllegalArgumentException("RTSP reply outside the requested range");
    return position;
  }
  public static String resolve(String scheme,String explicit,Function<String,String> headers) {
    if(!"rtsp".equalsIgnoreCase(scheme)&&!"rtspt".equalsIgnoreCase(scheme))return null;
    String value=explicit;
    if((value==null||value.isBlank())&&headers!=null) {
      value=headers.apply("Range");
      if(value==null)value=headers.apply("range");
    }
    return value==null||value.isBlank()?null:parse(value.trim()).header(0);
  }
  public static String clockRange(long start,long end) {
    return new TvRtspRange(true,false,start,end).header(0);
  }
}
