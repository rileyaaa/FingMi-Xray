// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission.OwnedImage;
import com.github.catvod.utils.Auth;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BiFunction;

import okhttp3.Call;

/** A dormant one-reader permit; the real player and runtime still have to be approved separately. */
final class TvOpticalInput implements AutoCloseable {
    private final OwnedImage image;
    private final MpvProgressiveInput input;
    private final AtomicBoolean claimed = new AtomicBoolean();
    private final AtomicBoolean closed = new AtomicBoolean();

    TvOpticalInput(OwnedImage image, Call.Factory installed,
                   BiFunction<Call.Factory, Auth.Context, Call.Factory> attachAuth) throws IOException {
        if (image == null || !image.transferTo(installed)) throw new IOException("Optical input is no longer available");
        this.image = image;
        input = MpvOwnerHttpInput.prepare(image.owner(), installed, image.request(), this::current, true, attachAuth);
    }

    TvUdfImage forUdf() throws IOException { return new TvUdfImage(take()); }
    TvDvdTitle forDvd() throws IOException { return new TvDvdTitle(take()); }
    TvBlurayTitle forBluray() throws IOException { return new TvBlurayTitle(take()); }

    private MpvProgressiveInput take() throws IOException {
        if (!current() || !claimed.compareAndSet(false, true) || !current()) {
            throw new IOException("Optical input is no longer available");
        }
        return input;
    }

    private boolean current() {
        return !closed.get() && image.current();
    }

    /** From any thread: revokes this permit only. Actual native release stays on its reader worker. */
    @Override public void close() {
        if (closed.compareAndSet(false, true)) input.cancel();
    }
}
