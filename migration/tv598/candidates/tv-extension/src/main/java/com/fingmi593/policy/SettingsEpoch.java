package com.fingmi593.policy;

/** The result can commit only for the exact active editor and operation, not equal text. */
public final class SettingsEpoch {
    private Editor editor;
    private Operation open;
    private long serial;
    private Runnable cancelMeasurement;

    public static final class Editor {
        private Editor() {}
    }
    public static final class Operation {
        private final Editor owner;
        private final long sequence;
        private boolean consumed;
        private Operation(Editor owner, long sequence) { this.owner=owner;this.sequence=sequence; }
        public long sequence() { return sequence; }
    }
    @FunctionalInterface public interface Mutation { void apply() throws Exception; }

    public synchronized Editor openEditor() {
        cancelMeasurement(editor);
        open = null;
        return editor = new Editor();
    }

    public synchronized Operation begin(Editor existing) {
        if (existing == null || existing != editor) return null;
        cancelMeasurement(existing);
        return open = new Operation(existing, ++serial);
    }

    /** The callback only revokes a transient test. It must not wait for the worker. */
    public synchronized Operation measure(Editor existing, Runnable cancel) {
        Operation op = begin(existing);
        if (op != null) cancelMeasurement = cancel;
        return op;
    }

    public synchronized void finishMeasurement(Operation op) {
        if (current(op)) cancelMeasurement = null;
    }

    public synchronized void cancelMeasurement(Editor existing) {
        if (editor != existing || cancelMeasurement == null) return;
        Runnable cancel = cancelMeasurement;
        cancelMeasurement = null;
        cancel.run();
    }

    public synchronized void close(Editor existing) {
        if (existing != editor) return;
        cancelMeasurement(existing);
        editor = null;
        open = null;
    }

    public synchronized boolean current(Operation attempt) {
        return attempt != null && attempt == open && attempt.owner == editor;
    }

    public synchronized boolean commit(Operation attempt, Mutation mutation) throws Exception {
        if (!current(attempt) || attempt.consumed) return false;
        attempt.consumed = true; // a duplicate successful receipt cannot perform the mutation twice
        mutation.apply();
        return true;
    }
}
