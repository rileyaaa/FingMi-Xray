// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.ui.dialog;

import com.fingmi593.policy.PhoneDraft;
import com.fingmi593.policy.SettingsEpoch;

import fi.iki.elonen.NanoHTTPD;
import fi.iki.elonen.NanoHTTPD.IHTTPSession;
import fi.iki.elonen.NanoHTTPD.Method;
import fi.iki.elonen.NanoHTTPD.Response;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketAddress;
import java.net.SocketException;
import java.net.URI;
import java.net.URLEncoder;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.StringJoiner;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

import static java.nio.charset.StandardCharsets.UTF_8;

/** In-memory contract tests. No real listener, device, network, session or credential. */
public final class PhoneTransferWitness {
    private PhoneTransferWitness() {}

    static final int PORT = 49180;
    static final String OLD = "vless://00000000-0000-4000-8000-000000000037@profile.invalid:443";
    static final String NEW = OLD.replace("profile.invalid", "phone-draft.invalid")+"#合成+範例 & 測試";
    static final String GROUP = "PhoneGroup，範例甲, 乙*\r\n丙";
    static final String CHANNEL = "PhoneChannel，甲 + 乙 & 丙*";
    static int checks;
    static void ok(boolean b, String why) { if (!b) throw new AssertionError(why+" (#"+checks+")"); checks++; }
    // Only the Nano lifecycle is real. Never call bind/accept on a physical interface.
    static final class OfflineSocket extends ServerSocket {
        final CountDownLatch closed = new CountDownLatch(1);
        boolean simulated;
        OfflineSocket() throws IOException { super(); }
        @Override public synchronized void bind(SocketAddress unused) {simulated = true;}
        @Override public synchronized void bind(SocketAddress unused, int backlog) {simulated = true;}
        @Override public void setReuseAddress(boolean ignored) {}
        @Override public boolean isBound() {return simulated;}
        @Override public int getLocalPort() {return simulated?PORT:-1;}
        @Override public boolean isClosed() {return closed.getCount()==0;}
        @Override public void close() {closed.countDown();}
        @Override public Socket accept() throws IOException {
            try{if (!closed.await(15, TimeUnit.SECONDS)) throw new AssertionError("listener outlived test");}
            catch(InterruptedException e) {Thread.currentThread().interrupt();}
            throw new SocketException("test listener closed");
        }
    }
    static final class Input implements IHTTPSession {
        final Method method;
        final Map<String, String> headers = new HashMap<>();
        final InputStream data;
        final String addr;
        Input(URI qr, String remote, String proof, Map<String, String> body) {
            this.addr = remote;
            method = body==null?Method.GET:Method.POST;
            headers.put("host", qr.getAuthority());
            var form = new StringJoiner("&");
            if (body!=null) {
                headers.put("origin", qr.getScheme()+"://"+qr.getAuthority());
                headers.put("content-type", "application/x-www-form-urlencoded;charset=UTF-8");
                if (proof!=null)headers.put("x-tv-draft", proof);
                for (String k:List.of("share", "groups", "channels"))if (body.containsKey(k))form.add(k+"="+URLEncoder.encode(body.get(k), UTF_8));
            }
            var bytes = form.toString().getBytes(UTF_8);
            if (body!=null)headers.put("content-length", String.valueOf(bytes.length));
            data = new ByteArrayInputStream(bytes);
        }
        public String getRemoteIpAddress() {return addr;}
        public String getRemoteHostName() {throw new AssertionError("DNS not permitted");}
        public String getUri() {return "/";}
        public String getQueryParameterString() {return null;}
        public Map<String, String> getHeaders() {return headers;}
        public InputStream getInputStream() {return data;}
        public Method getMethod() {return method;}
        @SuppressWarnings("deprecation")
        public Map<String, String> getParms() {return Map.of();}
        public Map<String, List<String>> getParameters() {return Map.of();}
        public void parseBody(Map<String, String> files) {throw new AssertionError("no spill");}
        public NanoHTTPD.CookieHandler getCookies() {throw new AssertionError("no cookie");}
        public void execute() {throw new AssertionError("no request");}
    }
    static final class Target implements AutoCloseable {
        final SettingsEpoch epoch = new SettingsEpoch();
        final SettingsEpoch.Editor owner = epoch.openEditor();
        final AtomicLong now = new AtomicLong(71);
        final AtomicInteger notices = new AtomicInteger();
        final AtomicBoolean attached = new AtomicBoolean(true);
        final PhoneDraft draft;
        final PhoneTransfer transfer;
        final PhoneDraft.Kind mode;
        final URI qr;
        final String phone = "192.168.98.52";
        Target(PhoneDraft.Kind mode) throws Exception {
            this.mode = mode;
            draft = new PhoneDraft(epoch, owner, mode, now.get());
            var address = (Inet4Address) InetAddress.getByAddress(new byte[]{(byte)192, (byte)168, 98, 21});
            transfer = new PhoneTransfer(address, 24, mode, draft, now::get, attached::get, notices::incrementAndGet);
            transfer.setServerSocketFactory(OfflineSocket::new);
            transfer.start(5000, true);
            qr = URI.create(transfer.qr());
            ok(transfer.getListeningPort()==PORT && qr.getPort()==PORT, "port");
            ok(qr.getScheme().equals("http")&&qr.getPath().equals("/")&&qr.getQuery()==null&&qr.getUserInfo()==null, "QR location");
            ok(qr.getHost().equals(address.getHostAddress()) && qr.getFragment()!=null && !qr.getFragment().isBlank(), "QR host");
        }
        Map<String, String> form() {return mode==PhoneDraft.Kind.SHARE?Map.of("share", NEW):Map.of("groups", GROUP, "channels", CHANNEL);}
        Response response(String from, String proof, Map<String, String> form) {
            return transfer.serve(new Input(qr, from, proof, form));
        }
        void consume(Response r, boolean success, boolean page) throws Exception {
            int status = r.getStatus().getRequestStatus();
            ok(success?status==200:status>=400&&status<500, "status "+status+" success = "+success);
            var data = r.getData();
            var msg = data==null?"":new String(data.readAllBytes(), UTF_8);
            var receipt = msg+" "+r.getHeader("location");
            for (var marker : List.of(qr.getFragment(), NEW, "phone-draft.invalid", "PhoneGroup", "PhoneChannel", "合成+範例"))
                ok(!receipt.contains(marker), "response echoed input");
            ok(r.isCloseConnection(), "one reply per connection");
            ok(r.getHeader("cache-control")!=null && r.getHeader("cache-control").contains("no-store"), "cache");
            if (page) {
                ok(r.getMimeType().contains("text/html") && msg.contains("HTTP 未加密") && msg.contains("textarea"), "page");
            } else if (!success) ok(!msg.isBlank(), "no receipt");
            r.close();
            r.close(); // a second close must not dispatch the same draft a second time
        }
        void reject(String peer, String proof, Map<String, String> body) throws Exception {
            var before = notices.get();consume(response(peer, proof, body), false, false);
            ok(notices.get()==before, "unexpected notice");
        }
        public void close() {draft.cancel();transfer.stop();ok(!transfer.isAlive(), "still running");}
    }
    static void happy(PhoneDraft.Kind kind, Map<String, String> override, PhoneDraft.Review scope) throws Exception {
        try (var app = new Target(kind)) {
            app.consume(app.response(app.phone, null, null), true, true);
            ok(!app.draft.pending(app.now.get()), "page is not a submit");
            ok(app.notices.get()==0, "spurious notification");
            var fields = override==null?app.form():override;
            var result = app.response(app.phone, app.qr.getFragment(), fields);
            ok(app.notices.get()==0, "notified before receipt sent");
            app.consume(result, true, false);
            ok(app.notices.get()==1, "missing or duplicate notification");
            ok(app.draft.review(app.now.get())==scope, "scope");
            app.reject(app.phone, app.qr.getFragment(), fields);
            var s = new String[2];
            boolean accepted = kind==PhoneDraft.Kind.SHARE?
                    app.draft.confirmShare(app.now.get(), v->s[0] = v):
                    app.draft.confirmRules(app.now.get(), (g, c)->{s[0] = g;s[1] = c;});
            ok(accepted, "TV acceptance failed");
            if (kind==PhoneDraft.Kind.SHARE) ok(NEW.equals(s[0]), "changed share");
            else ok(fields.get("groups").equals(s[0])&&fields.get("channels").equals(s[1]), "changed rules");
            ok(app.draft.review(app.now.get())==PhoneDraft.Review.NONE, "not consumed");
            app.reject(app.phone, app.qr.getFragment(), fields);
        }
    }
    // Simulated receiver metadata only. No HTTP request is constructed or transmitted.
    static void neverDispatch(PhoneDraft.Kind kind) throws Exception {
        for (var event:List.of("no-approval", "expired", "network", "closed", "cancel", "replaced", "different-lan", "missing", "invalid")) {
            try (var app = new Target(kind)) {
                var from = app.phone;var proof = app.qr.getFragment();var data = app.form();
                switch(event) {
                    case "no-approval" -> proof = null;
                    case "expired" -> app.now.addAndGet(PhoneDraft.TTL_MS);
                    case "network" -> app.attached.set(false);
                    case "closed" -> app.epoch.close(app.owner);
                    case "cancel" -> app.draft.cancel();
                    case "replaced" -> app.epoch.openEditor();
                    case "different-lan" -> from = "192.168.99.52";
                    case "missing" -> data = kind==PhoneDraft.Kind.SHARE?Map.of():Map.of("groups", GROUP);
                    case "invalid" -> data = kind==PhoneDraft.Kind.SHARE?Map.of("share", "not-a-share"):Map.of("channels", "x".repeat(4097), "groups", GROUP);
                }
                app.reject(from, proof, data);ok(!app.draft.pending(app.now.get()), "rejected pending");
                ok(app.notices.get()==0, "rejected notification");
            }
        }
    }
    static void cancelled(PhoneDraft.Kind kind) throws Exception {
        for (String reason:List.of("cancel", "replaced", "expired")) {
            try (var app = new Target(kind)) {
                app.consume(app.response(app.phone, app.qr.getFragment(), app.form()), true, false);
                ok(app.draft.pending(app.now.get()), "no pending");
                switch(reason) {
                    case "cancel" -> app.draft.cancel();
                    case "replaced" -> app.epoch.openEditor();
                    case "expired" -> app.now.addAndGet(PhoneDraft.TTL_MS);
                }
                ok(!app.draft.pending(app.now.get()), "expired pending");
                ok(!app.draft.confirmShare(app.now.get(), v->{throw new AssertionError("late share");}), "TV late");
                ok(!app.draft.confirmRules(app.now.get(), (g, c)->{throw new AssertionError("late rules");}), "TV late");
            }
        }
    }
    public static void main(String[] args) throws Exception {
        var share = PhoneDraft.Kind.SHARE;
        var rules = PhoneDraft.Kind.RULES;
        happy(share, null, PhoneDraft.Review.SHARE);
        happy(rules, null, PhoneDraft.Review.RULES);
        happy(rules, Map.of("groups", "", "channels", CHANNEL), PhoneDraft.Review.CLEAR_GROUPS);
        happy(rules, Map.of("groups", GROUP, "channels", ""), PhoneDraft.Review.CLEAR_CHANNELS);
        happy(rules, Map.of("groups", "", "channels", ""), PhoneDraft.Review.CLEAR_BOTH);
        for (var kind:PhoneDraft.Kind.values()) {neverDispatch(kind);cancelled(kind);}
        System.out.println("TV_PHONE_TRANSFER_PASS checks = "+checks+" Nano real serve(), fake sockets and sessions, no listener or handset");
    }
}
