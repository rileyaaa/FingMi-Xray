# TV
-keep class androidx.leanback.widget.** { *; }

-keep class com.fongmi.android.tv.bean.** { *; }

-keep class com.fongmi.android.tv.ui.activity.WebActivity {
  public static boolean openWeb(java.lang.String);
  public static java.lang.String getUserAgent();
}

-keep class androidx.core.content.FileProvider {
  public static android.net.Uri getUriForFile(android.content.Context, java.lang.String, java.io.File);
}

# Gson
-keep class com.google.gson.** { *; }

# OkHttp
-dontwarn okhttp3.**
-keep class okio.** { *; }
-keep class okhttp3.** { *; }

# SLF4J
-keep class org.slf4j.** { *; }

# Kotlin
-keep class kotlin.** { *; }

# JUPnP
-dontwarn org.jupnp.**
-keep class org.jupnp.** { *; }

# Nano
-keep class fi.iki.elonen.** { *; }

# NewPipeExtractor
-keep class org.mozilla.javascript.** { *; }
-keep class org.mozilla.classfile.ClassFileWriter
-keep class org.schabi.newpipe.extractor.timeago.patterns.** { *; }
-keep class org.schabi.newpipe.extractor.services.youtube.protos.** { *; }
-dontwarn org.mozilla.javascript.JavaToJSONConverters
-dontwarn org.mozilla.javascript.tools.**
-dontwarn javax.script.**
-dontwarn jdk.dynalink.**

# Sardine
-keep class com.thegrizzlylabs.sardineandroid.** { *; }

# TVBus
-keep class com.tvbus.engine.** { *; }

# Zxing QRCode ABI
-keep class com.google.zxing.* { *; }
-keep class com.google.zxing.common.BitMatrix { *; }
-keep class com.google.zxing.common.HybridBinarizer { *; }
-keep class com.google.zxing.qrcode.QRCodeReader { *; }
-keep class com.google.zxing.qrcode.QRCodeWriter { *; }
-keep class com.google.zxing.qrcode.decoder.ErrorCorrectionLevel { *; }

# 593 optional typed JNI owner boundary (Leanback only); keep JNI names if reachable.
-keepclasseswithmembernames class com.fingmi593.tv.MpvOwnedBridge {
  native <methods>;
}
-keepclassmembers class com.fingmi593.tv.MpvOwnedBridge$RenderTicket {
  boolean accepts(long,long,long);
}
-keepclassmembers class com.fingmi593.tv.MpvProgressiveInput {
  boolean claimForNative();
  long declaredSize();
  boolean declaredSeekable();
  void open();
  int read(byte[],int,int);
  long size();
  long seek(long);
  void cancel();
  public void close();
}

# Narrow owned UDF JNI ABI: preserve the native names and exact synchronous callback.
-keepclasseswithmembernames class com.fingmi593.tv.TvUdfImage {
  native <methods>;
}
-keepclassmembers class com.fingmi593.tv.TvUdfImage {
  private int readBlocks(long, byte[], int);
}

# Narrow unencrypted DVD JNI ABI; not a player or runtime opt-in.
-keepclasseswithmembernames class com.fingmi593.tv.TvDvdTitle {
  native <methods>;
}
-keepclassmembers class com.fingmi593.tv.TvDvdTitle {
  private int readAt(long, byte[], int);
}

# Dormant clear Blu-ray source JNI callback; no loader or playback path is enabled.
-keepclasseswithmembernames class com.fingmi593.tv.TvBlurayTitle {
  native <methods>;
}
-keepclassmembers class com.fingmi593.tv.TvBlurayTitle {
  private int readSectors(long, byte[], int);
}
