package com.fingmi593.policy;

import java.util.Collections;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;

/** Comparable identity for the default network and its non-cosmetic DNS/route fields. */
public final class NetworkObservation<T> {
    public record Shape(Set<String> dns,Set<String> defaultRoutes,String label,boolean ipv4,boolean ipv6) {
        public Shape(Set<String> dns,Set<String> defaultRoutes,String label) {
            this(dns,defaultRoutes,label,false,false);
        }
        public Shape {
            dns=Collections.unmodifiableSet(new TreeSet<>(dns));
            defaultRoutes=Collections.unmodifiableSet(new TreeSet<>(defaultRoutes));
        }
    }
    private T network;
    private Shape lastKnown;

    public T network() { return network; }

    /** Read-only: a reuse check must not consume the upcoming network change. */
    public boolean matchesKnownShape(Shape sample) {
        return sample != null && sample.equals(lastKnown);
    }

    public boolean submit(T available,Shape shape) {
        boolean replacement=!Objects.equals(network,available);
        boolean changed=replacement || (lastKnown!=null && shape!=null && !lastKnown.equals(shape));
        network=available;
        // The platform may momentarily return no LinkProperties for the same Network.
        if (replacement || shape!=null) lastKnown=shape;
        return changed;
    }

    public static boolean isMeaningfulDefaultRoute(boolean isDefault,boolean hasLinkLocalGateway) {
        return isDefault && !hasLinkLocalGateway;
    }
}
