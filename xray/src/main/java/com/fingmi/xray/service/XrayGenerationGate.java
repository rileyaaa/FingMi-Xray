package com.fingmi.xray.service;

/** Monotonic admission and cancellation are separate from permanent shutdown. */
final class XrayGenerationGate {

    interface ThrowingAction {
        void run() throws Exception;
    }

    private long current = Long.MIN_VALUE;
    private long highest = Long.MIN_VALUE;
    private long stopOwner = Long.MIN_VALUE;
    private boolean currentIsStop;
    private boolean cancelled;
    private boolean closed;

    synchronized boolean begin(long operationId) {
        if (closed || operationId <= highest) return false;
        highest = current = operationId;
        currentIsStop = false;
        stopOwner = Long.MIN_VALUE;
        cancelled = false;
        return true;
    }

    /** STOP admission distinguishes the pending generation from the physical Core owner. */
    synchronized boolean beginStop(long ownerId, long operationId) {
        return beginStop(ownerId, operationId, Long.MIN_VALUE);
    }

    synchronized boolean beginStop(long ownerId, long operationId, long activeOwner) {
        if (closed || ownerId == Long.MIN_VALUE || operationId <= highest) return false;
        boolean ownsPending = !currentIsStop && isCurrent(ownerId);
        boolean ownsCore = activeOwner == ownerId;
        if (!ownsPending && !ownsCore) return false;
        highest = operationId;
        // An independent STOP of the old Core must not supersede a newer
        // pending START. A STOP of a queued START invalidates that START only.
        if (ownsPending || currentIsStop || cancelled) {
            current = operationId;
            currentIsStop = true;
            stopOwner = ownerId;
            cancelled = false;
        }
        return true;
    }

    synchronized long stopOwner(long operationId) {
        return currentIsStop && isCurrent(operationId) ? stopOwner : Long.MIN_VALUE;
    }

    synchronized boolean isCurrent(long operationId) {
        return !closed && !cancelled && current != Long.MIN_VALUE && current == operationId;
    }

    synchronized boolean canResetAfterLoss(long ownerId) {
        return !closed && (currentIsStop || cancelled || current == ownerId);
    }

    synchronized boolean cancel(long operationId) {
        if (!isCurrent(operationId)) return false;
        cancelled = true;
        return true;
    }

    synchronized void invalidateAll() {
        closed = true;
        cancelled = true;
    }

    synchronized boolean runIfCurrent(long operationId, ThrowingAction action)
            throws Exception {
        if (!isCurrent(operationId)) return false;
        action.run();
        return isCurrent(operationId);
    }
}
