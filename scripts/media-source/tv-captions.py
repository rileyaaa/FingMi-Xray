"""Build the open TV variant of Media3 UI. No classes or code from a proprietary APK."""
from io import BytesIO
import os
from pathlib import Path
import runpy
import subprocess
from urllib.request import urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
FF = runpy.run_path(str(HERE / "build-ffmpeg.py"))
require, checked, archive = FF["require"], FF["checked"], FF["archive"]
one = runpy.run_path(str(HERE / "tv-source.py"))["one"]
UI = "androidx/media3/ui/"
URL = "https://dl.google.com/dl/android/maven2/androidx/media3/media3-ui/1.11.1/media3-ui-1.11.1-sources.jar"
PIN = "2abea5e2d78f123206a552d99fffd93a54a5c923d78c42416cc5d1d69193c901"
NOTICE = ("AndroidX Media3 UI 1.11.1, Apache License 2.0\n" + URL + "\nSHA-256 " + PIN +
          "\nModified by FingMi 593: TV outline/shadow, text scale, bitmap brightness and position.\n"
          "Painter uses Objects.requireNonNull and omits build-only Checker annotations.\n")


def style(src):
    src = one(src, "public final class CaptionStyleCompat {", """public final class CaptionStyleCompat {
  public static final float DEFAULT_EDGE_WIDTH = 2f;
  public static final float DEFAULT_SHADOW_OFFSET = 2f;
  public final float edgeWidth;
  public final float shadowOffset;""")
    signature = """      @Nullable Typeface typeface) {"""
    return one(src, signature, signature + """
    this(foregroundColor, backgroundColor, windowColor, edgeType, edgeColor, typeface,
        DEFAULT_EDGE_WIDTH, DEFAULT_SHADOW_OFFSET);
  }

  public CaptionStyleCompat(int foregroundColor, int backgroundColor, int windowColor,
      @EdgeType int edgeType, int edgeColor, @Nullable Typeface typeface,
      float edgeWidth, float shadowOffset) {
    this.edgeWidth = TvCaptionMetrics.width(edgeWidth);
    this.shadowOffset = TvCaptionMetrics.shadow(shadowOffset);""")


def subtitle(src):
    src = one(src, "    this.viewType = viewType;", "    this.viewType = viewType;\n    updateOutput();")
    return one(src, "  private void updateOutput() {", """  private final TvCaptionMetrics tv = new TvCaptionMetrics();

  public void setBitmapSubtitleBrightness(float value) {
    tv.brightness(value);
    updateOutput();
  }

  public void setTextSizeScale(float value, float fraction) {
    setFractionalTextSize(tv.size(value, fraction));
  }

  public void setBottomPosition(float fraction) {
    tv.position(fraction);
    updateOutput();
  }

  private void updateOutput() {
    if (innerSubtitleView instanceof CanvasSubtitleOutput target) target.tv = tv;""")


def canvas(src):
    src = one(src, "  private float bottomPaddingFraction;",
              "  private float bottomPaddingFraction;\n  TvCaptionMetrics tv = new TvCaptionMetrics();")
    src = one(src, "    int cueCount = cues.size();",
              "    int shift = tv.shift(viewHeightMinusPadding);\n    int cueCount = cues.size();")
    src = one(src, "          cueTextSizePx,", "          tv.embedded(cueTextSizePx),")
    src = one(src, "      painter.draw(", "      painter.brightness(tv.brightness());\n      painter.draw(")
    return one(src, "          top,\n          right,\n          bottom);",
               "          top + shift,\n          right,\n          bottom + shift);")


def painter(src):
    for name in ("MonotonicNonNull", "RequiresNonNull"):
        src = one(src, "import org.checkerframework.checker.nullness.qual." + name + ";\n", "")
    for condition in ('"cueText"', '"cueBitmap"', '{"cueBitmap", "bitmapRect"}'):
        src = one(src, "  @RequiresNonNull(" + condition + ")\n", "")
    src = src.replace("@MonotonicNonNull ", "")
    src = one(src, "com.google.common.base.Preconditions.checkNotNull", "java.util.Objects.requireNonNull")
    src = src.replace("checkNotNull(", "requireNonNull(")
    src = one(src, "  private final float outlineWidth;", """  private final float density;
  private float outlineWidth;
  private float tvBitmapBrightness = 1f;

  void brightness(float value) {
    if (tvBitmapBrightness == value) return;
    tvBitmapBrightness = value;
    bitmapPaint.setColorFilter(value == 1f ? null
        : new android.graphics.ColorMatrixColorFilter(TvCaptionMetrics.rgb(value)));
  }""")
    src = one(src, "  private final float shadowOffset;", "  private float shadowOffset;")
    src = one(src, "    outlineWidth = twoDpInPx;", "    density = displayMetrics.density;\n    outlineWidth = twoDpInPx;")
    # Re-evaluate even on a cached layout. A zero-width outline must not draw a hairline.
    src = one(src, "    boolean isTextCue = cue.bitmap == null;", """    outlineWidth = style.edgeWidth * density;
    shadowOffset = style.shadowOffset * density;
    boolean isTextCue = cue.bitmap == null;""")
    src = one(src, "    if (edgeType == CaptionStyleCompat.EDGE_TYPE_OUTLINE) {\n      textPaint.setStrokeJoin",
              "    if (edgeType == CaptionStyleCompat.EDGE_TYPE_OUTLINE && outlineWidth > 0) {\n      textPaint.setStrokeJoin")
    return one(src, "      textPaint.setShadowLayer(shadowRadius, shadowOffset, shadowOffset, edgeColor);",
               "      if (shadowOffset > 0) textPaint.setShadowLayer(shadowRadius, shadowOffset, shadowOffset, edgeColor);")


CONVERT = {"CaptionStyleCompat": style, "SubtitleView": subtitle,
           "CanvasSubtitleOutput": canvas, "SubtitlePainter": painter}
EXPECTED = {UI + name + ".class" for name in (
    *CONVERT, "SubtitleView$Output", "SubtitleView$ViewType", "CaptionStyleCompat$EdgeType")}


def files(data):
    with ZipFile(BytesIO(data)) as zipfile:
        names = [name for name in zipfile.namelist() if not name.endswith("/")]
        require(len(set(names)) == len(names) and zipfile.testzip() is None, "Invalid UI archive")
        return {name: zipfile.read(name) for name in names}


def materialize(extras, out):
    if extras is not None:
        body = (extras / "ui-sources.jar").read_bytes()
    else:
        with urlopen(URL, timeout=90) as response:
            require(response.geturl() == URL and response.status == 200, "Unverified UI source")
            body = response.read(2 * 1024 * 1024)
    original = files(checked(body, PIN, "Media3 UI source"))
    units = []
    for name, convert in CONVERT.items():
        path = out / (name + ".java")
        text = original[UI + path.name].decode()
        require("Apache License" in text and "Copyright" in text, "UI source notice missing")
        path.write_text("// Modified for FingMi 593 TV. See META-INF/FINGMI-UI-NOTICE.txt.\n" + convert(text))
        units.append(path)
    return units + [HERE / "TvCaptionMetrics.java"]


def merge(ui, updated, license_text):
    aar = files(ui)
    jar = files(aar["classes.jar"])
    expected = EXPECTED | {UI + "TvCaptionMetrics.class"}
    require(updated.keys() == expected and updated.keys() & jar.keys() == EXPECTED, "Caption class set changed")
    for name, code in updated.items():
        require(code.startswith(b"\xca\xfe\xba\xbe"), "Invalid caption output: " + name)
        jar[name] = code
    aar["classes.jar"] = archive(jar)
    aar["META-INF/FINGMI-UI-NOTICE.txt"] = NOTICE.encode()
    aar["META-INF/FINGMI-UI-APACHE.txt"] = license_text
    return archive(aar)


def build(base, extras, dest, sdk, ui):
    pins = {name: digest for digest, name, url in (row.split() for row in FF["LOCK"].read_text().splitlines())}
    checked(ui, pins["google/ui.aar"], "Media3 UI")
    license_text = checked((base.parent / "open/LICENSE").read_bytes(), pins["open/LICENSE"], "Apache-2.0")
    out = dest / "captions"
    out.mkdir()
    original = out / "original.jar"
    original.write_bytes(files(ui)["classes.jar"])
    classes = out / "classes"
    units = materialize(extras, out)
    # Compile independently of the input lock order.
    annotation = out / "annotation.jar"
    common = out / "common.jar"
    annotation.write_bytes(checked((base / annotation.name).read_bytes(), pins["google/annotation.jar"], "annotations"))
    common.write_bytes(files(checked((base / "common.aar").read_bytes(), pins["google/common.aar"], "common"))["classes.jar"])
    libs = [sdk, original, annotation, common]
    require(all(item.is_file() for item in libs), "Missing UI compiler input")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "21", "-target", "21",
                    "-encoding", "UTF-8", "-proc:none", "-cp", os.pathsep.join(map(str, libs)),
                    "-d", classes, *units], check=True)
    updated = {item.relative_to(classes).as_posix(): item.read_bytes() for item in classes.rglob("*.class")}
    merged = merge(ui, updated, license_text)
    (out / "fingmi593-ui-open.aar").write_bytes(merged)
    print("OPEN_TV_CAPTIONS verified source 1.11.1", len(updated), "classes, AAR SHA-256",
          FF["sha256"](merged).hexdigest(), flush=True)
    return merged
