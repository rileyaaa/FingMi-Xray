package com.fingmi593.policy;

/** The result can commit only for the exact active editor and operation, not equal text. */
public final class SettingsEpoch {
    private Editor editor;
    private Operation open;
    private long serial;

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
        open = null;
        return editor = new Editor();
    }

    public synchronized Operation begin(Editor existing) {
        if (existing == null || existing != editor) return null;
        return open = new Operation(existing, ++serial);
    }

    public synchronized void close(Editor existing) {
        if (existing != editor) return;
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
