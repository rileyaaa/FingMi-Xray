package com.fongmi.android.tv.playback.live;

import java.io.IOException;
import java.util.concurrent.CancellationException;

/** Tests the actual shared LiveApi gate; selector callbacks are synthetic and never perform network operations. */
public final class LiveSourceAdmissionContract {
    private static int checks, normal, held;

    private static void check(boolean condition,String name) {
        if (!condition) throw new AssertionError(name);
        checks++;
    }

    private static String ordinary() { normal++;return "resolved-direct"; }
    private static String deferred() { held++;return "retained-locator"; }

    private static void cancelled(LiveSourceAdmission.Ticket ticket) throws Exception {
        try {
            LiveSourceAdmission.resolve(ticket,true,LiveSourceAdmissionContract::ordinary,LiveSourceAdmissionContract::deferred);
            throw new AssertionError("retired ticket accepted");
        } catch (CancellationException ignored) { check(true,"retired admission fails before extraction"); }
    }

    public static void main(String[] args) throws Exception {
        var owner=new LiveSourceAdmission.Owner();
        var direct=owner.replace(false);
        check(LiveSourceAdmission.resolve(direct,true,LiveSourceAdmissionContract::ordinary,LiveSourceAdmissionContract::deferred)
                .equals("resolved-direct") && normal==1 && held==0,"unprotected STRM uses inherited extractor");
        var protectedSource=owner.replace(true);
        cancelled(direct);
        check(LiveSourceAdmission.resolve(protectedSource,true,LiveSourceAdmissionContract::ordinary,LiveSourceAdmissionContract::deferred)
                .equals("retained-locator") && normal==1 && held==1,"protected STRM never reaches original extractor");
        try {
            LiveSourceAdmission.resolve(protectedSource,true,LiveSourceAdmissionContract::ordinary,
                    () -> {throw new IOException("synthetic missing route");});
            throw new AssertionError("held error recovered directly");
        } catch(IOException expected) {check(normal==1,"held rejection never falls back direct");}
        try {
            LiveSourceAdmission.resolve(protectedSource,true,LiveSourceAdmissionContract::ordinary,() -> {
                owner.replace(true); // same semantic station, different request/owner lifetime
                return deferred();
            });
            throw new AssertionError("stale result delivered");
        } catch(CancellationException expected) {check(normal==1 && held==2,"retired in-flight pointer result not delivered");}
        cancelled(protectedSource);
        owner.retire();
        check(!protectedSource.isCurrent(),"replacement and closure retire exact token");
        check(LiveSourceAdmission.resolve(null,true,LiveSourceAdmissionContract::ordinary,LiveSourceAdmissionContract::deferred)
                .equals("resolved-direct") && normal==2,"ordinary uninstrumented host retains existing behavior");
        var activeNew=owner.replace(true);
        Thread.currentThread().interrupt();
        try {cancelled(activeNew);} finally {Thread.interrupted();}
        check(normal==2 && held==2,"interruption does not start either path");
        check(LiveSourceAdmission.isRemoteStrm("HTTPS","decoded.StrM ") &&
                LiveSourceAdmission.isRemoteStrm("http","candidate.strm"),"same shared HTTP pointer classification");
        check(!LiveSourceAdmission.isRemoteStrm("file","local.strm") &&
                !LiveSourceAdmission.isRemoteStrm("https","not-a-pointer.ts"),"local and ordinary media distinct");
        System.out.println("PASS_593_LIVE_ADMISSION "+checks+" ACTUAL SOURCE GATE, NO NETWORK");
    }
}
