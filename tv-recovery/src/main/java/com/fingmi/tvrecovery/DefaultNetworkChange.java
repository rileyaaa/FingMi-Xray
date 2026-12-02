package com.fingmi.tvrecovery;

import java.util.Objects;

/** First sample establishes a baseline; background changes are owned by the next wake. */
final class DefaultNetworkChange {
    private boolean initialized;
    private Object current;

    boolean observe(Object network, boolean foreground) {
        boolean changed = initialized && !Objects.equals(current, network);
        initialized = true;
        current = network;
        return changed && foreground;
    }
}
