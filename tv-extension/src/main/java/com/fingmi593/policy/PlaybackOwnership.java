package com.fingmi593.policy;

/** A single generation for media, resolver, metadata and preload, isolated from app networking. */
public final class PlaybackOwnership {
    public enum Route { DIRECT, XRAY }
    public record Ticket(long generation, Route route, boolean catchUp) {}
    private long generation;
    private Ticket owner;
    private boolean proxyReady;

    public synchronized Ticket begin(Route selected, boolean catchUp) {
        owner = new Ticket(++generation, selected, catchUp);
        proxyReady = false;
        return owner;
    }

    public synchronized void retire() {
        owner = null;
        proxyReady = false;
    }

    public synchronized boolean owns(Ticket ticket) { return ticket != null && ticket == owner; }

    public synchronized boolean acknowledgeProxy(Ticket ticket, boolean ready) {
        if (!owns(ticket) || ticket.route() != Route.XRAY) return false;
        proxyReady = ready;
        return true;
    }

    public synchronized boolean canDeliver(Ticket ticket, Route actual) {
        return owns(ticket) && actual == ticket.route() && (actual == Route.DIRECT || proxyReady);
    }
}
