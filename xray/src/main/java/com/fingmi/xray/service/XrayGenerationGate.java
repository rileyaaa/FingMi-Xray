package com.fingmi.xray.service;

/** Monotonic admission and cancellation are separate from permanent shutdown. */
final class XrayGenerationGate {

    interface ThrowingAction {
        void run() throws Exception;
    }

    private long current = Long.MIN_VALUE;
    private boolean cancelled;
    private boolean closed;

    synchronized boolean begin(long operationId) {
        if (closed || operationId <= current) return false;
        current = operationId;
        cancelled = false;
        return true;
    }

    /** STOP can retire only the START that its controller actually owns. */
    synchronized boolean beginStop(long ownerId, long operationId) {
        return isCurrent(ownerId) && begin(operationId);
    }

    synchronized boolean isCurrent(long operationId) {
        return !closed && !cancelled && current != Long.MIN_VALUE && current == operationId;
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
