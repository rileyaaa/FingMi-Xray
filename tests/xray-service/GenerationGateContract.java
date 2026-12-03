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
        XrayGenerationGate retained = new XrayGenerationGate();
        check(retained.begin(100) && retained.begin(110), "pending replacement");
        check(retained.beginStop(110, 111, 100), "queued replacement STOP");
        check(retained.beginStop(100, 112, 100) && retained.stopOwner(112) == 100,
                "retained physical owner original START token");
        check(!retained.begin(111), "older START reopened after retained owner STOP");
        XrayGenerationGate independent = new XrayGenerationGate();
        check(independent.begin(200) && independent.begin(210), "new pending START");
        check(independent.beginStop(200, 211, 200) && independent.isCurrent(210),
                "old physical owner STOP superseded pending START");
        check(!independent.begin(211) && independent.begin(212), "STOP high-water monotonicity");
        System.out.println("PASS_XRAY_GENERATION_OWNER_CONTRACT NO_BINDER_NO_NATIVE");
    }
}
