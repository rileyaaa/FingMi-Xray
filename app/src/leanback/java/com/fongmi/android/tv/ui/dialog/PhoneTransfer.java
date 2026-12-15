// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.ui.dialog;

import com.fingmi593.policy.PhoneDraft;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.UUID;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

import fi.iki.elonen.NanoHTTPD;

/** One TV-initiated form on a private interface, never part of the standing remote server.
 * HTTP is not confidential. The random QR ticket limits submissions; it is not phone identity. */
final class PhoneTransfer extends NanoHTTPD {
    private static final int MAX_BODY = 96 * 1024; // Two 4096-unit rules after UTF-8 and percent escaping.
    private final Inet4Address address;
    private final int prefix;
    private final PhoneDraft.Kind kind;
    private final PhoneDraft draft;
    private final LongSupplier clock;
    private final BooleanSupplier attached;
    private final Runnable received;
    private final String ticket = UUID.randomUUID().toString();
    private volatile boolean stopped;
    private final DefaultAsyncRunner clients = new DefaultAsyncRunner() {
        @Override public void exec(ClientHandler task) {
            if (stopped || getRunning().size() >= 4) task.close();
            else super.exec(task);
        }
    };

    PhoneTransfer(Inet4Address address, int prefix, PhoneDraft.Kind kind, PhoneDraft draft,
                  LongSupplier clock, BooleanSupplier attached, Runnable received) {
        super(address.getHostAddress(), 0);
        if (!usable(address, prefix)) throw new IllegalArgumentException("LOCAL_IPV4_REQUIRED");
        this.address = address;
        this.prefix = prefix;
        this.kind = kind;
        this.draft = draft;
        this.clock = clock;
        this.attached = attached;
        this.received = received;
        setAsyncRunner(clients);
        setTempFileManagerFactory(() -> new TempFileManager() {
            @Override public void clear() {}
            @Override public TempFile createTempFile(String hint) throws IOException { throw new IOException(); }
        });
    }

    static boolean usable(InetAddress ip, int prefix) {
        if (!(ip instanceof Inet4Address) || !ip.isSiteLocalAddress() || prefix > 30) return false;
        int first = ip.getAddress()[0] & 255;
        return prefix >= (first == 10 ? 8 : first == 172 ? 12 : 16);
    }

    String qr() { return "http://" + address.getHostAddress() + ":" + getListeningPort() + "/#" + ticket; }

    @Override public void stop() {
        stopped = true;
        super.stop();
    }

    private boolean sameLan(String peer) {
        if (peer == null || peer.length() > 15) return false;
        String[] octets = peer.split("\\.", -1);
        if (octets.length != 4) return false;
        int difference = 0;
        byte[] local = address.getAddress();
        for (int i = 0; i < 4; i++) {
            if (!octets[i].matches("[0-9]{1,3}")) return false;
            int value = Integer.parseInt(octets[i]);
            if (value > 255) return false;
            difference = (difference << 8) | ((local[i] & 255) ^ value);
        }
        return (difference >>> (32 - prefix)) == 0;
    }

    @Override protected ClientHandler createClientHandler(Socket socket, InputStream input) {
        // Keep Nano's HTTP parser, but accept only the selected subnet and avoid the
        // default per-connection reverse DNS lookup. No keep-alive or body spooling.
        return new ClientHandler(input, socket) {
            @Override public void run() {
                try {
                    InetAddress peer = socket.getInetAddress();
                    if (stopped || !address.equals(socket.getLocalAddress()) || !sameLan(peer.getHostAddress())) return;
                    InetAddress numeric = InetAddress.getByAddress(peer.getHostAddress(), peer.getAddress());
                    new HTTPSession(getTempFileManagerFactory().create(), input,
                            socket.getOutputStream(), numeric).execute();
                } catch (IOException | RuntimeException ignored) {
                    // Nano also signals the end of a single response with a SocketException.
                } finally {
                    close();
                    clients.closed(this);
                }
            }
        };
    }

    private boolean accepting() {
        long now = clock.getAsLong();
        return !stopped && draft.active(now) && !draft.pending(now) && attached.getAsBoolean();
    }

    @Override public Response serve(IHTTPSession session) {
        try {
            int port = getListeningPort();
            String host = address.getHostAddress() + ":" + port;
            var headers = session.getHeaders();
            if (port <= 0 || !"/".equals(session.getUri()) || session.getQueryParameterString() != null
                    || !host.equals(headers.get("host")) || !sameLan(session.getRemoteIpAddress()) || !accepting())
                return failure(Response.Status.GONE);
            if (session.getMethod() == Method.GET)
                return protect(newFixedLengthResponse(Response.Status.OK, "text/html; charset=utf-8",
                        PhonePage.render(kind, draft.remainingMs(clock.getAsLong()))));
            String supplied = headers.get("x-tv-draft");
            if (session.getMethod() != Method.POST || !("http://" + host).equals(headers.get("origin"))
                    || supplied == null || !MessageDigest.isEqual(ticket.getBytes(StandardCharsets.US_ASCII),
                    supplied.getBytes(StandardCharsets.US_ASCII))) return failure(Response.Status.FORBIDDEN);
            String type = headers.get("content-type");
            String size = headers.get("content-length");
            if (type == null || !type.matches("(?i)application/x-www-form-urlencoded(?:;\\s*charset=utf-8)?")
                    || headers.containsKey("transfer-encoding") || headers.containsKey("content-encoding")
                    || size == null || !size.matches("[0-9]{1,6}")) return failure(Response.Status.BAD_REQUEST);
            int length = Integer.parseInt(size);
            if (length < 1 || length > MAX_BODY) return failure(Response.Status.BAD_REQUEST);
            byte[] body = new byte[length];
            try {
                new DataInputStream(session.getInputStream()).readFully(body);
                if (!accepting() || !offer(body)) return failure(Response.Status.BAD_REQUEST);
            } finally {
                Arrays.fill(body, (byte) 0);
            }
            // Let Nano flush the receipt before the TV tears down this socket.
            return protect(new Response(Response.Status.OK, "text/plain; charset=utf-8", null, 0) {
                private boolean delivered;
                @Override public void close() throws IOException {
                    super.close();
                    if (!delivered) {
                        delivered = true;
                        received.run();
                    }
                }
            });
        } catch (IOException | RuntimeException invalid) {
            return failure(Response.Status.BAD_REQUEST);
        }
    }

    private boolean offer(byte[] body) throws IOException {
        String encoded = StandardCharsets.US_ASCII.newDecoder().decode(ByteBuffer.wrap(body)).toString();
        String[] pair = encoded.split("&", 3);
        if (kind == PhoneDraft.Kind.SHARE) {
            if (pair.length != 1 || !pair[0].startsWith("share=")) return false;
            String share = decode(pair[0].substring(6));
            return accepting() && draft.offerShare(clock.getAsLong(), share);
        }
        if (pair.length != 2 || !pair[0].startsWith("groups=") || !pair[1].startsWith("channels=")) return false;
        String groups = decode(pair[0].substring(7)), channels = decode(pair[1].substring(9));
        return accepting() && draft.offerRules(clock.getAsLong(), groups, channels);
    }

    // URLDecoder can silently substitute malformed UTF-8. Never accept a partial or lossy draft.
    private static String decode(String value) throws IOException {
        ByteBuffer bytes = ByteBuffer.allocate(value.length());
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c == '%') {
                if (i + 2 >= value.length()) throw new IOException();
                int hi = Character.digit(value.charAt(++i), 16), lo = Character.digit(value.charAt(++i), 16);
                if (hi < 0 || lo < 0) throw new IOException();
                bytes.put((byte) ((hi << 4) | lo));
            } else bytes.put((byte) (c == '+' ? ' ' : c));
        }
        return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes.array(), 0, bytes.position())).toString();
    }

    private static Response failure(Response.Status status) {
        return protect(newFixedLengthResponse(status, MIME_PLAINTEXT, "Not received"));
    }

    private static Response protect(Response response) {
        response.closeConnection(true);
        response.addHeader("Cache-Control", "no-store, max-age=0");
        response.addHeader("Referrer-Policy", "same-origin");
        response.addHeader("X-Content-Type-Options", "nosniff");
        response.addHeader("Content-Security-Policy", "default-src 'none'; base-uri 'none'; form-action 'none'; "
                + "frame-ancestors 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'");
        return response;
    }
}
