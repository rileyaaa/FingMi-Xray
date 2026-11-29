/*
 * Copyright 2020 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
/*
 * Test-only excerpt of FongMi/media 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d,
 * FileTypes.java f32a90de4d042624c14dcc6d3b4bcb6f4da7b4eb.
 * Exact integer/extension declarations and URI inference method. No Android runtime.
 */
package androidx.media3.common;

import android.net.Uri;
import androidx.annotation.Nullable;
import java.util.Locale;

public final class FileTypes {
  public @interface Type {}
  public static final int UNKNOWN = -1;
  public static final int AC3 = 0;
  public static final int AC4 = 1;
  public static final int ADTS = 2;
  public static final int AMR = 3;
  public static final int FLAC = 4;
  public static final int FLV = 5;
  public static final int MATROSKA = 6;
  public static final int MP3 = 7;
  public static final int MP4 = 8;
  public static final int OGG = 9;
  public static final int PS = 10;
  public static final int TS = 11;
  public static final int WAV = 12;
  public static final int WEBVTT = 13;
  public static final int JPEG = 14;
  public static final int MIDI = 15;
  public static final int AVI = 16;
  public static final int PNG = 17;
  public static final int WEBP = 18;
  public static final int BMP = 19;
  public static final int HEIF = 20;
  public static final int AVIF = 21;
  public static final int RM = 22;
  public static final int ASF = 23;
  public static final int ISO = 24;
  public static final int M2TS = 25;
  public static final int DSF = 26;
  public static final int DFF = 27;
  public static final int DTS = 28;
  public static final int MMT_TLV = 29;
  private static final String EXTENSION_AC3 = ".ac3";
  private static final String EXTENSION_EC3 = ".ec3";
  private static final String EXTENSION_AC4 = ".ac4";
  private static final String EXTENSION_ADTS = ".adts";
  private static final String EXTENSION_AAC = ".aac";
  private static final String EXTENSION_AMR = ".amr";
  private static final String EXTENSION_FLAC = ".flac";
  private static final String EXTENSION_FLV = ".flv";
  private static final String EXTENSION_MID = ".mid";
  private static final String EXTENSION_MIDI = ".midi";
  private static final String EXTENSION_SMF = ".smf";
  private static final String EXTENSION_PREFIX_MK = ".mk";
  private static final String EXTENSION_WEBM = ".webm";
  private static final String EXTENSION_PREFIX_OG = ".og";
  private static final String EXTENSION_OPUS = ".opus";
  private static final String EXTENSION_MP3 = ".mp3";
  private static final String EXTENSION_MP4 = ".mp4";
  private static final String EXTENSION_PREFIX_M4 = ".m4";
  private static final String EXTENSION_PREFIX_MP4 = ".mp4";
  private static final String EXTENSION_PREFIX_CMF = ".cmf";
  private static final String EXTENSION_PS = ".ps";
  private static final String EXTENSION_MPEG = ".mpeg";
  private static final String EXTENSION_MPG = ".mpg";
  private static final String EXTENSION_M2P = ".m2p";
  private static final String EXTENSION_TS = ".ts";
  private static final String EXTENSION_PREFIX_TS = ".ts";
  private static final String EXTENSION_WAV = ".wav";
  private static final String EXTENSION_WAVE = ".wave";
  private static final String EXTENSION_WMA = ".wma";
  private static final String EXTENSION_WMV = ".wmv";
  private static final String EXTENSION_VTT = ".vtt";
  private static final String EXTENSION_WEBVTT = ".webvtt";
  private static final String EXTENSION_JPG = ".jpg";
  private static final String EXTENSION_JPEG = ".jpeg";
  private static final String EXTENSION_AVI = ".avi";
  private static final String EXTENSION_ASF = ".asf";
  private static final String EXTENSION_PNG = ".png";
  private static final String EXTENSION_WEBP = ".webp";
  private static final String EXTENSION_BMP = ".bmp";
  private static final String EXTENSION_DIB = ".dib";
  private static final String EXTENSION_HEIC = ".heic";
  private static final String EXTENSION_HEIF = ".heif";
  private static final String EXTENSION_AVIF = ".avif";
  private static final String EXTENSION_RM = ".rm";
  private static final String EXTENSION_RMVB = ".rmvb";
  private static final String EXTENSION_ISO = ".iso";
  private static final String EXTENSION_M2TS = ".m2ts";
  private static final String EXTENSION_MTS = ".mts";
  private static final String EXTENSION_M2T = ".m2t";
  private static final String EXTENSION_DSF = ".dsf";
  private static final String EXTENSION_DFF = ".dff";
  private static final String EXTENSION_DTS = ".dts";
  private static final String EXTENSION_MMT = ".mmt";
  private static final String EXTENSION_MMTS = ".mmts";
  private static final String EXTENSION_TLV = ".tlv";

  public static @FileTypes.Type int inferFileTypeFromUri(Uri uri) {
    @Nullable String filename = uri.getLastPathSegment();
    if (filename != null) {
      filename = filename.toLowerCase(Locale.US);
    }
    if (filename == null) {
      return FileTypes.UNKNOWN;
    } else if (filename.endsWith(EXTENSION_AC3) || filename.endsWith(EXTENSION_EC3)) {
      return FileTypes.AC3;
    } else if (filename.endsWith(EXTENSION_AC4)) {
      return FileTypes.AC4;
    } else if (filename.endsWith(EXTENSION_ADTS) || filename.endsWith(EXTENSION_AAC)) {
      return FileTypes.ADTS;
    } else if (filename.endsWith(EXTENSION_AMR)) {
      return FileTypes.AMR;
    } else if (filename.endsWith(EXTENSION_FLAC)) {
      return FileTypes.FLAC;
    } else if (filename.endsWith(EXTENSION_FLV)) {
      return FileTypes.FLV;
    } else if (filename.endsWith(EXTENSION_MID)
        || filename.endsWith(EXTENSION_MIDI)
        || filename.endsWith(EXTENSION_SMF)) {
      return FileTypes.MIDI;
    } else if (filename.startsWith(
            EXTENSION_PREFIX_MK,
            /* toffset= */ filename.length() - (EXTENSION_PREFIX_MK.length() + 1))
        || filename.endsWith(EXTENSION_WEBM)) {
      return FileTypes.MATROSKA;
    } else if (filename.endsWith(EXTENSION_MP3)) {
      return FileTypes.MP3;
    } else if (filename.endsWith(EXTENSION_MP4)
        || filename.startsWith(
            EXTENSION_PREFIX_M4,
            /* toffset= */ filename.length() - (EXTENSION_PREFIX_M4.length() + 1))
        || filename.startsWith(
            EXTENSION_PREFIX_MP4,
            /* toffset= */ filename.length() - (EXTENSION_PREFIX_MP4.length() + 1))
        || filename.startsWith(
            EXTENSION_PREFIX_CMF,
            /* toffset= */ filename.length() - (EXTENSION_PREFIX_CMF.length() + 1))) {
      return FileTypes.MP4;
    } else if (filename.startsWith(
            EXTENSION_PREFIX_OG,
            /* toffset= */ filename.length() - (EXTENSION_PREFIX_OG.length() + 1))
        || filename.endsWith(EXTENSION_OPUS)) {
      return FileTypes.OGG;
    } else if (filename.endsWith(EXTENSION_PS)
        || filename.endsWith(EXTENSION_MPEG)
        || filename.endsWith(EXTENSION_MPG)
        || filename.endsWith(EXTENSION_M2P)) {
      return FileTypes.PS;
    } else if (filename.endsWith(EXTENSION_M2TS)
        || filename.endsWith(EXTENSION_MTS)
        || filename.endsWith(EXTENSION_M2T)) {
      return FileTypes.M2TS;
    } else if (filename.endsWith(EXTENSION_TS)
        || filename.startsWith(
            EXTENSION_PREFIX_TS,
            /* toffset= */ filename.length() - (EXTENSION_PREFIX_TS.length() + 1))) {
      return FileTypes.TS;
    } else if (filename.endsWith(EXTENSION_WAV) || filename.endsWith(EXTENSION_WAVE)) {
      return FileTypes.WAV;
    } else if (filename.endsWith(EXTENSION_VTT) || filename.endsWith(EXTENSION_WEBVTT)) {
      return FileTypes.WEBVTT;
    } else if (filename.endsWith(EXTENSION_JPG) || filename.endsWith(EXTENSION_JPEG)) {
      return FileTypes.JPEG;
    } else if (filename.endsWith(EXTENSION_AVI)) {
      return FileTypes.AVI;
    } else if (filename.endsWith(EXTENSION_PNG)) {
      return FileTypes.PNG;
    } else if (filename.endsWith(EXTENSION_WEBP)) {
      return FileTypes.WEBP;
    } else if (filename.endsWith(EXTENSION_BMP) || filename.endsWith(EXTENSION_DIB)) {
      return FileTypes.BMP;
    } else if (filename.endsWith(EXTENSION_HEIC) || filename.endsWith(EXTENSION_HEIF)) {
      return FileTypes.HEIF;
    } else if (filename.endsWith(EXTENSION_AVIF)) {
      return FileTypes.AVIF;
    } else if (filename.endsWith(EXTENSION_RM) || filename.endsWith(EXTENSION_RMVB)) {
      return FileTypes.RM;
    } else if (filename.endsWith(EXTENSION_ASF)
        || filename.endsWith(EXTENSION_WMA)
        || filename.endsWith(EXTENSION_WMV)) {
      return FileTypes.ASF;
    } else if (filename.endsWith(EXTENSION_ISO)) {
      return FileTypes.ISO;
    } else if (filename.endsWith(EXTENSION_DSF)) {
      return FileTypes.DSF;
    } else if (filename.endsWith(EXTENSION_DFF)) {
      return FileTypes.DFF;
    } else if (filename.endsWith(EXTENSION_DTS)) {
      return FileTypes.DTS;
    } else if (filename.endsWith(EXTENSION_MMT)
        || filename.endsWith(EXTENSION_MMTS)
        || filename.endsWith(EXTENSION_TLV)) {
      return FileTypes.MMT_TLV;
    } else {
      return FileTypes.UNKNOWN;
    }
  }
}
