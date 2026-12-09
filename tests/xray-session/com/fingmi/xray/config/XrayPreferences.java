package com.fingmi.xray.config;
import android.content.Context;
import com.fingmi.xray.test.Trace;
/** Test-only configured input; production persistence is outside these lifecycle tests. */
public final class XrayPreferences {
    public static boolean throwShareLinkLinkage;
    public static boolean throwClearAfterRemoval;
    public static boolean damaged;
    public static boolean rejectSave;
    public static boolean liveBuiltin;
    public static String liveGroups = "", liveChannels = "";
    public static boolean configured = true;
    public static boolean udpEnabled;
    public static boolean tlsFragmentEnabled;
    public static final String PREFS = "xray_secure";
    private final Context context;
    public XrayPreferences(Context context) { this.context=context; }
    private boolean pending() { return !new XraySecureState(context).pending().isEmpty(); }
    public enum State { ABSENT, VALID, DAMAGED }
    public static final class Snapshot {
        public State state() { return damaged ? State.DAMAGED : configured ? State.VALID : State.ABSENT; }
        public String groups() { if (damaged) throw new IllegalStateException(); return liveGroups; }
        public String channels() { if (damaged) throw new IllegalStateException(); return liveChannels; }
        public boolean isLiveAutoBuiltinEnabled() { if (damaged) throw new IllegalStateException(); return liveBuiltin; }
        private final String link;
        private final boolean udp, tls;
        Snapshot(String link, boolean udp, boolean tls) { this.link=link; this.udp=udp; this.tls=tls; }
        public String shareLink() { return link; }
        public boolean udp() { return udp; }
        public boolean tlsFragment() { return tls; }
    }
    public Snapshot snapshot() { return new Snapshot(getShareLink(), udpEnabled, tlsFragmentEnabled); }
    public boolean isConfigured() { return configured || pending(); }
    public String getShareLink() {
        new XraySecureState(context).readyEpoch();
        if (throwShareLinkLinkage) throw new NoClassDefFoundError("synthetic preference linkage");
        return "trojan://synthetic@example.invalid:443";
    }
    public boolean isUdpEnabled() { return udpEnabled; }
    public boolean isTlsFragmentEnabled() { return tlsFragmentEnabled; }
    public String getLiveAutoGroups() { return ""; }
    public String getLiveAutoChannels() { return ""; }
    public void save(String link, boolean udp, boolean tlsFragment, String groups, String channels, boolean builtin) {
        save(link, udp, tlsFragment);
        liveGroups=groups; liveChannels=channels; liveBuiltin=builtin;
    }
    public void save(String link, boolean udp) { save(link, udp, false); }
    public void save(String link, boolean udp, boolean tlsFragment) {
        new XraySecureState(context).readyEpoch();
        if (rejectSave) throw new IllegalStateException("fixture failed commit");
        damaged = false;
        udpEnabled = udp;
        tlsFragmentEnabled = tlsFragment;
        configured = true;
        Trace.add("preferences:save");
    }
    public void clear() {
        Trace.add("preferences:clear");
        damaged = false;
        configured = false;
        liveBuiltin=false; liveGroups=""; liveChannels="";
        udpEnabled = false;
        tlsFragmentEnabled = false;
        if (throwClearAfterRemoval) throw new IllegalStateException("synthetic key deletion failure");
    }
}
