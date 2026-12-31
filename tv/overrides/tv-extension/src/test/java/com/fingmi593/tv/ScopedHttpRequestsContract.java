package com.fingmi593.tv;

import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.lang.reflect.Proxy;
import java.util.concurrent.atomic.AtomicBoolean;
import okhttp3.Interceptor;
import okhttp3.Protocol;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;

/** In-process HTTP message objects only: fake chain cannot perform a socket operation. */
public final class ScopedHttpRequestsContract {
    private static int count;
    private static void check(boolean yes,String label) {
        if (!yes) throw new AssertionError(label);
        count++;
    }
    private record Reply(int code,String location) {}
    private static class Chain {
        final Request initial;
        final Deque<Reply> replies=new ArrayDeque<>();
        final List<Request> observed=new ArrayList<>();
        Runnable onProceed=() -> {};
        Chain(Request initial,Reply... responses) { this.initial=initial; replies.addAll(List.of(responses)); }
        Interceptor.Chain interceptable() {
            return (Interceptor.Chain)Proxy.newProxyInstance(Interceptor.Chain.class.getClassLoader(),
                    new Class<?>[]{Interceptor.Chain.class}, (proxy, method, args) -> switch (method.getName()) {
                        case "request" -> initial;
                        case "proceed" -> proceed((Request)args[0]);
                        default -> throw new AssertionError("unexpected HTTP chain plumbing: "+method.getName());
                    });
        }
        Response proceed(Request request) {
            observed.add(request);
            Reply current=replies.removeFirst();
            onProceed.run();
            Response.Builder builder=new Response.Builder().request(request).protocol(Protocol.HTTP_1_1)
                    .code(current.code).message("synthetic").body(ResponseBody.create(new byte[0],null));
            if(current.location!=null)builder.header("Location",current.location);
            return builder.build();
        }

    }
    private static void rejected(ScopedHttpRequests scoped,Chain chain,int attempts,String expected) throws Exception {
        try { scoped.intercept(chain.interceptable()).close(); throw new AssertionError("not rejected"); }
        catch (IOException blocked) { check(blocked.getMessage().equals(expected) && chain.observed.size()==attempts,expected); }
    }
    public static void main(String[] ignored) throws Exception {
        AtomicBoolean open=new AtomicBoolean(true);
        ScopedHttpRequests scoped=new ScopedHttpRequests(open::get);
        Request original=new Request.Builder().url("https://media.cdn-example.org/start")
                .header("Authorization","synthetic-auth").header("Cookie","synthetic-cookie")
                .header("Referer","https://media.cdn-example.org/").header("Range","bytes=1-")
                .header("X-Media-Token","synthetic-secret").addHeader("x-media-token","second-secret")
                .header("User-Agent","synthetic-agent").header("Accept","video/*")
                .header("Accept-Language","zh-TW").header("Accept-Encoding","identity").build();
        Chain local=new Chain(original,new Reply(302,"http://127.0.0.1/private"));
        rejected(scoped,local,1,"PLAYBACK_SCOPE_REDIRECT_REQUIRES_ROUTE");
        Chain down=new Chain(original,new Reply(307,"http://media.cdn-example.org/down"));
        rejected(scoped,down,1,"PLAYBACK_SCOPE_REDIRECT_REQUIRES_ROUTE");
        Chain privateStart=new Chain(original.newBuilder().url("https://media.local/").build());
        rejected(scoped,privateStart,0,"PLAYBACK_SCOPE_LOCAL_TARGET");
        Chain downgradeTrim=new Chain(original,new Reply(302,"https://secret@other.cdn-example.org/trim"));
        rejected(scoped,downgradeTrim,1,"PLAYBACK_SCOPE_REDIRECT_REQUIRES_ROUTE");
        Chain compatible=new Chain(original,new Reply(301,"/second"),new Reply(308,"https://other.cdn-example.org/third"),new Reply(206,null));
        try (Response result=scoped.intercept(compatible.interceptable())) {
            check(result.code()==206 && compatible.observed.size()==3,"ordinary same-scope CDN redirects");
            check("synthetic-auth".equals(compatible.observed.get(1).header("Authorization")),"same-origin credentials preserved");
            check(compatible.observed.get(1).headers("X-Media-Token").size()==2,"same-origin custom credentials preserved");
            Request last=compatible.observed.get(2);
            check(last.header("Authorization")==null && last.header("Cookie")==null && last.header("Referer")==null
                    && "bytes=1-".equals(last.header("Range")),"cross-origin privacy plus playback range");
            check(last.headers("X-Media-Token").isEmpty(),"cross-origin custom credentials removed");
            check("synthetic-agent".equals(last.header("User-Agent")) && "video/*".equals(last.header("Accept"))
                    && "zh-TW".equals(last.header("Accept-Language")) && "identity".equals(last.header("Accept-Encoding")),
                    "cross-origin noncredential media negotiation preserved");
        }
        Chain retired=new Chain(original,new Reply(302,"/late"));
        retired.onProceed=() -> open.set(false);
        rejected(scoped,retired,1,"PLAYBACK_SCOPE_EXPIRED");
        open.set(true);
        Reply hop=new Reply(302,"/repeat");
        rejected(scoped,new Chain(original,hop,hop,hop,hop,hop,hop),6,"PLAYBACK_SCOPE_REDIRECT_REQUIRES_ROUTE");
        System.out.println("PASS_593_SCOPED_HTTP_CONTRACT "+count+" NO_SOCKETS");
    }
}
