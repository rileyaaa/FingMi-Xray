/* SPDX-License-Identifier: Apache-2.0 */
package androidx.media3.exoplayer.libass;

/**
 * Immutable inputs shared by a libass session and all tracks it creates.
 * The builder matches the fixed TV host's actual creation call.
 */
public final class LibassConfiguration {
  public final String fontConfig;
  public final String fontsDirectory;
  public final String defaultFontFamily;
  public final int maximumRenderPixels;
  public final int maximumGlyphCount;
  public final int maximumBitmapCacheSizeMb;

  LibassConfiguration(Builder builder) {
    fontConfig = builder.fontConfig;
    fontsDirectory = builder.fontsDirectory;
    defaultFontFamily = builder.defaultFontFamily;
    maximumRenderPixels = builder.maximumRenderPixels;
    maximumGlyphCount = builder.maximumGlyphCount;
    maximumBitmapCacheSizeMb = builder.maximumBitmapCacheSizeMb;
  }

  public static final class Builder {
    private String fontConfig;
    private String fontsDirectory;
    private String defaultFontFamily;
    private int maximumRenderPixels = 1920 * 1080;
    private int maximumGlyphCount = 4096;
    private int maximumBitmapCacheSizeMb = 48;

    public Builder setFontConfig(String value) {
      fontConfig = value;
      return this;
    }

    public Builder setFontsDirectory(String value) {
      fontsDirectory = value;
      return this;
    }

    public Builder setDefaultFontFamily(String value) {
      defaultFontFamily = value;
      return this;
    }

    public Builder setMaximumRenderPixels(int value) {
      if (value <= 0) throw new IllegalArgumentException("Render pixels must be positive");
      maximumRenderPixels = value;
      return this;
    }

    public Builder setMaximumGlyphCount(int value) {
      if (value < 0) throw new IllegalArgumentException("Glyph count must be non-negative");
      maximumGlyphCount = value;
      return this;
    }

    public Builder setMaximumBitmapCacheSizeMb(int value) {
      if (value < 0) throw new IllegalArgumentException("Bitmap cache must be non-negative");
      maximumBitmapCacheSizeMb = value;
      return this;
    }

    public LibassConfiguration build() {
      return new LibassConfiguration(this);
    }
  }
}
