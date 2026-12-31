package com.fingmi593.tv;

import okhttp3.HttpUrl;
import okhttp3.Protocol;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;
import okio.Buffer;
import okio.BufferedSource;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

/** Real OkHttp response values, synthetic bytes only, no response is fetched or followed. */
public final class ProtectedStrmContract {
    private static int count;
    private static final HttpUrl POINTER=HttpUrl.get("https://cdn.example.com/source.P%73trm.STRM?fake=1");
    private static final HttpUrl HTTP=HttpUrl.get("http://cdn.example.com/source.strm");
    private static final HttpUrl PLAIN=HttpUrl.get("https://cdn.example.com/source.m3u8");
    private static final String PUBLIC="https://media.example.com/content.m3u8?token=synthetic";
    private static final BooleanSupplier OPEN=() -> true;

    private static void check(boolean condition,String name) {
        if (!condition) throw new AssertionError(name);
        count++;
    }
    private static Response response(HttpUrl answer,int code,ResponseBody body) {
        return new Response.Builder().request(new Request.Builder().url(answer).build())
                .protocol(Protocol.HTTP_1_1).message("synthetic bytes").code(code).body(body).build();
    }
    private static Response response(HttpUrl answer,int code,String text) {
        return response(answer,code,ResponseBody.create(text.getBytes(StandardCharsets.UTF_8),null));
    }
    private static void fail(HttpUrl original,Response reply,BooleanSupplier owner,String reason) throws Exception {
        try (Response r=reply) {
            try { ProtectedStrmReader.read(original,r,owner); throw new AssertionError(reason); }
            catch (IOException known) { check(known.getMessage().equals(reason),reason); }
        }
    }

    public static void main(String[] arguments) throws Exception {
        check(ProtectedStrmReader.isRemotePointer(POINTER) && !ProtectedStrmReader.isRemotePointer(PLAIN),"only STRM path");
        for (var original : new HttpUrl[]{HTTP,POINTER}) {
            try (Response r=response(POINTER,200,"\uFEFF"+PUBLIC+"\r\n ignored second line")) {
                check(ProtectedStrmReader.read(original,r,OPEN).toString().equals(PUBLIC),"first UTF-8 line, HTTPS allowed");
            }
        }
        fail(POINTER,response(HTTP,200,PUBLIC),OPEN,"STRM_INSECURE_REDIRECT");
        fail(POINTER,response(POINTER,200,"http://media.example.com/film.ts"),OPEN,"STRM_INSECURE_REDIRECT");
        fail(PLAIN,response(POINTER,200,PUBLIC),OPEN,"STRM_PROTECTED_RESPONSE_REJECTED");
        fail(POINTER,response(POINTER,206,PUBLIC),OPEN,"STRM_PROTECTED_RESPONSE_REJECTED");
        fail(POINTER,response(POINTER,403,PUBLIC),OPEN,"STRM_PROTECTED_RESPONSE_REJECTED");
        fail(POINTER,response(POINTER,200,ResponseBody.create(new byte[]{(byte)0xff},null)),OPEN,"STRM_INVALID_UTF8");
        fail(POINTER,response(POINTER,200,"x".repeat(64*1024)),OPEN,"STRM_PROTECTED_RESPONSE_OVERSIZE");
        var chunked=new ResponseBody() {
            private final Buffer source=new Buffer().writeUtf8("q".repeat(64*1024+1));
            @Override public okhttp3.MediaType contentType() { return null; }
            @Override public long contentLength() { return -1L; }
            @Override public BufferedSource source() { return source; }
        };
        fail(POINTER,response(POINTER,200,chunked),OPEN,"STRM_PROTECTED_RESPONSE_OVERSIZE");
        var owner=new AtomicInteger();
        fail(POINTER,response(POINTER,200,PUBLIC),() -> owner.incrementAndGet()==1,"STRM_OWNER_RETIRED");
        for (String link : new String[]{"https://media.example.com/nested.%73trm","https://127.0.0.1/local.ts",
                "https://tv.home.arpa/internal", "file:///local", "https://secret@media.example.com/movie",
                "https://media.example.com/a b", "//media.example.com/relative"}) {
            fail(POINTER,response(POINTER,200,link),OPEN,"STRM_PUBLIC_HTTP_TARGET_REQUIRED");
        }
        System.out.println("PASS_593_PROTECTED_STRM_CONTRACT "+count+" SYNTHETIC NO_SOCKETS");
    }
}
