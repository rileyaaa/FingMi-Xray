package androidx.media3.ui.danmaku;

import java.io.IOException;
import java.io.StringReader;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import javax.xml.parsers.ParserConfigurationException;
import javax.xml.parsers.SAXParserFactory;
import org.xml.sax.Attributes;
import org.xml.sax.InputSource;
import org.xml.sax.SAXException;
import org.xml.sax.helpers.DefaultHandler;

/** Timed XML rows. Only plain text is accepted; no external entities or executable payloads. */
public final class DanmakuXml extends DefaultHandler {
    private final List<Danmaku> rows = new ArrayList<>();
    private final StringBuilder body = new StringBuilder();
    private String metadata;
    private int seen;

    public static List<Danmaku> parse(String input) throws IOException {
        if (input.length() > 8 * 1024 * 1024 || input.contains("<!DOCTYPE") || input.contains("<!ENTITY"))
            throw new IOException("Unsupported comment document");
        DanmakuXml parser = new DanmakuXml();
        try {
            SAXParserFactory.newInstance().newSAXParser()
                    .parse(new InputSource(new StringReader(input)), parser);
        } catch (SAXException | ParserConfigurationException e) {
            throw new IOException("Cannot parse TV comments", e);
        }
        parser.rows.sort(Comparator.comparingLong(it -> it.timeMs));
        return List.copyOf(parser.rows);
    }

    @Override public InputSource resolveEntity(String publicId, String systemId) throws SAXException {
        throw new SAXException("Unexpected external reference");
    }

    @Override public void startElement(String uri, String localName, String qName, Attributes fields) throws SAXException {
        if (!"d".equals(qName)) return;
        if (++seen > 100000 || Thread.currentThread().isInterrupted()) throw new SAXException("Comment limit or cancellation");
        metadata = fields.getValue("p");
        body.setLength(0);
    }

    @Override public void characters(char[] chars, int off, int len) {
        if (metadata == null) return;
        if (len > 4096 - body.length()) metadata = null;
        else body.append(chars, off, len);
    }

    @Override public void endElement(String uri, String localName, String qName) {
        if (!"d".equals(qName) || metadata == null) return;
        String[] fields = metadata.split(",", 5);
        metadata = null;
        if (fields.length < 4) return;
        try {
            double seconds = Double.parseDouble(fields[0]);
            int mode = Integer.parseInt(fields[1]);
            float size = Float.parseFloat(fields[2]);
            int rgb = Integer.parseInt(fields[3]);
            if (!Double.isFinite(seconds) || seconds < 0 || rgb < 0 || rgb > 0xffffff) return;
            rows.add(new Danmaku(body.toString(), Math.round(seconds * 1000), mode, rgb, size, null));
        } catch (IllegalArgumentException rejected) {
            // A single malformed row does not retire the entire VOD source.
        }
    }
}
