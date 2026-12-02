package com.fingmi.xray.service;

public final class GenerationGateContract {
    static void check(boolean ok, String why) {
        if (!ok) throw new AssertionError(why);
    }
    public static void main(String[] args) throws Exception {
        XrayGenerationGate playback = new XrayGenerationGate();
        XrayGenerationGate settings = new XrayGenerationGate();
        check(playback.begin(10), "initial playback");
        check(settings.begin(11) && settings.cancel(11), "cancel settings");
        check(playback.isCurrent(10), "settings cancelled playback");
        check(!settings.runIfCurrent(11, () -> { throw new AssertionError("cancelled trust commit"); }),
                "cancelled operation retained trust ownership");
        check(settings.begin(12) && settings.isCurrent(12), "settings cancel poisoned future operations");
        check(playback.begin(20), "replacement START");
        check(!playback.beginStop(10, 30) && playback.isCurrent(20), "stale owner STOP advanced generation");
        check(!playback.cancel(10), "stale cancel retired replacement");
        check(playback.beginStop(20, 31) && playback.isCurrent(31), "current owner STOP rejected");
        check(playback.cancel(31) && !playback.isCurrent(31), "current STOP cancellation failed");
        check(playback.begin(32), "nonterminal gate cancellation poisoned future START");
        check(!playback.begin(30), "older START admitted");
        playback.invalidateAll();
        check(!playback.begin(33) && !playback.isCurrent(32), "terminal gate reopened");
        System.out.println("PASS_XRAY_GENERATION_OWNER_CONTRACT NO_BINDER_NO_NATIVE");
    }
}
