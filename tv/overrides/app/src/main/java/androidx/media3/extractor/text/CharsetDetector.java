package androidx.media3.extractor.text;

import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.Objects;
import org.mozilla.universalchardet.UniversalDetector;

/** BOM and strict UTF-8 first; legacy subtitle encodings use the already upstream-pinned detector. */
public final class CharsetDetector {
    private CharsetDetector() {}
    public static String decode(byte[] data) {
        Objects.requireNonNull(data);
        int offset = 0;
        Charset charset = null;
        if (data.length >= 4 && data[0] == 0 && data[1] == 0 && (data[2]&255) == 254 && (data[3]&255) == 255) {
            charset = Charset.forName("UTF-32BE"); offset = 4;
        } else if (data.length >= 4 && (data[0]&255) == 255 && (data[1]&255) == 254 && data[2] == 0 && data[3] == 0) {
            charset = Charset.forName("UTF-32LE"); offset = 4;
        } else if (data.length >= 3 && (data[0]&255) == 239 && (data[1]&255) == 187 && (data[2]&255) == 191) {
            charset = StandardCharsets.UTF_8; offset = 3;
        } else if (data.length >= 2 && (data[0]&255) == 254 && (data[1]&255) == 255) {
            charset = StandardCharsets.UTF_16BE; offset = 2;
        } else if (data.length >= 2 && (data[0]&255) == 255 && (data[1]&255) == 254) {
            charset = StandardCharsets.UTF_16LE; offset = 2;
        }
        if (charset == null) {
            try {
                return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                        .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(data)).toString();
            } catch (CharacterCodingException legacy) {
                UniversalDetector detector = new UniversalDetector(null);
                detector.handleData(data,0,data.length); detector.dataEnd();
                String name = detector.getDetectedCharset();
                charset = name == null ? StandardCharsets.UTF_8 : Charset.forName(name);
            }
        }
        return new String(data,offset,data.length-offset,charset);
    }
}
