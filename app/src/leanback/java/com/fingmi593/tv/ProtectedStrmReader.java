package com.fingmi593.tv;

import com.fingmi593.policy.RemoteMediaAddress;
import okhttp3.HttpUrl;
import okhttp3.Response;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.function.BooleanSupplier;

/** Decode a completed response already owned by the scoped HTTP session. Does not open a socket. */
final class ProtectedStrmReader {
    private static final int MAX_BYTES=64*1024;

    private ProtectedStrmReader() {}

    static boolean isRemotePointer(HttpUrl url) {
        if (url==null || url.pathSegments().isEmpty()) return false;
        var parts=url.pathSegments();
        return parts.get(parts.size()-1).toLowerCase(Locale.ROOT).endsWith(".strm");
    }

    static HttpUrl read(HttpUrl requestedPointer,Response response,BooleanSupplier stillOwned) throws IOException {
        if (!stillOwned.getAsBoolean()) throw new IOException("STRM_OWNER_RETIRED");
        if (!isRemotePointer(requestedPointer) || !safe(requestedPointer)
                || !safe(response.request().url()) || response.code()!=200 || response.body()==null) {
            throw new IOException("STRM_PROTECTED_RESPONSE_REJECTED");
        }
        HttpUrl answered=response.request().url();
        if (requestedPointer.isHttps() && !answered.isHttps()) throw new IOException("STRM_INSECURE_REDIRECT");
        if (response.body().contentLength()>=MAX_BYTES) throw new IOException("STRM_PROTECTED_RESPONSE_OVERSIZE");
        String content;
        try (InputStream input=response.body().byteStream()) {
            try {
                content=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                        .onUnmappableCharacter(CodingErrorAction.REPORT)
                        .decode(ByteBuffer.wrap(bounded(input,stillOwned))).toString();
            } catch (CharacterCodingException invalid) {
                throw new IOException("STRM_INVALID_UTF8");
            }
        }
        if (!stillOwned.getAsBoolean()) throw new IOException("STRM_OWNER_RETIRED");
        if (content.startsWith("\uFEFF")) content=content.substring(1);
        String line=content.split("\\R",2)[0].trim();
        if (!(line.regionMatches(true,0,"http://",0,7) || line.regionMatches(true,0,"https://",0,8))) {
            throw new IOException("STRM_PUBLIC_HTTP_TARGET_REQUIRED");
        }
        for (int i=0;i<line.length();i++) {
            if (Character.isWhitespace(line.charAt(i)) || Character.isISOControl(line.charAt(i))) {
                throw new IOException("STRM_PUBLIC_HTTP_TARGET_REQUIRED");
            }
        }
        HttpUrl target=HttpUrl.parse(line);
        if (!safe(target) || isRemotePointer(target)) throw new IOException("STRM_PUBLIC_HTTP_TARGET_REQUIRED");
        if (answered.isHttps() && !target.isHttps()) throw new IOException("STRM_INSECURE_REDIRECT");
        return target;
    }

    private static byte[] bounded(InputStream input,BooleanSupplier stillOwned) throws IOException {
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        byte[] buffer=new byte[2048];
        int n;
        while (true) {
            if (!stillOwned.getAsBoolean()) throw new IOException("STRM_OWNER_RETIRED");
            n=input.read(buffer);
            if (n==-1) break;
            if (n==0) throw new IOException("STRM_EMPTY_READ");
            if (bytes.size()+n>=MAX_BYTES) throw new IOException("STRM_PROTECTED_RESPONSE_OVERSIZE");
            bytes.write(buffer,0,n);
        }
        return bytes.toByteArray();
    }

    private static boolean safe(HttpUrl url) {
        return url!=null && url.encodedUsername().isEmpty() && url.encodedPassword().isEmpty()
                && RemoteMediaAddress.isPublicTarget(url.host());
    }
}
