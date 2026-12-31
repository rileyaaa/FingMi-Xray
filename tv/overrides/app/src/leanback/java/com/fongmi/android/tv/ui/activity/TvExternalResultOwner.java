package com.fongmi.android.tv.ui.activity;

import java.util.UUID;

/** One normal TV external-player chooser/result at a time. No intent data is retained. */
final class TvExternalResultOwner {

    record Request(String documentId, boolean restored) {}
    record Return(Request request, boolean next, long position) {}

    // The framework may still return the fixed request code after ownership
    // changes. Drain it before allowing a new chooser, even for the same UUID.
    private static final String RETIRED = "retired";
    private boolean draining;
    private Request outstanding;
    private Request accepted;
    private Return pending;
    private boolean completionPosted;
    private boolean savedForRecreation;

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
        return draining || outstanding != null;
    }

    void start(String documentId) {
        if (awaiting() || !validDocument(documentId)) return;
        retireDelivery();
        outstanding = new Request(documentId, false);
    }

    String saveDocument() {
        if (draining) return RETIRED;
        return outstanding == null ? null : outstanding.documentId();
    }

    void restoreDocument(String documentId) {
        if (awaiting() || accepted != null || pending != null) return;
        if (RETIRED.equals(documentId)) {
            draining = true;
        } else if (validDocument(documentId)) {
            retireDelivery();
            outstanding = new Request(documentId, true);
        }
    }

    void markPostedCompletion(Request request) {
        if (request != null && accepted == request) completionPosted = true;
    }

    String savePending(boolean bound, java.util.function.Predicate<String> ownsDocument) {
        // The shared parser posts completion. Record the already validated
        // action even if the main queue has not delivered that callback yet.
        Return value = pending;
        if (value == null && completionPosted && accepted != null) value = new Return(accepted, true, -1);
        if (value == null) return null;
        Request request = value.request();
        if (bound ? !ownsDocument.test(request.documentId()) : !request.restored()) return null;
        // The old instance can deliver again only if it resumes without recreation.
        savedForRecreation = true;
        return request.documentId() + ":" + (value.next() ? "next" : value.position());
    }

    void resumeDelivery() {
        savedForRecreation = false;
    }

    void restorePending(String state) {
        if (state == null || awaiting() || accepted != null || pending != null
                || state.length() < 38 || state.length() > 56 || state.charAt(36) != ':') return;
        String document = state.substring(0, 36);
        if (!validDocument(document)) return;
        String action = state.substring(37);
        boolean next = "next".equals(action);
        long position = -1;
        if (!next) {
            try {
                position = Long.parseLong(action);
            } catch (NumberFormatException invalid) {
                return;
            }
            if (position < 0 || !Long.toString(position).equals(action)) return;
        }
        pending = new Return(new Request(document, true), next, position);
    }

    Request consume(boolean ok) {
        if (!awaiting()) return null;
        draining = false;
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
        if (pending == null || savedForRecreation) return null;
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
        if (outstanding != null) {
            outstanding = null;
            draining = true;
        }
        accepted = null;
        completionPosted = false;
        pending = null;
        savedForRecreation = false;
    }
}
