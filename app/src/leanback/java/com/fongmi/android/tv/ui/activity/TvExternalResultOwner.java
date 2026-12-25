package com.fongmi.android.tv.ui.activity;

import java.util.UUID;

/** One normal TV external-player chooser/result at a time. No intent data is retained. */
final class TvExternalResultOwner {

    record Request(String documentId, boolean restored) {}
    record Return(Request request, boolean next, long position) {}

    private Request outstanding;
    private Request accepted;
    private Return pending;

    static boolean validDocument(String documentId) {
        if (documentId == null || documentId.length() != 36) return false;
        try {
            return UUID.fromString(documentId).toString().equals(documentId);
        } catch (IllegalArgumentException ignored) {
            return false;
        }
    }

    // The existing external-player protocol uses an int position. Unknown
    // is not the same as an explicit request to rewind to zero.
    static Integer positionForCaller(long position) {
        return position < 0 ? null : (int) Math.min(Integer.MAX_VALUE, position);
    }

    boolean awaiting() {
        return outstanding != null;
    }

    void start(String documentId) {
        if (awaiting() || !validDocument(documentId)) return;
        retireDelivery();
        outstanding = new Request(documentId, false);
    }

    String saveDocument() {
        return outstanding == null ? null : outstanding.documentId();
    }

    void restoreDocument(String documentId) {
        if (!awaiting() && validDocument(documentId)) {
            retireDelivery();
            outstanding = new Request(documentId, true);
        }
    }

    Request consume(boolean ok) {
        Request request = outstanding;
        outstanding = null;
        retireDelivery();
        if (ok && request != null) accepted = request;
        return accepted;
    }

    boolean queue(Request request, boolean next, long position) {
        if (request == null || accepted != request || outstanding != null || pending != null
                || (!next && position < 0)) return false;
        pending = new Return(request, next, position);
        return true;
    }

    Return take(boolean current, boolean waitingForBinding, String documentId) {
        if (pending == null) return null;
        if (!current) {
            // Only the restored outstanding Activity result can wait for its
            // original ordinary playback service. A retired owner cannot.
            if (!waitingForBinding || !pending.request().restored()) retireDelivery();
            return null;
        }
        Return result = pending;
        retireDelivery();
        return result.request().documentId().equals(documentId) ? result : null;
    }

    void retireDelivery() {
        accepted = null;
        pending = null;
    }
}
