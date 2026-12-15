// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.content.Context;
import com.fongmi.android.tv.bean.*;
import com.fongmi.android.tv.playback.live.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.crypto.*;
import org.json.JSONObject;

/** Host-only test. The Python runner supplies unchanged TV selection methods and Android stand-ins. */
final class LiveRules {
    private static final String LINK = "vless://00000000-0000-4000-8000-000000000037@profile.invalid:443";
    private static final String STORE = "fingmi_tv_593_xray_v1";
    private final Context host;
    private final LiveSourceAdmission.Owner liveSources = new LiveSourceAdmission.Owner();
    private final LiveRules fingmiPipe = this;
    private Object overrideOwner;
    private Boolean overrideEnabled;

    private LiveRules(Context host) { this.host = host; }
    private void discardUncommittedPointer() {}
    private void hideGuide() {}
    // Insert TV method bodies here.

    private static void require(boolean ok, String why) {
        if (!ok) throw new AssertionError(why);
    }

    // Freeze the first 593 v1 field contract (store blob 147a3a4), not the current writer.
    // The scratch codec is not Android JSON. Only a disposable key is used in this temporary directory.
    private void seed(Path alias, TvXrayStore.Value v) throws Exception {
        var row = new JSONObject().put("version", 1).put("link", LINK).put("pin", "")
                .put("groups", v.groups()).put("channels", v.channels()).put("builtIn", v.builtin())
                .put("udp", true).put("fragment", false);
        var key = KeyGenerator.getInstance("AES").generateKey();
        var cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        Files.write(alias, key.getEncoded(), StandardOpenOption.CREATE_NEW);
        var prefs = host.getSharedPreferences(STORE, Context.MODE_PRIVATE);
        var data = cipher.doFinal(row.toString().getBytes(StandardCharsets.UTF_8));
        require(prefs.edit().putString("record", Base64.getEncoder().encodeToString(data))
                .putString("iv", Base64.getEncoder().encodeToString(cipher.getIV())).commit(), "initial write");
    }

    private void select(String group, String name, String display, boolean catchup, boolean expected) throws Exception {
        var channel = new Channel(name, display, new Group(group));
        var request = catchup ? LivePlayRequest.catchup(channel, new EpgData(), 0) : LivePlayRequest.live(channel, 0);
        channel.setGroup(new Group("changed focus"));
        var previous = liveSources.current();
        var ticket = captureLiveSource(request);
        int[] calls = {0, 0};
        boolean result = LiveSourceAdmission.resolve(ticket, true,
                () -> { calls[0]++; return false; }, () -> { calls[1]++; return true; });
        require(ticket.isCurrent() && (previous == null || !previous.isCurrent()), "only current ticket");
        require(result == expected && calls[0] + calls[1] == 1, "one decision: " + name + "/" + display);
    }

    private void verify(TvXrayStore.Value expected) throws Exception {
        var stored = new TvXrayStore(host).read();
        require(stored.state() == TvXrayStore.State.READY && stored.value().equals(expected), "exact profile");
        var form = new EditorProjection(stored.value());
        require(form.groups.text.equals(expected.groups()) && form.channels.text.equals(expected.channels())
                && form.builtin.isChecked() == expected.builtin(), "restore controls");
        form.close();
        boolean on = expected.builtin(), custom = !expected.channels().isEmpty();
        select("", "ViuTV", "", false, on);
        select("", "other", "澳视澳门", false, on);
        select("", "台視", "", false, on);
        select("", "TVBS", "", false, on || custom);
        select("測試", "TVBS", "TVBS", false, on || custom);
        select("測試", "TVBS", "TVBS", true, false);
        select("測試", "other", "", false, custom);
        select("", "other", "PRIVATE-7", false, custom);
        select("港澳台", "CCTV-1", "", false, false);
        select("", "TVBS Asia", "", false, false);
    }

    static void run(Context host, Path alias, String cohort, String phase, Runnable rejectOnce) throws Exception {
        var test = new LiveRules(host);
        boolean on = cohort.startsWith("on-"), custom = cohort.endsWith("-custom");
        var before = new TvXrayStore.Value(LINK, "", custom ? " 測試，測試　\r\n" : "",
                custom ? "\uFEFFPrivate-*， TVBS \r\n tvbs" : "", on, true, false);
        String pasted = on ? LINK + "#客廳" : LINK.replace("profile.invalid", "replacement.invalid");
        var after = new TvXrayStore.Value(pasted, "", before.groups(), before.channels(), !on, true, false);
        var store = new TvXrayStore(host);
        if (phase.equals("seed")) {
            var blank = store.read();
            require(blank.state() == TvXrayStore.State.ABSENT && !blank.value().builtin(), "default off");
            test.seed(alias, before);
            return;
        }
        // Hold a real registered owner across the editor operation. Weak listeners
        // need a strong reference until unregister, just like the TV playback pipe.
        var epoch = TvXrayStore.mediaEpoch();
        var open = new AtomicBoolean();
        int[] callbacks = {0};
        Runnable revoked = () -> { open.set(false); callbacks[0]++; };
        require(epoch.register(revoked) && epoch.activate(open), "register current playback");
        if (phase.equals("reopen")) {
            test.verify(after);
            store.saveValidated(after); // fresh ciphertext, same profile
            test.verify(after);
        } else {
            var prefs = host.getSharedPreferences(STORE, Context.MODE_PRIVATE);
            var snapshot = Map.copyOf(prefs.getAll());
            test.verify(before);
            var form = new EditorProjection(store.read().value());
            form.builtin.setChecked(!on);
            form.paste(new EditorProjection.ClipData(1, new EditorProjection.ClipDescription(true),
                    "  " + pasted + "\r\n", null, null));
            require(form.link.text.equals(pasted) && store.read().value().equals(before), "paste is draft only");
            EditorProjection.Bridge.expectedWire = pasted;
            if (phase.equals("rollback")) rejectOnce.run();
            form.draft(true, store);
            if (phase.equals("cancel")) EditorProjection.Bridge.whileChecking = form::detach;
            EditorProjection.work().run();
            EditorProjection.ui();
            form.close();
            require(pasted.equals(EditorProjection.Bridge.checked), "validate exact pasted link");
            if (!phase.equals("save")) require(snapshot.equals(prefs.getAll()), "preserve original stored bytes");
            test.verify(phase.equals("save") ? after : before);
        }
        boolean changed = phase.equals("save");
        require(epoch.current() != changed && open.get() != changed
                && callbacks[0] == (changed ? 1 : 0), "playback ownership after " + phase);
        require(epoch.activate(open) != changed && open.get() != changed, "stale owner reactivation");
        epoch.unregister(revoked);
    }
}
