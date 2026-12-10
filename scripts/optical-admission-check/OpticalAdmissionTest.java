// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.net.Uri;
import android.os.Bundle;

import androidx.media3.common.MediaItem;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;

import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission.Decision;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

import okhttp3.Call;
import okhttp3.Request;

public final class OpticalAdmissionTest {
    private static final Uri DISC = Uri.parse("https://fixture.example.org/library/movIe.ISO?download=1");
    private static final Uri VIDEO = Uri.parse("https://fixture.example.org/library/plain.mp4");
    private static final long EXTENT = 300L * 2048;
    private static final Map<String, String> HEADERS = Map.of("X-Fixture-Input", "deliberately synthetic");
    private static final Auth.Context AUTH = Auth.Context.NONE;

    public static void main(String[] args) throws Exception {
        System.load(args[0]); // Host Android property adapter only; no optical/native runtime here.
        AtomicInteger calls = new AtomicInteger();
        Call.Factory owner = request -> unexpectedCall(calls, request);
        Call.Factory different = request -> unexpectedCall(calls, request);
        var tag = new PlaybackNetworkScope(AUTH, owner);
        decisions(tag, different);
        legacyDoesNotOpen();
        bindImage(tag, different);
        permit(tag, different);
        check(calls.get() == 0, "no HTTP, cache or native reader input opened during source admission");
        System.out.println("OPTICAL_ADMISSION_PASS real Media3 tags, image extent, no legacy scoped data access, three one-shot worker permits");
    }

    private static void decisions(PlaybackNetworkScope tag, Call.Factory different) {
        MediaItem ordinary = media(VIDEO, VIDEO, "video/mp4", tag, HEADERS);
        check(OpticalPlaybackAdmission.decide(ordinary, tag.calls(), AUTH, false) == Decision.OWNED_MEDIA,
                "ordinary genuine scoped video remains supported");
        check(OpticalPlaybackAdmission.decide(ordinary, null, AUTH, false) == Decision.REJECT &&
                OpticalPlaybackAdmission.decide(ordinary, different, AUTH, false) == Decision.REJECT &&
                OpticalPlaybackAdmission.decide(ordinary, tag.calls(), null, false) == Decision.REJECT,
                "no silent scope/call/auth swap");
        var untagged = ordinary.buildUpon().setTag(null).build();
        check(OpticalPlaybackAdmission.decide(untagged, tag.calls(), AUTH, false) == Decision.REJECT,
                "lost tag cannot become legacy-direct");
        check(OpticalPlaybackAdmission.decide(ordinary, tag.calls(), AUTH, true) == Decision.REJECT,
                "native classifier's optical true cannot use old controller");
        check(OpticalPlaybackAdmission.decide(media(DISC, DISC, null, tag, HEADERS), tag.calls(), AUTH, false)
                == Decision.REJECT, "ISO suffix on path matches regardless of query or case");
        check(OpticalPlaybackAdmission.decide(media(VIDEO, DISC, null, tag, HEADERS), tag.calls(), AUTH, false)
                == Decision.REJECT, "decoration cannot obscure original ISO");
        var encoded = Uri.parse("https://fixture.example.org/library/title.%69%73%6f");
        check(OpticalPlaybackAdmission.optical(media(encoded, encoded, null, tag, HEADERS), false), "encoded extension detected");
        check(OpticalPlaybackAdmission.optical(media(VIDEO, VIDEO, "Application/X-Cd-Image; x=1", tag, HEADERS), false),
                "explicit optical MIME recognized");
        var query = Uri.parse("https://fixture.example.org/library/plain.mp4?filename=not-an-image.iso");
        check(!OpticalPlaybackAdmission.optical(media(query, query, null, tag, HEADERS), false), "query isn't the filename");
        var local = Uri.parse("file:///local/demo.iso");
        check(OpticalPlaybackAdmission.decide(media(local, local, null, null, Map.of()), null, null, true)
                == Decision.LEGACY_DIRECT, "existing direct/local ISO route unchanged");
    }

    private static void legacyDoesNotOpen() throws IOException {
        AtomicInteger direct = new AtomicInteger();
        var input = new DataSpec.Builder().setUri(DISC).setLength(EXTENT).build();
        for (var d : new Decision[]{Decision.OWNED_MEDIA, Decision.REJECT}) {
            DataSource closed = OpticalPlaybackAdmission.legacyInput(d, () -> {
                direct.incrementAndGet();
                throw new AssertionError("legacy cache factory constructed for scoped disc input");
            }).createDataSource();
            reject(() -> closed.open(input));
            reject(() -> closed.read(new byte[8], 0, 8));
            check(closed.getUri() == null && closed.getResponseHeaders().isEmpty(), "no URI or response from legacy scope denial");
            closed.close();
        }
        DataSource playable = OpticalPlaybackAdmission.legacyInput(Decision.LEGACY_DIRECT, () -> {
            direct.incrementAndGet();
            return () -> new ByteArrayDataSource(new byte[]{11, 32, 59});
        }).createDataSource();
        byte[] bytes = new byte[3];
        try {
            check(playable.open(new DataSpec.Builder().setUri("memory://legacy-local-image").setLength(3).build()) == 3 &&
                    playable.read(bytes, 0, 3) == 3 && bytes[2] == 59 && direct.get() == 1,
                    "legacy branch still gets the real direct source it supplied");
        } finally {
            playable.close();
        }
    }

    private static void bindImage(PlaybackNetworkScope tag, Call.Factory different) throws IOException {
        var live = new AtomicBoolean(true);
        MediaItem item = media(DISC, DISC, null, tag, HEADERS);
        DataSpec image = specification(DISC, HEADERS);
        var permit = OpticalPlaybackAdmission.bindImage(item, tag.calls(), AUTH, image, live::get, true);
        check(permit.request() != image && permit.request().httpRequestHeaders.equals(HEADERS) &&
              permit.owner() == tag && permit.current(), "bound original snapshot with exact native extent");
        item.requestMetadata.extras.putString("X-Fixture-Input", "mutated-after-capture");
        check(permit.request().httpRequestHeaders.equals(HEADERS), "caption/controller mutation can't replace admitted headers");
        MediaItem clean = media(DISC, DISC, null, tag, HEADERS);
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, different, AUTH, image, live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), null, image, live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, image.buildUpon().setLength(-1).build(), live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, image.buildUpon().setPosition(2048).build(), live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, image.buildUpon().setUriPositionOffset(2048).build(), live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, image.buildUpon().setFlags(DataSpec.FLAG_ALLOW_GZIP).build(), live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, image.buildUpon().setKey("other-cache-key").build(), live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, image.buildUpon().setCustomData("another-token").build(), live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, specification(VIDEO, HEADERS), live::get, true));
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, specification(DISC, Map.of()), live::get, true));
        MediaItem decorated = media(DISC.buildUpon().fragment("legacy-edition-3").build(), DISC, null, tag, HEADERS);
        reject(() -> OpticalPlaybackAdmission.bindImage(decorated, tag.calls(), AUTH, image, live::get, true));
        var duplicate = Map.of("X-Wrapper", "first", "x-wrapper", "changed");
        reject(() -> OpticalPlaybackAdmission.bindImage(media(DISC, DISC, null, tag, duplicate), tag.calls(), AUTH,
                specification(DISC, duplicate), live::get, true));
        live.set(false);
        check(!permit.current(), "source lifetime remains the captured source's lifetime");
        reject(() -> OpticalPlaybackAdmission.bindImage(clean, tag.calls(), AUTH, image, live::get, true));
    }

    private static void permit(PlaybackNetworkScope tag, Call.Factory different) throws Exception {
        AtomicBoolean current = new AtomicBoolean(true);
        var admitted = imagePermit(tag, current);
        AtomicInteger auth = new AtomicInteger();
        var witness = (java.util.function.BiFunction<Call.Factory, Auth.Context, Call.Factory>) (call, ctx) -> {
            check(call == tag.calls() && ctx == AUTH, "the actual App http bearer captures the same call and auth");
            auth.incrementAndGet();
            return call;
        };
        reject(() -> new TvOpticalInput(admitted, different, witness));
        try (var a = new TvOpticalInput(admitted, tag.calls(), witness);
             var dvd = a.forDvd()) {
            reject(() -> new TvOpticalInput(admitted, tag.calls(), witness));
            reject(a::forBluray);
            reject(a::forUdf);
            // Construction alone is a statement about the typed lease, not about Linux/Android playback.
            check(dvd != null, "real dormant DVD class");
        }
        try (var a = new TvOpticalInput(imagePermit(tag, current), tag.calls(), witness);
             var blu = a.forBluray()) {
            reject(a::forDvd);
            reject(a::forUdf);
            check(blu != null, "real dormant Blu-ray class");
        }
        try (var a = new TvOpticalInput(imagePermit(tag, current), tag.calls(), witness);
             var udf = a.forUdf()) {
            reject(a::forDvd);
            check(udf != null, "real dormant UDF class");
        }
        var revoked = new TvOpticalInput(imagePermit(tag, current), tag.calls(), witness);
        revoked.close();
        reject(revoked::forDvd);
        try (var pending = new TvOpticalInput(imagePermit(tag, current), tag.calls(), witness)) {
            current.set(false);
            reject(pending::forBluray);
        }
        check(auth.get() == 5, "mismatched session isn't authenticated or attached");
    }

    private static OpticalPlaybackAdmission.OwnedImage imagePermit(PlaybackNetworkScope tag,
                                                                   AtomicBoolean current) throws IOException {
        return OpticalPlaybackAdmission.bindImage(media(DISC, DISC, null, tag, HEADERS), tag.calls(), AUTH,
                specification(DISC, HEADERS), current::get, true);
    }

    private static MediaItem media(Uri uri, Uri original, String mime, Object tag, Map<String,String> headers) {
        Bundle extras = new Bundle();
        headers.forEach(extras::putString);
        return new MediaItem.Builder().setUri(uri).setTag(tag).setMimeType(mime).setMediaId("synthetic-owner")
                .setRequestMetadata(new MediaItem.RequestMetadata.Builder().setMediaUri(original).setExtras(extras).build()).build();
    }

    private static DataSpec specification(Uri uri, Map<String, String> headers) {
        return new DataSpec.Builder().setUri(uri).setLength(EXTENT).setHttpRequestHeaders(headers).build();
    }

    private static Call unexpectedCall(AtomicInteger calls, Request ignored) {
        calls.incrementAndGet();
        throw new AssertionError("admission opened an HTTP call");
    }

    @FunctionalInterface private interface Checked { void run() throws IOException; }
    private static void reject(Checked action) throws IOException {
        try { action.run(); }
        catch (IOException expected) { return; }
        throw new AssertionError("unapproved legacy optical/extent read was admitted");
    }
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }
}
