package com.fingmi593.tv;

import java.lang.reflect.Proxy;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.Protocol;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;

/** Drives the real loaned Call.Factory API with an in-memory fake Call; requests cannot reach a network. */
public final class ProtectedStrmLoaderContract {
    static final String SOURCE="https://edge.example.com/feed.strm";
    static final String SAME="https://edge.example.com/play.m3u8";
    static final String OTHER="https://other.example.com/play.m3u8";
    static final Map<String,String> HEADERS=Map.of("Authorization","fake", "Cookie","fake-cookie","User-Agent","test",
            "X-Custom-Credential","fake-custom","Referer","https://edge.example.com/fake","Proxy-Authorization","fake-proxy");
    static int checks;
    static void test(boolean condition,String label) { if(!condition)throw new AssertionError(label);checks++; }

    static final class ScopedCall implements Call.Factory {
        Request request;
        Callback callback;
        Call fake;
        boolean cancelled;
        int creates, starts;
        Runnable beforeReturning=() -> {};
        @Override public Call newCall(Request input) {
            creates++;
            request=input;
            fake=(Call)Proxy.newProxyInstance(Call.class.getClassLoader(),new Class<?>[]{Call.class},(proxy,method,args) ->
                    switch (method.getName()) {
                        case "enqueue" -> {starts++;callback=(Callback)args[0];yield null;}
                        case "isCanceled" -> cancelled;
                        case "cancel" -> {cancelled=true;yield null;}
                        default -> throw new AssertionError("unexpected fake call operation: "+method.getName());
                    });
            beforeReturning.run();
            return fake;
        }
        void deliver(String answer,int code,String body) throws Exception {
            Request from=new Request.Builder().url(answer).build();
            try(Response r=new Response.Builder().request(from).code(code).message("synthetic").protocol(Protocol.HTTP_1_1)
                    .body(ResponseBody.create(body.getBytes(StandardCharsets.UTF_8),null)).build()) {
                callback.onResponse(fake,r);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        AtomicBoolean owner=new AtomicBoolean(true);
        ProtectedStrmLoader.Resolution[] resolved={null};
        int[] failures={0};
        var ok=new ScopedCall();
        Call ready=ProtectedStrmLoader.start(ok,SOURCE,HEADERS,owner::get,x -> resolved[0]=x,() -> failures[0]++);
        test(ready==ok.fake && ok.creates==1 && ok.starts==1 && ok.request.method().equals("GET"),
                "only the received scoped factory handles the held request");
        test(ok.request.header("Proxy-Authorization")==null && "fake".equals(ok.request.header("Authorization")),
                "scoped source auth allowed; never borrow a provided proxy credential");
        ok.deliver(SOURCE,200,SAME);
        test(resolved[0].address().equals(SAME) && !resolved[0].crossedOrigin()
                && resolved[0].headers().containsKey("Authorization"),"same origin keeps source auth");

        var more=new ScopedCall();
        ProtectedStrmLoader.start(more,SOURCE,HEADERS,owner::get,x -> resolved[0]=x,() -> failures[0]++);
        more.deliver(SOURCE,200,OTHER);
        test(resolved[0].crossedOrigin() && resolved[0].headers().keySet().equals(java.util.Set.of("User-Agent")),
                "change of origin does not send arbitrary stored headers");
        test(more.creates==1 && more.starts==1,"the final media address was not fetched by the pointer loader");

        var canceled=new ScopedCall();
        ProtectedStrmLoader.start(canceled,SOURCE,HEADERS,owner::get,x -> {throw new AssertionError("stale success");},
                () -> {throw new AssertionError("stale error");});
        owner.set(false);
        canceled.deliver(SOURCE,200,SAME);
        test(canceled.creates==1 && canceled.starts==1,"late event ignored, no retry or another path");
        var notStarted=new ScopedCall();
        test(ProtectedStrmLoader.start(notStarted,SOURCE,HEADERS,owner::get,x -> {},() -> failures[0]++)==null
                && notStarted.creates==0,"retired before dispatch cannot create a call");
        owner.set(true);
        var retiredBeforeEnqueue=new ScopedCall();
        retiredBeforeEnqueue.beforeReturning=() -> owner.set(false);
        test(ProtectedStrmLoader.start(retiredBeforeEnqueue,SOURCE,HEADERS,owner::get,x -> {},() -> failures[0]++)==null
                && retiredBeforeEnqueue.starts==0 && retiredBeforeEnqueue.cancelled,"retired after creation cancels without enqueuing");

        owner.set(true);
        test(ProtectedStrmLoader.start(null,SOURCE,HEADERS,owner::get,x -> {},() -> failures[0]++)==null
                && failures[0]==1,"missing scoped transport cannot fall back");
        var denied=new ScopedCall();
        ProtectedStrmLoader.start(denied,SOURCE,HEADERS,owner::get,x -> {throw new AssertionError("invalid response");},() -> failures[0]++);
        denied.deliver(SOURCE,200,"http://127.0.0.1/private");
        test(denied.creates==1 && denied.starts==1 && failures[0]==2,"invalid pointer uses no ordinary or private request");
        System.out.println("PASS_593_PROTECTED_STRM_CALL_SCOPE "+checks+" SYNTHETIC NO_SOCKETS");
    }
}
