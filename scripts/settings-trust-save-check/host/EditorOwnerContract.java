// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import static com.fingmi593.tv.EditorProjection.*;
import com.fingmi593.policy.ChannelRules;

/** Host-only companion to extract-methods.py. No device, JNI, preferences or network. */
public final class EditorOwnerContract {
    public static void main(String[] args) throws java.io.IOException {
        for (boolean save : new boolean[]{true,false}) {
            var store = new TvXrayStore();
            var prior = new TvXrayStore.Value(TrustWitness.NORMAL,"","","",false,false,false);
            store.value = prior;
            var editor = new EditorProjection(new TvXrayStore.Value(TrustWitness.OLD,"","","",false,false,false));
            TvDraftVerifier.unavailable = true;
            try {
                editor.draft(save,store);
                work().run();
                ui();
                if (store.writes != 0 || store.value != prior || !editor.dialog.enabled || hasWork()
                        || !editor.link.getText().equals(TrustWitness.OLD) || editor.pin.requestedFocus
                        || !editor.status.text.contains("原生驗證服務未回應")) throw new AssertionError("lost verifier");
            } finally {
                TvDraftVerifier.unavailable = false;
                editor.close();
            }
        }
        System.out.println("TV_VERIFIER_LOST 2/2 JVM; no JNI or Binder");
        pinGuidance();
        embeddedPin();
        measurementConsent();
        int passed = 0, total = 0;
        for (boolean builtin : new boolean[]{false, true})
            for (String mode : new String[]{"save", "inspect", "clear", "reset"})
                for (String owner : new String[]{"active", "hidden", "finishing", "destroyed", "replaced"}) {
                    total++;
                    var store = new TvXrayStore();
                    var input = new TvXrayStore.Value(TrustWitness.NORMAL, "", " Test , test ",
                            "Station，Station\n民視", builtin, false, false);
                    var editor = new EditorProjection(input);
                    if (owner.equals("hidden")) editor.dialog.showing = false; // dismissal notice still queued
                    if (owner.equals("finishing")) editor.activity.finishing = true;
                    if (owner.equals("destroyed")) editor.activity.destroyed = true;
                    if (owner.equals("replaced")) new EditorProjection(input);
                    switch (mode) {
                        case "save" -> editor.draft(true, store);
                        case "inspect" -> editor.draft(false, store);
                        case "clear" -> editor.confirmClear(store);
                        case "reset" -> editor.confirmPinReset(store);
                    }
                    boolean queued = hasWork();
                    while (hasWork()) work().run();
                    ui();
                    boolean active = owner.equals("active");
                    boolean saved = active && mode.equals("save");
                    boolean expected = queued == active && store.writes == (active && !mode.equals("inspect") ? 1 : 0)
                            && input.equals(store.value) == saved && editor.dialog.enabled
                            && editor.status.text.isEmpty() != active;
                    if (saved && store.value != null) {
                        var draft = store.value;
                        var rules = new ChannelRules(draft.groups(), draft.channels(), draft.builtin());
                        expected &= rules.decide("TEST", "", "", false).customGroup()
                                && rules.decide("", "station", "", false).customChannel()
                                && rules.decide("", "民視", "", false).customChannel()
                                && rules.decide("", "民視", "", false).builtIn() == builtin
                                && rules.decide("", "翡翠台", "", false).selected() == builtin
                                && !rules.decide("TEST", "民視", "", true).selected();
                    }
                    if (expected) passed++;
                    else System.out.println("FAIL editor owner=" + owner + " action=" + mode);
                    editor.close();
                }
        for (boolean clear : new boolean[]{false, true}) {
            total++;
            var editor = new EditorProjection(new TvXrayStore.Value(
                    TrustWitness.NORMAL, "", "Sports", "News", true, false, false));
            var store = new TvXrayStore();
            if (clear) editor.confirmClear(store);
            else editor.draft(true, store);
            work().run();
            String pending = editor.status.text;
            editor.activity.finishing = true;
            ui();
            if (store.writes == 1 && editor.status.text.equals(pending) && !editor.dialog.enabled
                    && editor.channels.getText().equals("News")) passed++;
            editor.close();
        }
        for (String mode : new String[]{"queued", "checking", "clear", "reset", "inspect"}) {
            total++;
            var editor = new EditorProjection(new TvXrayStore.Value(
                    TrustWitness.NORMAL, "", "", "News", false, false, false));
            var store = new TvXrayStore();
            int checks = Bridge.checks;
            switch (mode) {
                case "clear" -> editor.confirmClear(store);
                case "reset" -> editor.confirmPinReset(store);
                case "inspect" -> editor.draft(false, store);
                default -> editor.draft(true, store);
            }
            boolean inCheck = mode.equals("checking");
            if (inCheck) Bridge.whileChecking = editor::detach;
            else editor.detach();
            work().run(); // complete before the asynchronous dismiss notice
            ui();
            if (store.writes == 0 && Bridge.checks == checks + (inCheck ? 1 : 0)) passed++;
            else System.out.println("FAIL detached editor " + mode);
            editor.close();
        }
        total++;
        var input = new TvXrayStore.Value(TrustWitness.NORMAL, "", "", "News", true, false, false);
        var oldEditor = new EditorProjection(input);
        var latest = new EditorProjection(input);
        var store = new TvXrayStore();
        latest.draft(true, store);
        oldEditor.detach();
        oldEditor.close();
        work().run();
        ui();
        if (store.writes == 1 && latest.dialog.enabled && input.equals(store.value)) passed++;
        latest.close();
        System.out.println("TV_EDITOR_OWNER " + passed + "/" + total + " JVM; in-memory store and synthetic bridge");
        if (passed != total) throw new AssertionError("inactive editor action");
        latency();
        String pairs = clipboard();
        if (args.length == 2 && args[0].equals("--synthetic-handoff")) {
            java.nio.file.Files.writeString(java.nio.file.Path.of(args[1]), pairs,
                    java.nio.file.StandardOpenOption.CREATE_NEW);
        } else if (args.length != 0) throw new IllegalArgumentException("unexpected handoff mode");
    }

    private static void latency() {
        int count = 0;
        for (String mode : new String[]{"ready", "bad", "lost", "to", "damaged", "pin", "old", "empty",
                "hidden", "blurred", "after-pause", "resumed", "closed", "detached", "paused", "queued-pause", "late-pause", "replaced", "edited", "clear"}) {
            final var store = new TvXrayStore();
            String pin = "a".repeat(64);
            store.damaged = mode.equals("damaged");
            var saved = new TvXrayStore.Value(TrustWitness.NORMAL, pin, "A", "B", true, true, true);
            store.value = saved;
            var editor = new EditorProjection(saved);
            class Trial implements Measurement {
                boolean cancelled;
                int called;
                public void cancel(){cancelled=true;}
                public boolean cancelled(){return cancelled;}
                public long measure(String input,String fingerprint,boolean udp,boolean fragment) throws Exception {
                    if(cancelled || !input.equals(serviceInput(saved)) || !pin.equals(fingerprint) || !udp || !fragment)
                        throw new AssertionError("draft and player identity");
                    called++;
                    switch(mode){
                        case "bad" -> throw new java.io.IOException("PRIVATE_FIXTURE");
                        case "to" -> throw new java.io.InterruptedIOException();
                        case "lost" -> {return -1;}
                        case "detached" -> editor.detach();
                        case "paused" -> editor.pause();
                        case "replaced" -> new EditorProjection(saved);
                        case "edited" -> editor.fragment.setChecked(false);
                    }
                    return 34;
                }
            }
            var trial = new Trial();
            switch(mode){
                case "pin" -> editor.pin.setText("b".repeat(64));
                case "old" -> editor.link.setText(TrustWitness.OLD);
                case "empty" -> editor.link.setText("");
                case "hidden" -> editor.dialog.showing=false;
                case "blurred" -> editor.link.focused=false;
                // A posted key click can arrive after Activity.onPause, before window focus loss.
                case "after-pause" -> editor.pause();
                case "resumed" -> {editor.pause(); editor.resume();}
            }
            editor.test(trial,store);
            if(mode.equals("closed"))editor.close();
            if(mode.equals("queued-pause"))editor.pause();
            if(mode.equals("clear"))editor.confirmClear(store);
            while(hasWork())work().run();
            if(mode.equals("late-pause"))editor.pause();
            ui();
            int expected=switch(mode){
                case "empty","hidden","blurred","after-pause","closed","queued-pause","pin","old","damaged","clear" -> 0;
                default -> 1;
            };
            boolean revoked=switch(mode){
                case "closed","detached","paused","queued-pause","late-pause","replaced","clear" -> true;
                default -> false;
            };
            String result=editor.status.text;
            String marker=switch(mode){
                case "ready","resumed" -> "34 毫秒。僅代表該站；不保證能播放";
                case "bad","lost" -> "未通過";
                case "to" -> "逾時";
                case "paused","queued-pause","late-pause" -> "已取消";
                case "edited" -> "草稿已變更";
                case "pin","old","damaged","empty" -> "尚未連線";
                default -> "";
            };
            if(trial.called!=expected || trial.cancelled!=revoked || !result.contains(marker)
                    || result.contains("PRIVATE_FIXTURE") || result.contains("HTTPS 204")!=(mode.equals("ready") || mode.equals("resumed"))
                    || (!mode.equals("clear")&&(store.writes!=0||store.value!=saved)))
                throw new AssertionError("manual check: "+mode);
            editor.close();
            count++;
        }
        System.out.println("TV_USER_MEASUREMENT "+count+"/"+count+" JVM; synthetic dispatch, no network");
    }

    private static String clipboard() {
        var pairs=new StringBuilder();
        int count=0,qr=0,passed=0;
        var plain=new ClipDescription(true);
        for(String fixture:fixtures()){
            boolean legacy=fixture.startsWith("vmess://")&&!fixture.contains("@");
            if(legacy)qr++;
            String display=fixture+"#客廳 電視 📺 @ Taipei";
            String expected=legacy?fixture:display;
            String paste=" \r\n　"+Character.toUpperCase(display.charAt(0))+display.substring(1)+"\t\u00A0";
            String pin="ab".repeat(32);
            for(String action:new String[]{"save","inspect","cancel","replaced"}){
                count++;
                var prior=new TvXrayStore.Value(fixture,pin,"local","room",true,false,true);
                var store=new TvXrayStore();
                store.value=prior;
                var editor=new EditorProjection(prior);
                editor.paste(new ClipData(1,plain,paste,null,null));
                if(!editor.link.text.equals(display)||!editor.pin.text.equals(pin)||store.writes!=0)
                    throw new AssertionError("label edit changed draft identity");
                Bridge.expectedWire=expected;
                Bridge.checked=Bridge.trusted=null;
                editor.draft(!action.equals("inspect"), store);
                if(action.equals("cancel"))Bridge.whileChecking=editor::detach;
                if(action.equals("replaced"))new EditorProjection(prior);
                work().run();
                ui();
                boolean save=action.equals("save");
                boolean current=!action.equals("replaced");
                boolean receipt=current ? expected.equals(Bridge.checked)&&expected.equals(Bridge.trusted)
                        : Bridge.checked==null&&Bridge.trusted==null;
                boolean durable=save ? store.writes==1&&store.value.link().equals(display)&&store.value.pin().equals(pin)
                        &&serviceInput(store.value).equals(expected) : store.writes==0&&store.value.equals(prior);
                if(receipt&&durable)passed++;
                if(save && receipt && durable) {
                    pairs.append(fixture).append('\t').append(serviceInput(store.value)).append('\n');
                }
                editor.close();
            }
        }
        Bridge.expectedWire=null;
        if(qr!=7 || count!=44)throw new AssertionError("incomplete import probes");
        var prior=new TvXrayStore.Value(TrustWitness.NORMAL,"12".repeat(32),"","",false,false,false);
        var editor=new EditorProjection(prior);
        for(var clip:new ClipData[]{new ClipData(2,plain,prior.link(),null,null),
                new ClipData(1,new ClipDescription(false),prior.link(),null,null),
                new ClipData(1,plain,prior.link(),new Object(),null),
                new ClipData(1,plain,prior.link(),null,new Object()),
                new ClipData(1,plain,prior.link()+"\n"+prior.link(),null,null)}){
            count++;
            try{editor.paste(clip);throw new AssertionError("unsupported clipboard item");}
            catch(IllegalArgumentException refused){
                if(editor.link.text.equals(prior.link())&&editor.pin.text.equals(prior.pin()))passed++;
            }
        }
        editor.paste(new ClipData(1,plain,fixtures()[0],null,null));
        count++;
        if(editor.pin.length()==0)passed++;
        editor.close();
        System.out.println("TV_CLIPBOARD_HANDOFF "+passed+"/"+count+" JVM; synthetic clipboard, store and bridge, no JNI");
        if(passed!=count)throw new AssertionError("clipboard handoff");
        return pairs.toString();
    }

    private static void pinGuidance() {
        for (String mode : new String[]{"first", "inspect", "replace", "blur", "edited", "normal", "pendingClear"}) {
            var store = new TvXrayStore();
            var saved = new TvXrayStore.Value(TrustWitness.NORMAL, "", "", "", false, false, false);
            if (mode.equals("replace")) store.value = saved;
            store.clearPending = mode.equals("pendingClear");
            var draft = new TvXrayStore.Value(mode.equals("normal") ? TrustWitness.NORMAL : TrustWitness.OLD,
                    store.clearPending ? "ab".repeat(32) : "", "", "", false, false, false);
            var editor = new EditorProjection(draft);
            if (mode.equals("inspect")) editor.draft(false, store);
            else editor.pressSave(store);
            work().run();
            if (mode.equals("blur")) editor.link.focused = false;
            if (mode.equals("edited")) editor.link.setText(TrustWitness.NORMAL);
            ui();
            boolean guide = mode.equals("first") || mode.equals("inspect") || mode.equals("replace");
            boolean written = !(mode.equals("inspect") || mode.equals("replace") || store.clearPending);
            if (editor.pin.requestedFocus != guide || (editor.pin.error != null) != guide
                    || store.writes != (written ? 1 : 0) || !editor.dialog.enabled || hasWork()
                    || (mode.equals("replace") && store.value != saved)
                    || (store.clearPending && (!editor.status.text.contains("清除未完成") || editor.review[0] != null)))
                throw new AssertionError("pin guidance " + mode);
            editor.close();
        }
        System.out.println("TV_PIN_GUIDANCE 7/7 JVM; no JNI or network");
    }

    private static void measurementConsent() {
        int cases=0;
        for (String mode : new String[]{"accept","decline","stale","blur","pause","resume","owner","stored",
                "reset","edit","lost","after","clear","duplicate","edited-before","review-blur"}) {
            var store=new TvXrayStore();
            String pin="ab".repeat(32);
            var draft=new TvXrayStore.Value(TrustWitness.NORMAL,pin,"","",false,false,true);
            if (mode.equals("stored")) store.value=draft;
            if (mode.equals("clear")) store.clearPending=true;
            if (mode.equals("reset")) store.value=new TvXrayStore.Value(draft.link(),"cd".repeat(32),"","",false,false,true);
            var initial=store.value;
            var editor=new EditorProjection(draft);
            class Trial implements Measurement {
                int calls;
                boolean cancelled;
                public void cancel(){cancelled=true;}
                public boolean cancelled(){return cancelled;}
                public long measure(String share,String actual,boolean udp,boolean fragment){
                    if (!pin.equals(actual) || !draft.link().equals(share) || udp || !fragment || cancelled)
                        throw new AssertionError("wrong approved draft");
                    calls++;
                    return 22;
                }
            }
            var trial=new Trial();
            editor.pressTest(trial,store);
            work().run();
            if(mode.equals("blur"))editor.link.focused=false;
            if(mode.equals("resume")){editor.pause();editor.resume();}
            if(mode.equals("edited-before"))editor.udp.setChecked(true);
            ui();
            boolean prompt=switch(mode){
                case "stored","clear","reset","blur","resume","edited-before" -> false;
                default -> true;
            };
            if ((editor.review[0]!=null)!=prompt || trial.calls!=0 || store.writes!=0)
                throw new AssertionError("premature measurement "+mode);
            if(prompt) {
                var dialog=editor.review[0];
                if (!pin.equals(editor.shownFingerprint) || !dialog.negative.requestedFocus
                        || !"已核對，僅測試一次".equals(dialog.action) || hasWork())
                    throw new AssertionError("wrong measurement prompt");
                switch(mode) {
                    case "decline" -> dialog.negative.press();
                    case "pause" -> editor.pause();
                    case "edit" -> editor.fragment.setChecked(false);
                    case "stale" -> editor.link.setText(TrustWitness.OLD);
                    case "owner" -> new EditorProjection(draft);
                    case "review-blur" -> dialog.positive.focused=false;
                    case "accept" -> editor.link.focused=false;
                }
                dialog.positive.press();
                if(mode.equals("duplicate"))editor.approve.run();
                if(mode.equals("after"))editor.pause();
                if(mode.equals("review-blur"))dialog.dismiss();
            }
            TvDraftVerifier.unavailable=mode.equals("lost");
            try { while(hasWork())work().run(); ui(); }
            finally { TvDraftVerifier.unavailable=false; }
            boolean measured=mode.equals("accept") || mode.equals("duplicate") || mode.equals("stored");
            if (trial.calls!=(measured ? 1 : 0) || store.value!=initial || store.writes!=0
                    || editor.status.text.contains("HTTPS 204")!=measured
                    || (mode.equals("lost") && !editor.status.text.contains("尚未連線"))
                    || (!mode.equals("owner") && !editor.dialog.enabled))
                throw new AssertionError("measurement consent "+mode);
            editor.close();
            cases++;
        }
        System.out.println("TV_MEASUREMENT_CONSENT "+cases+"/"+cases+" JVM; no JNI or network");
    }

    private static void embeddedPin() {
        String base="trojan://fixture@example.invalid:443?", pin="ab".repeat(32), other="cd".repeat(32);
        for (String query : new String[]{"pcs="+pin, "p%63s="+pin.toUpperCase(java.util.Locale.ROOT),
                "type=tcp&pcs=%61"+pin.substring(1), "pcs=", "type=tcp#?pcs="+other}) {
            if (!com.fingmi593.policy.DraftInput.consistentPin(base+query,pin)) throw new AssertionError("valid pin");
        }
        for (String query : new String[]{"pcs="+other, "%70cs="+other, "pcs="+pin+"&p%63s="+pin, "pcs=%ZZ"}) {
            var store=new TvXrayStore();
            var editor=new EditorProjection(new TvXrayStore.Value(base+query,pin,"","",false,false,false));
            editor.pressSave(store);
            editor.draft(false,store);
            editor.test(new Measurement() {
                public void cancel(){}
                public boolean cancelled(){return false;}
                public long measure(String l,String p,boolean u,boolean f){throw new AssertionError("network");}
            },store);
            if (editor.review[0]!=null || hasWork() || store.writes!=0 || !editor.status.text.contains("不一致"))
                throw new AssertionError("ambiguous pin admitted");
            editor.close();
        }
        System.out.println("TV_EMBEDDED_PIN 9/9 JVM; no network");
    }

    // Nested host fixtures cannot replace the production store or the Android witness.
    static final class TrustWitness {
        static final String NORMAL = "ss://fixture.invalid", OTHER = "", OLD = "ss://prior.invalid", OLD_LABEL = "", BAD_NATIVE = "";
    }

    static final class TvXrayStore {
        enum State { ABSENT, READY, DAMAGED }
        record Value(String link, String pin, String groups, String channels, boolean builtin, boolean udp, boolean fragment) {}
        record Read(State state, Value value, boolean clearPending) {}
        static class ClearPending extends RuntimeException { private static final long serialVersionUID = 1L; }
        static class PinResetRequired extends RuntimeException { private static final long serialVersionUID = 1L; }
        int writes;
        boolean damaged, clearPending;
        Value value;
        void saveValidated(Value input) { writes++; value = input; }
        Read read() { return new Read(damaged || clearPending ? State.DAMAGED : value == null ? State.ABSENT : State.READY, value, clearPending); }
        void clear() { writes++; value = null; }
        boolean resetVerifiedFingerprint() { writes++; return true; }
    }
}
