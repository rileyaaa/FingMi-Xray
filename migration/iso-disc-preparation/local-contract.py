#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline Java route contract with test-only Android/MediaItem boundaries."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FIXTURES = {
    'androidx/annotation/Nullable.java': '''package androidx.annotation;
import java.lang.annotation.ElementType;
import java.lang.annotation.Target;
@Target({ElementType.TYPE_USE, ElementType.FIELD, ElementType.PARAMETER, ElementType.LOCAL_VARIABLE})
public @interface Nullable {}
''',
    'androidx/media3/common/util/UnstableApi.java': '''package androidx.media3.common.util;
public @interface UnstableApi {}
''',
    'android/net/Uri.java': '''package android.net;
import java.net.URI;
public final class Uri {
  private final URI uri;
  private Uri(String value) { uri = URI.create(value); }
  public static Uri parse(String value) { return new Uri(value); }
  public String getScheme() { return uri.getScheme(); }
  public String getLastPathSegment() {
    String path = uri.getRawPath();
    if (path == null) return null;
    for (int end = path.length(); end > 0;) {
      int slash = path.lastIndexOf('/', end - 1);
      if (end > slash + 1) {
        return URI.create("http://fixture/" + path.substring(slash + 1, end)).getPath().substring(1);
      }
      end = slash;
    }
    return null;
  }
}
''',
    'androidx/media3/common/C.java': '''package androidx.media3.common;
public final class C { public static final String SSAI_SCHEME = "ssai"; }
''',
    'androidx/media3/common/MimeTypes.java': '''package androidx.media3.common;
public final class MimeTypes {
  public static final String BASE_TYPE_VIDEO = "video";
  public static final String BASE_TYPE_APPLICATION = "application";
  public static final String VIDEO_ISO = BASE_TYPE_VIDEO + "/x-iso";
  public static final String APPLICATION_EXTERNALLY_LOADED_IMAGE = BASE_TYPE_APPLICATION + "/x-image-uri";
  // Model only the ASCII-case behavior needed by this route fixture.
  // Fixed MediaItem@8404c1cc calls MimeTypes@af883407.normalizeMimeType.
  // MIME parameters are not stripped; unrelated MIME aliases are out of scope.
  public static String normalizeMimeType(String value) {
    if (value == null) return null;
    char[] chars = value.toCharArray();
    for (int i = 0; i < chars.length; i++) {
      if (chars[i] >= 'A' && chars[i] <= 'Z') chars[i] += 'a' - 'A';
    }
    return new String(chars);
  }
}
''',
    'androidx/media3/common/MediaItem.java': '''package androidx.media3.common;
import android.net.Uri;
public final class MediaItem {
  public final LocalConfiguration localConfiguration;
  private MediaItem(LocalConfiguration config) { localConfiguration = config; }
  public static final class LocalConfiguration {
    public final Uri uri;
    public final String mimeType;
    LocalConfiguration(Uri uri, String mimeType) { this.uri = uri; this.mimeType = MimeTypes.normalizeMimeType(mimeType); }
  }
  public static final class Builder {
    private Uri uri;
    private String mime;
    public Builder setUri(String value) { return setUri(Uri.parse(value)); }
    public Builder setUri(Uri value) { uri = value; return this; }
    public Builder setMimeType(String value) { mime = value; return this; }
    public Builder setMediaId(String id) { return this; }
    public MediaItem build() { return new MediaItem(uri == null ? null : new LocalConfiguration(uri, mime)); }
  }
}
''',
}
MUTANTS = (
    ('extension-only', '        || MimeTypes.VIDEO_ISO.equals(config.mimeType)', '', 'route https://host/resource'),
    ('mime-only', 'FileTypes.inferFileTypeFromUri(config.uri) == FileTypes.ISO', 'false', 'route file:///disc.iso'),
    ('ignore-image-precedence', '|| MimeTypes.APPLICATION_EXTERNALLY_LOADED_IMAGE.equals(config.mimeType)', '|| false', 'route https://host/disc.iso application/x-image-uri'),
    ('ignore-ssai-precedence', 'C.SSAI_SCHEME.equals(config.uri.getScheme())', 'false', 'route ssai://host/disc.iso'),
    ('mime-prefix', 'MimeTypes.VIDEO_ISO.equals(config.mimeType)', '(config.mimeType != null && config.mimeType.startsWith(MimeTypes.VIDEO_ISO))', 'route https://host/stream video/x-iso; charset=utf-8'),
    ('missing-local-config', 'if (config == null) return false;', 'if (config == null) return true;', 'missing local configuration'),
)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def run(src):
    javac = shutil.which('javac')
    require(javac is not None, 'JDK required')
    home = Path(javac).resolve().parent.parent
    clean = dict(os.environ, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    product = src / 'IsoDiscPreparation.java'
    contract = src / 'IsoDiscPreparationContract.java'
    original = product.read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='iso-disc-preparation-local-') as temp:
        work = Path(temp)
        inputs = []
        for name, content in FIXTURES.items():
            file = work / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding='utf-8')
            inputs.append(file)
        types = work / 'androidx/media3/common/FileTypes.java'
        shutil.copyfile(src / 'FixedFileTypes.java', types)
        inputs.append(types)
        def execute(label, source):
            folder = work / label
            folder.mkdir()
            candidate = folder / product.name
            candidate.write_text(source, encoding='utf-8')
            classes = folder / 'classes'
            classes.mkdir()
            command = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
                       '-Xlint:all,-options', '-Werror', '-d', classes, *inputs, candidate, contract]
            subprocess.run(list(map(str, command)), env=clean, check=True, timeout=60)
            return subprocess.run([str(home / 'bin/java'), '-ea', '-cp', str(classes),
                                   'androidx.media3.exoplayer.source.iso.IsoDiscPreparationContract'],
                                  env=clean, text=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=60)
        result = execute('positive', original)
        require(result.returncode == 0 and result.stdout.strip() == 'PASS_ISO_DISC_PREPARATION_ROUTE 50', result.stdout)
        print(result.stdout, end='')
        for name, old, new, expected in MUTANTS:
            require(original.count(old) == 1, 'mutant anchor ' + name)
            result = execute(name, original.replace(old, new))
            require(result.returncode == 1 and 'AssertionError: ' + expected in result.stdout,
                    name + ': ' + result.stdout)
            print('PASS_REJECTED', name, next(line for line in result.stdout.splitlines() if 'AssertionError:' in line))
        print('PASS_ISO_DISC_PREPARATION_NEGATIVE_CONTROLS', len(MUTANTS), 'NOT_ANDROID_OR_DISC_NAVIGATION')


if __name__ == '__main__':
    require(len(sys.argv) == 2, 'usage: local-contract.py <iso-disc-preparation directory>')
    run(Path(sys.argv[1]).resolve())
