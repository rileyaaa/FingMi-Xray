package com.fingmi593.tv;

import java.io.IOException;
import java.io.InterruptedIOException;

/**
 * A single demux lease may be cancelled from the MPV player thread while an
 * App source is opening or reading. Never close a DataSource off its own thread,
 * and never interrupt a later operation running on the same callback thread.
 */
final class MpvReadWindow {
    private Thread reader;
    private boolean cancelled;
    private boolean interrupted;

    synchronized void abort() {
        if (cancelled) return;
        cancelled = true;
        if (reader != null && !reader.isInterrupted()) {
            try {
                reader.interrupt();
                interrupted = true;
            } catch (SecurityException denied) {
                // The owner check still rejects the result when the call unwinds.
            }
        }
    }

    interface Job { long perform() throws IOException; }

    long run(Job operation) throws IOException {
        synchronized (this) {
            if (cancelled || Thread.currentThread().isInterrupted())
                throw new InterruptedIOException("Media input retired");
            if (reader != null) throw new IOException("Media input already in use");
            reader = Thread.currentThread();
        }
        try {
            return operation.perform();
        } finally {
            synchronized (this) {
                reader = null;
                if (interrupted) {
                    Thread.interrupted();
                    interrupted = false;
                }
            }
        }
    }
}
