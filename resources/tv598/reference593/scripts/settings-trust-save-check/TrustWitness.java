// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;
import java.util.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import static com.fingmi593.tv.EditorProjection.*;
public final class TrustWitness {
    static final String NORMAL="vless://00000000-0000-4000-8000-000000000001@profile.invalid:443?security=tls";
    static final String OTHER="vless://00000000-0000-4000-8000-000000000002@other.invalid:443?security=tls";
    static final String OLD="trojan://synthetic@legacy.invalid:443?allowInsecure=1";
    static final String OLD_LABEL=OLD+"#Edited label";
    static final String BAD_NATIVE="trojan://synthetic@legacy.invalid:0";
    static final String PIN="ab".repeat(32), PIN2="ef".repeat(32);
    static final String RULE_GROUPS="  custom-a，custom-b \n";
    static final String RULE_STATIONS="Station1, Station2  ";
    static int checked;
    static void check(boolean ok,String label){checked++;if(!ok)throw new AssertionError(label);}
    static TvXrayStore.Value value(String link,String pin){
        return new TvXrayStore.Value(link,pin,RULE_GROUPS,RULE_STATIONS,true,true,false);
    }
    static TvXrayStore.Value read(TvXrayStore store){
        var r=store.read();
        check(r.state()==TvXrayStore.State.READY,"stored shape ready");
        return r.value();
    }
    static EditorProjection submit(TvXrayStore store,TvXrayStore.Value v,boolean save){
        var x=new EditorProjection(v);x.draft(save,store);work().run();ui();return x;
    }
    public static void main(String[] args)throws Exception{
        System.load(args[0]);
        var bp=new FixturePreferences();
        var store=new TvXrayStore(bp.context());
        check(store.read().state()==TvXrayStore.State.ABSENT,"initial empty");
        if(args[1].equals("fresh")){
            var firstPending=submit(store,value(OLD,""),true);
            check(firstPending.status.text.contains("先確認正確的 SHA-256") && bp.writes==1
                && read(store).equals(value(OLD,"")),"empty installation can store a pending trust draft with same warning");
            firstPending.pin.setText(PIN);
            firstPending.draft(true,store);work().run();ui();
            check(bp.writes==2&&read(store).equals(value(OLD,PIN)),"fresh pending profile can become verified");
            firstPending.confirmClear(store);work().run();ui();
            check(store.read().state()==TvXrayStore.State.ABSENT && bp.disk.isEmpty() && FixturePreferences.fixtureKey==null,
                    "explicit clear removes ciphertext and test key, even after fingerprint confirmed");
            check(firstPending.link.getText().isEmpty() && firstPending.pin.getText().isEmpty() &&
                    firstPending.groups.getText().isEmpty() && firstPending.channels.getText().isEmpty() &&
                    !firstPending.builtin.isChecked() && !firstPending.udp.isChecked() && !firstPending.fragment.isChecked(),
                    "explicit clear still retires every displayed field and option");
            check(firstPending.status.text.equals("已全部清除。")&&firstPending.dialog.enabled,"exact clear confirmation returns once");
            System.out.println("PASS_EMPTY_STORING_PENDING_TRUST_THEN_VERIFY_AND_CLEAR assertions="+checked);
            return;
        }
        var first=submit(store,value(NORMAL,""),true);
        check(read(store).equals(value(NORMAL,""))&&bp.writes==1,"valid draft commits exactly once");
        check(first.status.text.startsWith("已儲存")&&first.dialog.enabled,"visible completion belongs to open editor");
        var snapshot=Map.copyOf(bp.disk);
        var oldCheck=submit(store,value(OLD,""),false);
        check(oldCheck.status.text.contains("尚未確認憑證")&&bp.disk.equals(snapshot)&&bp.writes==1,"check-only never stores untrusted no-pin draft");
        int n=Bridge.checks;
        var invalid=new EditorProjection(value("https://offline.invalid/no-subscription",""));
        invalid.draft(true,store);
        check(!hasWork()&&Bridge.checks==n&&bp.disk.equals(snapshot),"invalid draft is rejected before native work or mutation");
        var bad=submit(store,value(BAD_NATIVE,""),true);
        check(bad.status.text.contains("無法驗證")&&bp.disk.equals(snapshot)&&bp.writes==1,"native rejection receipt leaves old ciphertext untouched");

        var stale=new EditorProjection(value(OTHER,""));
        stale.draft(true,store);
        final EditorProjection[] latest={null};
        Bridge.whileChecking=()->{
            stale.close();
            latest[0]=new EditorProjection(value(NORMAL,""));
        };
        work().run();ui();
        check(bp.disk.equals(snapshot)&&bp.writes==1,"save result entering native before dismissal cannot overwrite");
        check(stale.status.text.equals("正在離線驗證草稿…")&&latest[0].status.text.isEmpty(),"late success also does not reach dismissed/new UI");
        // Independently establish the same race across two real Java threads,
        // with the settings worker blocked at the controlled native receipt.
        var threaded=new EditorProjection(value(OTHER,""));
        threaded.draft(true,store);
        Runnable inFlight=work();
        var entered=new CountDownLatch(1);var release=new CountDownLatch(1);
        var threadError=new AtomicReference<Throwable>();
        Bridge.whileChecking=()->{
            entered.countDown();
            try{if(!release.await(5,TimeUnit.SECONDS))throw new AssertionError("test release not delivered");}
            catch(InterruptedException interrupt){throw new AssertionError(interrupt);}
        };
        var worker=new Thread(()->{
            try{inFlight.run();}catch(Throwable error){threadError.set(error);}
        },"settings-proof-worker");
        worker.start();
        try{
            check(entered.await(5,TimeUnit.SECONDS),"real worker enters controlled JNI before UI lapse");
            threaded.close();
            var replacement=new EditorProjection(value(NORMAL,""));
            check(replacement.status.text.isEmpty(),"new dialog opens while native result is pending");
        } finally {release.countDown();}
        worker.join(5000);ui();
        check(!worker.isAlive()&&threadError.get()==null&&bp.disk.equals(snapshot)&&bp.writes==1,
                "cross-thread real I/O contract retires old Save without store overwrite");
        // Closing after a committed write is not a retroactive delete.
        var completed=new EditorProjection(value(OTHER,""));
        completed.draft(true,store);var completedWork=work();completedWork.run();
        check(read(store).equals(value(OTHER,""))&&bp.writes==2,"current result writes before posting UI receipt");
        completedWork.run(); // same operation receipt delivered twice
        check(bp.writes==2,"single consume even when native worker receipt repeats");
        completed.close();ui();
        check(completed.status.text.equals("正在離線驗證草稿…")&&read(store).equals(value(OTHER,"")),"stale UI completion suppressed without deleting completed Save");

        var replace=new EditorProjection(value(NORMAL,""));
        replace.draft(true,store);var earlier=work();
        // Two forced callbacks in one dialog while first controlled native check is pending.
        Bridge.whileChecking=()->{replace.link.setText(OTHER);replace.draft(false,store);};
        earlier.run();work().run();ui();
        check(bp.writes==2&&read(store).equals(value(OTHER,"")),"newer operation retires old Save even in the same editor");

        var validPin=submit(store,value(OLD,PIN),true);
        check(bp.writes==3&&read(store).equals(value(OLD,PIN))&&validPin.status.text.startsWith("已儲存"),"explicit pin accepted only modelled at success receipt, then committed");
        var pinRecord=Map.copyOf(bp.disk);
        var wrong=submit(store,value(OLD_LABEL,PIN2),true);
        check(wrong.status.text.contains("不會直接被替換")&&bp.disk.equals(pinRecord)&&bp.writes==3,"same share label can't overwrite prior explicit pin");
        var omitted=submit(store,value(OLD_LABEL,""),true);
        check(omitted.status.text.contains("不會直接被替換")&&read(store).equals(value(OLD,PIN)),"same share missing pin can't lower stored trust");
        wrong=new EditorProjection(value(OLD,PIN));wrong.confirmPinReset(store);work().run();ui();
        check(wrong.status.text.contains("其他設定保留")&&read(store).equals(value(OLD,""))&&bp.writes==4,
            "explicit reset drops only fingerprint and preserves all fields");
        check(wrong.pin.getText().isEmpty(),"only pin cleared in editor on reset receipt");
        submit(store,value(OLD,PIN2),true);
        check(bp.writes==5&&read(store).equals(value(OLD,PIN2)),"deliberate new fingerprint after reset is persisted");

        submit(store,value(NORMAL,""),true);
        check(read(store).equals(value(NORMAL,"")),"previous runnable-shaped profile restored");
        int oldWrites=bp.writes;
        var priorTrusted=Map.copyOf(bp.disk);
        var closedGuard = new EditorProjection(value(OLD,""));
        closedGuard.draft(true,store);
        var staleGuard=work();
        final EditorProjection[] newDialog={null};
        Bridge.onTrustReadyProfileCheck=()->{
            closedGuard.close();
            newDialog[0]=new EditorProjection(value(NORMAL,""));
        };
        staleGuard.run();ui();
        check(bp.writes==oldWrites && bp.disk.equals(priorTrusted), "closing while the saved profile is classified must not write a draft");
        check(closedGuard.status.text.equals("正在離線驗證草稿…") && newDialog[0].status.text.isEmpty(),
                "a classification from the previous editor cannot announce a new result");
        var pendingTrust=submit(store,value(OLD,""),true);
        check(bp.writes==oldWrites&&read(store).equals(value(NORMAL,""))&&bp.disk.equals(priorTrusted),
            "trust-ready profile retained byte-for-byte while draft awaits pin");
        check(pendingTrust.status.text.contains("原設定未變更")&&pendingTrust.link.getText().equals(OLD)
            &&pendingTrust.pin.getText().isEmpty()&&pendingTrust.dialog.enabled,"dismiss/verification not demanded: untrusted draft remains editable");
        pendingTrust.pin.setText(PIN);
        pendingTrust.draft(true,store);work().run();ui();
        check(bp.writes==oldWrites+1&&read(store).equals(value(OLD,PIN)),"verified replacement writes exactly once");
        System.out.println("FIX_PENDING_TRUST earlier_profile_preserved=true draft_editable=true fresh_verified_write=true");

        submit(store,value(NORMAL,""),true);
        var beforeRollback=Map.copyOf(bp.disk);
        bp.outcomes(false,true);
        var failed=submit(store,value(OTHER,""),true);
        check(failed.status.text.contains("無法驗證或儲存"),"failed durable write does not report success");
        check(bp.disk.equals(beforeRollback)&&read(store).equals(value(NORMAL,"")),"real store restores byte-exact last profile when rollback succeeds");
        bp.outcomes(false,false);
        var unconfirmed=submit(store,value(OTHER,""),true);
        check(unconfirmed.status.text.contains("無法驗證或儲存")
           &&store.read().state()==TvXrayStore.State.DAMAGED,"uncertain rollback cannot authorize an in-memory-only record");
        submit(store,value(NORMAL,""),true); // recover from the forced unconfirmed rollback above
        check(read(store).equals(value(NORMAL,"")),"confirmed save clears write quarantine");
        bp.disk.put("record",41);
        var rawSet=new HashSet<>(Set.of("bad-shape"));
        bp.disk.put("iv",rawSet);
        bp.disk.put("unrelated","stays");
        bp.disk.put("removed independently","does not return");
        var damaged=Map.copyOf(bp.disk);
        check(store.read().state()==TvXrayStore.State.DAMAGED,"non-text ciphertext or IV disabled");
        submit(store,value(BAD_NATIVE,""),true);
        check(bp.disk.equals(damaged),"invalid draft does not replace a damaged record");
        bp.outcomes(false,true);
        bp.afterFailedWrite=()->{
            rawSet.add("live alias mutation after commit");
            bp.disk.remove("removed independently");
        };
        var failedRepair=submit(store,value(OTHER,""),true);
        check(failedRepair.status.text.contains("無法驗證或儲存") && bp.outcomes.isEmpty()
           && bp.disk.get("record").equals(41) && bp.disk.get("iv").equals(Set.of("bad-shape")),
           "real failed repair restores the exact damaged values and their types");
        check(bp.disk.get("iv")!=rawSet && !bp.disk.containsKey("removed independently"),
           "rollback copies Set aliases and never resurrects independently removed values");
        var repaired=submit(store,value(OTHER,""),true);
        check(repaired.status.text.startsWith("已儲存") && read(store).equals(value(OTHER,""))
            && bp.disk.get("unrelated").equals("stays"),"a valid draft can replace a damaged typed record");
        bp.disk.put("iv",19L);
        var clearDamaged=new EditorProjection(TvXrayStore.Value.empty());
        clearDamaged.confirmClear(store);work().run();ui();
        check(clearDamaged.status.text.equals("已全部清除。") && store.read().state()==TvXrayStore.State.ABSENT
           && bp.disk.equals(Map.of("unrelated","stays")) && FixturePreferences.fixtureKey==null,
           "explicit clear retires damaged typed record and its key, without touching other values");
        System.out.println("PASS_EXACT_SETTINGS_OWNERSHIP assertions="+checked+" ANDROID_UI_AND_NATIVE_RECEIPTS_CONTROLLED NO_SOCKET");
    }
}
