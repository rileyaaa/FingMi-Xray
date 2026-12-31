// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

// Host fixture only: keep the production ownership token package-private.
public final class LiveVisit {
    private LiveVisit() {}
    public static Object current(android.app.Activity activity) { return TvNetworkRecovery.liveVisit(activity); }
}
