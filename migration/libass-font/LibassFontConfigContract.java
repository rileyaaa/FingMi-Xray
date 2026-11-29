/*
 * SPDX-License-Identifier: GPL-3.0-only
 * Test of the actual compiled font configuration writer, not a renderer mock.
 */
package androidx.media3.exoplayer.libass;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilderFactory;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.NodeList;

public final class LibassFontConfigContract {
  private static int checks;
  private interface IoAction { void run() throws IOException; }

  private static void check(boolean ok, String label) {
    if (!ok) throw new AssertionError(label);
    checks++;
  }

  private static void rejected(IoAction action, String label) throws IOException {
    try {
      action.run();
    } catch (IOException expected) {
      checks++;
      return;
    }
    throw new AssertionError("Accepted " + label);
  }

  private static Document parse(Path path) throws Exception {
    DocumentBuilderFactory f = DocumentBuilderFactory.newInstance();
    f.setFeature(XMLConstants.FEATURE_SECURE_PROCESSING, true);
    f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
    f.setAttribute(XMLConstants.ACCESS_EXTERNAL_DTD, "");
    f.setAttribute(XMLConstants.ACCESS_EXTERNAL_SCHEMA, "");
    return f.newDocumentBuilder().parse(path.toFile());
  }

  private static List<String> texts(Element element, String name) {
    NodeList nodes = element.getElementsByTagName(name);
    List<String> values = new ArrayList<>();
    for (int i = 0; i < nodes.getLength(); i++) values.add(nodes.item(i).getTextContent());
    return values;
  }

  public static void main(String[] args) throws Exception {
    Path work = Path.of(args[0]).toRealPath();
    Path actualJar = Path.of(args[1]).toRealPath();
    check(Path.of(LibassFontConfig.class.getProtectionDomain().getCodeSource()
        .getLocation().toURI()).toRealPath().equals(actualJar), "actual class source");
    File first = work.resolve("fonts & <custom> 中文").toFile();
    File second = work.resolve("mpv fonts").toFile();
    File cache = work.resolve("cache & <fonts>").toFile();
    Path output = work.resolve("fonts.conf");
    List<File> inputs = List.of(first, second, first, new File("/system/fonts"));
    LibassFontConfig.write(output.toFile(), cache, inputs);

    byte[] original = Files.readAllBytes(output);
    Document doc = parse(output);
    Element root = doc.getDocumentElement();
    check(root.getTagName().equals("fontconfig"), "root");
    check(texts(root, "dir").equals(List.of("/system/fonts", "/product/fonts",
        first.getAbsolutePath(), second.getAbsolutePath())), "ordered directories/dedup");
    check(texts(root, "cachedir").equals(List.of(cache.getAbsolutePath())), "cache path");
    check(cache.isDirectory(), "cache created");
    NodeList aliases = root.getElementsByTagName("alias");
    check(aliases.getLength() == 3, "alias count");
    check(texts((Element) aliases.item(0), "family").equals(List.of("serif", "Noto Serif")), "serif");
    check(texts((Element) aliases.item(1), "family").equals(List.of("sans-serif", "Roboto", "Noto Sans")), "sans");
    check(texts((Element) aliases.item(2), "family").equals(List.of("monospace", "Droid Sans Mono")), "mono");
    String xml = new String(original, StandardCharsets.UTF_8);
    check(xml.contains("&amp;") && xml.contains("&lt;custom&gt;") && xml.contains("中文"), "UTF-8/XML escaping");
    check(doc.getDoctype() == null && root.getElementsByTagName("include").getLength() == 0, "no includes");
    LibassFontConfig.write(output.toFile(), cache, inputs);
    check(Arrays.equals(original, Files.readAllBytes(output)), "deterministic rewrite");

    Path empty = work.resolve("empty.conf");
    LibassFontConfig.write(empty.toFile(), cache, List.of());
    check(texts(parse(empty).getDocumentElement(), "dir").equals(List.of("/system/fonts", "/product/fonts")),
        "empty list preserves Android defaults");
    rejected(() -> LibassFontConfig.write(output.toFile(), cache, null), "null list");
    rejected(() -> LibassFontConfig.write(output.toFile(), cache, Arrays.asList(first, null)), "null directory");
    rejected(() -> LibassFontConfig.write(output.toFile(), cache,
        List.of(new File(first, "bad" + (char) 1))), "illegal XML character");
    rejected(() -> LibassFontConfig.write(output.toFile(), cache,
        List.of(new File(first, "bad" + (char) 0xd800))), "unpaired surrogate");
    check(Arrays.equals(original, Files.readAllBytes(output)), "invalid input leaves target unchanged");
    File cacheFile = work.resolve("not-a-cache-directory").toFile();
    Files.writeString(cacheFile.toPath(), "file");
    rejected(() -> LibassFontConfig.write(output.toFile(), cacheFile, inputs), "cache is file");
    check(Arrays.equals(original, Files.readAllBytes(output)), "cache error leaves target unchanged");
    rejected(() -> LibassFontConfig.write(work.toFile(), cache, inputs), "output is directory");
    rejected(() -> LibassFontConfig.write(null, cache, inputs), "null output");
    rejected(() -> LibassFontConfig.write(output.toFile(), null, inputs), "null cache");
    check(Arrays.equals(original, Files.readAllBytes(output)), "all failures preserve target");
    System.out.println("PASS_LIBASS_FONT_CONFIG_JVM " + checks);
  }
}
