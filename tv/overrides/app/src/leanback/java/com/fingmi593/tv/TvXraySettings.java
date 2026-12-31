package com.fingmi593.tv;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipDescription;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.fingmi593.policy.ChannelRules;
import com.fingmi593.policy.DraftInput;
import com.fingmi593.policy.PhoneDraft;
import com.fingmi593.policy.SettingsEpoch;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Compact Leanback entry. Draft editing is independent from playback configuration. */
public final class TvXraySettings {
    private static final ExecutorService STORE = Executors.newSingleThreadExecutor();
    private static final SettingsEpoch EPOCH = new SettingsEpoch();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private TvXraySettings() {}

    public interface Measurement {
        long measure(String link, String pin, boolean udp, boolean fragment) throws Exception;
        void cancel();
        boolean cancelled();
    }

    /** Leanback provides the scoped QR dialog; it can neither read nor save profiles. */
    public interface PhoneInput {
        boolean isOpen();
        void show(PhoneDraft.Kind kind, PhoneDraft draft, Runnable confirm);
        void cancel();
    }

    public static Runnable open(Activity host, java.util.function.Supplier<Measurement> checks,
                                java.util.function.BooleanSupplier foreground, PhoneInput phone) {
        if (host.isFinishing() || host.isDestroyed()) return () -> {};
        var editor = EPOCH.openEditor();
        TvXrayStore store = new TvXrayStore(host);
        TvXrayStore.Read initial = store.read();
        TvXrayStore.Value current = initial.value();

        LinearLayout form = new LinearLayout(host);
        form.setOrientation(LinearLayout.VERTICAL);
        int dp = (int) (24 * host.getResources().getDisplayMetrics().density);
        form.setPadding(dp, 0, dp, 0);
        TextView status = new TextView(host);
        EditText link = field(host, form, status, "Xray 分享連結", current.link(), DraftInput.LIMIT, true);
        EditText pin = field(host, form, status, "已確認的憑證 SHA-256（舊節點需要時）", current.pin(), 64, true);
        EditText groups = field(host, form, status, "直播自訂分組", current.groups(), 4096, false);
        EditText channels = field(host, form, status, "直播自訂頻道", current.channels(), 4096, false);
        CheckBox builtin = option(host, form, "使用內建清單", current.builtin());
        CheckBox udp = option(host, form, "支援 UDP", current.udp());
        CheckBox fragment = option(host, form, "TLS 分段", current.fragment());
        Button paste = button(host,form,"從剪貼簿帶入草稿");
        Button phoneLink = button(host,form,"手機傳送分享連結");
        Button phoneRules = button(host,form,"手機傳送直播規則");
        Button inspect = button(host,form,"離線檢查草稿（不儲存）");
        Button latency = button(host,form,"測試草稿連線至 www.gstatic.com（不儲存）");
        Button resetPin = button(host,form,"清除已儲存的憑證指紋");
        View[] controls = {link,pin,groups,channels,builtin,udp,fragment,paste,phoneLink,phoneRules,inspect,latency,resetPin};

        status.setText(switch(initial.state()) {
            case ABSENT -> "尚未儲存設定。";
            case READY -> "已有設定；尚未驗證實際播放。";
            case DAMAGED -> initial.clearPending()
                    ? "上次清除未完成，請再選一次「全部清除」。"
                    : "設定無法讀取，可清除或用有效設定取代。";
        });
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        form.addView(status);
        ScrollView scroll = new ScrollView(host);
        scroll.addView(form);
        AlertDialog dlg = new AlertDialog.Builder(host).setTitle("Xray").setView(scroll)
                .setPositiveButton("儲存", null)
                .setNegativeButton("關閉", null)
                .setNeutralButton("全部清除", null)
                .create();

        link.addTextChangedListener(new TextWatcher() {
            private String prior=current.link();
            @Override public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            @Override public void onTextChanged(CharSequence s,int start,int before,int count) {}
            @Override public void afterTextChanged(Editable editable) {
                String next=editable.toString();
                if(!DraftInput.sameShare(prior,next) && pin.length()!=0) {
                    pin.setText("");
                    status.setText("連結已變更；原草稿指紋未帶到新的連結。");
                }
                prior=next;
            }
        });

        retireOnDetach(editor, scroll);
        scroll.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View view) {}
            @Override public void onViewDetachedFromWindow(View view) { phone.cancel(); }
        });
        AlertDialog[] pinReview = {null};
        var pinReviewGeneration = new java.util.concurrent.atomic.AtomicLong();
        Runnable dismissPinReview = () -> {
            if (pinReview[0] != null) pinReview[0].dismiss();
        };
        dlg.setOnDismissListener(dialog -> { EPOCH.close(editor); dismissPinReview.run(); phone.cancel(); });
        dlg.setOnShowListener(e -> {
            // A click queued before the QR (or permission) window took over belongs to
            // the previous state. In particular, never save the old draft behind the QR.
            java.util.function.BooleanSupplier active = () -> !phone.isOpen() && foreground.getAsBoolean()
                    && editorVisible(host, dlg);
            java.util.function.BooleanSupplier ready = () -> active.getAsBoolean() && link.hasWindowFocus();
            onEditorClick(phoneLink, ready, v -> receivePhone(PhoneDraft.Kind.SHARE,phone,foreground,
                    editor,host,dlg,status,link,pin,groups,channels));
            onEditorClick(phoneRules, ready, v -> receivePhone(PhoneDraft.Kind.RULES,phone,foreground,
                    editor,host,dlg,status,link,pin,groups,channels));
            onEditorClick(paste, ready, v -> {
                try {
                    link.setText(clipboardShare(host));
                    status.setText("已帶入草稿，尚未儲存。");
                } catch (RuntimeException rejected) {
                    status.setText("剪貼簿沒有一條可帶入的純文字 Xray 分享連結；草稿未變更。");
                }
            });
            onEditorClick(inspect, ready, v -> checkDraft(false,editor,dlg,host,store,status,controls,
                    link,pin,groups,channels,builtin,udp,fragment));
            onEditorClick(dlg.getButton(AlertDialog.BUTTON_POSITIVE), ready, v -> {
                long pinVisit = pinReviewGeneration.get();
                requestPinAction(editor,dlg,store,status,controls,
                        () -> pinVisit == pinReviewGeneration.get() && active.getAsBoolean(),
                        () -> pinVisit == pinReviewGeneration.get() && ready.getAsBoolean(),
                        () -> readDraft(link,pin,groups,channels,builtin,udp,fragment),
                        () -> checkDraft(true,editor,dlg,host,store,status,controls,link,pin,groups,channels,builtin,udp,fragment),
                        (fingerprint,accept,decline) -> showPinReview(host,pinReview,fingerprint,false,accept,decline));
            });
            onEditorClick(latency, ready, v -> {
                long pinVisit = pinReviewGeneration.get();
                requestPinAction(editor,dlg,store,status,controls,
                        () -> pinVisit == pinReviewGeneration.get() && active.getAsBoolean(),
                        () -> pinVisit == pinReviewGeneration.get() && ready.getAsBoolean(),
                        () -> readDraft(link,pin,groups,channels,builtin,udp,fragment),
                        () -> measureDraft(active.getAsBoolean(),checks.get(),editor,dlg,host,store,status,controls,
                                link,pin,udp,fragment),
                        (fingerprint,accept,decline) -> showPinReview(host,pinReview,fingerprint,true,accept,decline));
            });
            onEditorClick(resetPin, ready, v -> {
                new AlertDialog.Builder(host)
                    .setMessage("只清除已儲存的手動指紋，保留連結、直播規則及其他選項。連結自帶的憑證設定不變。")
                    .setNegativeButton("取消",null)
                    .setPositiveButton("清除指紋",(d,w) -> clear(editor,dlg,host,store,status,controls,
                            false,link,pin,groups,channels,builtin,udp,fragment)).show();
            });
            onEditorClick(dlg.getButton(AlertDialog.BUTTON_NEUTRAL), ready, v -> {
                new AlertDialog.Builder(host)
                    .setMessage("清除已儲存的連結、憑證及直播規則？")
                    .setNegativeButton("取消",null)
                    .setPositiveButton("全部清除",(d,w) -> clear(editor,dlg,host,store,status,controls,
                            true,link,pin,groups,channels,builtin,udp,fragment)).show();
            });
        });
        dlg.show();
        return () -> {
            // Reject a pending store read even after the settings Activity resumes.
            pinReviewGeneration.incrementAndGet();
            dismissPinReview.run();
            phone.cancel();
            EPOCH.cancelMeasurement(editor);
        };
    }

    private static void onEditorClick(View button, java.util.function.BooleanSupplier ready, View.OnClickListener action) {
        button.setOnClickListener(v -> { if (ready.getAsBoolean()) action.onClick(v); });
    }

    private static void receivePhone(PhoneDraft.Kind kind, PhoneInput phone, java.util.function.BooleanSupplier foreground,
                                     SettingsEpoch.Editor editor, Activity host, AlertDialog dialog, TextView status,
                                     EditText link, EditText pin, EditText groups, EditText channels) {
        var draft = new PhoneDraft(EPOCH, editor, kind, SystemClock.elapsedRealtime());
        if (!draft.active(SystemClock.elapsedRealtime())) return;
        phone.show(kind, draft, () -> {
            if (!foreground.getAsBoolean() || !editorVisible(host, dialog)) return;
            boolean hadPin = pin.length() > 0;
            long now = SystemClock.elapsedRealtime();
            boolean applied = kind == PhoneDraft.Kind.SHARE
                    ? draft.confirmShare(now, link::setText)
                    : draft.confirmRules(now, (g, c) -> { groups.setText(g); channels.setText(c); });
            String message = !applied ? "傳送已失效，草稿未變更。"
                    : hadPin && pin.length() == 0 ? "連結已變更，未沿用原指紋。請確認後儲存。"
                    : "已帶入手機草稿，請確認後儲存。";
            status.setText(message);
            Toast.makeText(host, message, Toast.LENGTH_SHORT).show();
        });
    }

    // Retire queued work as soon as the window is removed. The dismiss listener
    // may run later, after a worker has already finished checking the old draft.
    private static void retireOnDetach(SettingsEpoch.Editor editor, View root) {
        root.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View view) {}
            @Override public void onViewDetachedFromWindow(View view) { EPOCH.close(editor); }
        });
    }

    // Android may deliver a button callback before the queued dismiss notice.
    // Never admit a new editor action from a detached or retiring window.
    private static boolean editorVisible(Activity host, AlertDialog dialog) {
        return dialog.isShowing() && !host.isFinishing() && !host.isDestroyed();
    }

    private static String clipboardShare(Activity host) {
        var board=(ClipboardManager)host.getSystemService(Context.CLIPBOARD_SERVICE);
        ClipData clip=board==null ? null : board.getPrimaryClip();
        if(clip==null || clip.getItemCount()!=1 || !clip.getDescription().hasMimeType(ClipDescription.MIMETYPE_TEXT_PLAIN))
            throw new IllegalArgumentException("CLIPBOARD_PLAIN_TEXT_REQUIRED");
        var item=clip.getItemAt(0);
        if(item.getUri()!=null || item.getIntent()!=null) throw new IllegalArgumentException("CLIPBOARD_TEXT_ONLY");
        return DraftInput.singleShare(item.getText()); // never coerce a content URI or use a provider.
    }

    @FunctionalInterface
    private interface PinPrompt {
        void show(String fingerprint, Runnable accept, Runnable decline);
    }

    private static TvXrayStore.Value readDraft(EditText link,EditText pin,EditText groups,EditText channels,
                                               CheckBox builtin,CheckBox udp,CheckBox fragment) {
        return new TvXrayStore.Value(DraftInput.singleShare(link.getText()),DraftInput.fingerprint(pin.getText().toString()),
                groups.getText().toString(),channels.getText().toString(),builtin.isChecked(),udp.isChecked(),fragment.isChecked());
    }

    private static void requestPinAction(SettingsEpoch.Editor editor,AlertDialog dialog,TvXrayStore store,TextView status,View[] controls,
                                       java.util.function.BooleanSupplier active,java.util.function.BooleanSupplier ready,
                                       java.util.function.Supplier<TvXrayStore.Value> readDraft,Runnable proceed,PinPrompt prompt) {
        TvXrayStore.Value draft;
        try { draft = readDraft.get(); }
        catch (IllegalArgumentException invalid) { proceed.run(); return; } // existing validation and message
        if (!DraftInput.consistentPin(draft.link(),draft.pin())) {
            status.setText("連結中的憑證指紋與手動輸入不一致或格式有誤。請向管理者核對；未儲存、未連線。");
            return;
        }
        if (draft.pin().isEmpty()) { proceed.run(); return; }
        var operation = EPOCH.begin(editor);
        if (operation == null) return;
        setEnabled(false,dialog,controls);
        STORE.execute(() -> {
            if (!EPOCH.current(operation)) return;
            var prior = store.read();
            boolean sameShare = prior.state() == TvXrayStore.State.READY
                    && DraftInput.sameShare(prior.value().link(), draft.link());
            boolean reviewed = sameShare && draft.pin().equalsIgnoreCase(prior.value().pin());
            boolean resetRequired = sameShare && DraftInput.needsPinReset(
                    prior.value().link(), prior.value().pin(), draft.link(), draft.pin());
            MAIN.post(() -> {
                if (!EPOCH.current(operation)) return;
                if (!ready.getAsBoolean() || !matchesDraft(draft,readDraft)) {
                    finishPinReview(operation,dialog,status,controls,"草稿或畫面已變更，尚未儲存。");
                } else if (prior.clearPending()) {
                    finishPinReview(operation,dialog,status,controls,"上次清除未完成。請先選「全部清除」再儲存。");
                } else if (resetRequired) {
                    finishPinReview(operation,dialog,status,controls,"已儲存的指紋不會直接被替換；請先確認清除舊指紋。");
                } else if (reviewed) {
                    proceed.run();
                } else {
                    var decided = new java.util.concurrent.atomic.AtomicBoolean();
                    prompt.show(draft.pin(), () -> {
                        if (!decided.compareAndSet(false,true) || !EPOCH.current(operation)) return;
                        if (active.getAsBoolean() && matchesDraft(draft,readDraft)) proceed.run();
                        else finishPinReview(operation,dialog,status,controls,"草稿或畫面已變更，尚未儲存。");
                    }, () -> {
                        if (decided.compareAndSet(false,true))
                            finishPinReview(operation,dialog,status,controls,"未確認指紋；原設定未變更。");
                    });
                }
            });
        });
    }

    private static boolean matchesDraft(TvXrayStore.Value draft,java.util.function.Supplier<TvXrayStore.Value> read) {
        try { return draft.equals(read.get()); }
        catch (IllegalArgumentException invalid) { return false; }
    }

    private static void finishPinReview(SettingsEpoch.Operation operation,AlertDialog dialog,TextView status,View[] controls,String message) {
        if (!EPOCH.current(operation) || !dialog.isShowing()) return;
        status.setText(message);
        setEnabled(true,dialog,controls);
    }

    private static void showPinReview(Activity host,AlertDialog[] showing,String pin,boolean measure,Runnable accept,Runnable decline) {
        var chosen = new java.util.concurrent.atomic.AtomicBoolean();
        AlertDialog review = new AlertDialog.Builder(host)
                .setTitle("核對憑證 SHA-256")
                .setMessage(pinReviewMessage(pin))
                .setNegativeButton("取消",null)
                .setPositiveButton(measure ? "已核對，僅測試一次" : "已核對，繼續儲存",null)
                .create();
        showing[0] = review;
        review.setOnShowListener(d -> {
            review.getButton(AlertDialog.BUTTON_NEGATIVE).requestFocus();
            review.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
                if (!review.isShowing() || !v.hasWindowFocus()) return;
                chosen.set(true);
                review.dismiss();
                accept.run();
            });
        });
        review.setOnDismissListener(d -> {
            if (showing[0] == review) showing[0] = null;
            if (!chosen.get()) decline.run();
        });
        try { review.show(); }
        catch (android.view.WindowManager.BadTokenException detached) {
            if (showing[0] == review) showing[0] = null;
            decline.run();
        }
    }

    private static String pinReviewMessage(String pin) {
        return "請用管理者提供的 SHA-256 核對。此畫面未連線，也未驗證伺服器。\n\n"
                + pin.substring(0,16) + "\n" + pin.substring(16,32) + "\n"
                + pin.substring(32,48) + "\n" + pin.substring(48);
    }

    private static void checkDraft(boolean save,SettingsEpoch.Editor editor,AlertDialog dialog,Activity host,TvXrayStore store,
                                   TextView status,View[] controls,EditText link,EditText pin,EditText groups,EditText channels,
                                   CheckBox builtin,CheckBox udp,CheckBox fragment) {
        if (!editorVisible(host, dialog)) return;
        TvXrayStore.Value snapshot;
        try {
            snapshot=readDraft(link,pin,groups,channels,builtin,udp,fragment);
        } catch(IllegalArgumentException rejected) {
            status.setText("請確認單條分享連結與 SHA-256 格式；舊設定未變更。");
            return;
        }
        if (!DraftInput.consistentPin(snapshot.link(),snapshot.pin())) {
            status.setText("連結中的憑證指紋與手動輸入不一致或格式有誤。請向管理者核對；未儲存、未連線。");
            return;
        }
        var operation=EPOCH.begin(editor);
        if(operation==null) return;
        setEnabled(false,dialog,controls);
        status.setText("正在離線驗證草稿…");
        STORE.execute(() -> {
            if(!EPOCH.current(operation)) return;
            boolean guidePin=false;
            String message;
            try {
                new ChannelRules(snapshot.groups(),snapshot.channels(),snapshot.builtin());
                String bridgeLink=DraftInput.bridgeShare(snapshot.link());
                boolean needsTrust=TvDraftVerifier.check(host,bridgeLink,snapshot.pin(),snapshot.udp(),snapshot.fragment());
                if (save && needsTrust && keepPreviousUntilTrusted(host,store,snapshot)) {
                    message="尚未確認憑證指紋。草稿保留在這裡，確認後再儲存；原設定未變更。";
                } else {
                    if (save && !EPOCH.commit(operation,() -> store.saveValidated(snapshot))) return;
                    if (save) message=needsTrust ? "已儲存；先確認正確的 SHA-256 指紋才能使用。"
                            : "已儲存；尚未驗證實際播放。";
                    else message=needsTrust ? "草稿格式有效，但尚未確認憑證；沒有儲存或連線。"
                            : "草稿格式有效；沒有儲存或連線。";
                }
                guidePin=needsTrust && snapshot.pin().isEmpty();
            } catch(TvDraftVerifier.Unavailable unavailable) {
                message="原生驗證服務未回應或已中斷；未儲存，請保留草稿。";
            } catch(TvXrayStore.ClearPending rejected) {
                message="上次清除未完成。請先選「全部清除」再儲存。";
            } catch(TvXrayStore.PinResetRequired rejected) {
                message="已儲存的指紋不會直接被替換；請先確認清除舊指紋。";
            } catch(Exception | LinkageError rejected) {
                message=save ? "設定無法驗證或儲存；請回到設定確認目前狀態。"
                        : "草稿未通過離線驗證；沒有儲存或連線。";
            }
            String show=message;
            boolean needsInput=guidePin;
            MAIN.post(() -> {
                if(!EPOCH.current(operation) || !editorVisible(host, dialog)) return;
                status.setText(show);
                setEnabled(true,dialog,controls);
                // Only a successful offline trust check can guide the current editor.
                // Never fetch a certificate or turn the next OK into consent.
                if (needsInput && link.hasWindowFocus() && matchesDraft(snapshot,
                        () -> readDraft(link,pin,groups,channels,builtin,udp,fragment))) {
                    pin.requestFocus();
                    pin.setError("請向管理者取得憑證 SHA-256，輸入 64 位十六進位字元，再選「儲存」核對。無法確認請關閉，勿連線。");
                }
            });
        });
    }

    private static void measureDraft(boolean foreground, Measurement test, SettingsEpoch.Editor editor, AlertDialog dialog, Activity host,
                                     TvXrayStore store, TextView status, View[] controls, EditText link, EditText pin,
                                     CheckBox udp, CheckBox fragment) {
        // The initiating click and the approval button each require their own
        // focused window. The editor may still be regaining focus after dismiss.
        if (!foreground || !editorVisible(host, dialog)) return;
        String share, fingerprint;
        try {
            share = DraftInput.singleShare(link.getText());
            fingerprint = DraftInput.fingerprint(pin.getText().toString());
        } catch (IllegalArgumentException invalid) {
            status.setText("請確認單條分享連結與 SHA-256 格式；尚未連線。");
            return;
        }
        if (!DraftInput.consistentPin(share,fingerprint)) {
            status.setText("連結中的憑證指紋與手動輸入不一致或格式有誤。請向管理者核對；未儲存、未連線。");
            return;
        }
        boolean useUdp = udp.isChecked(), useFragment = fragment.isChecked();
        var operation = EPOCH.measure(editor, test::cancel);
        if (operation == null) return;
        setEnabled(false, dialog, controls);
        status.setText("正在測試 www.gstatic.com，請求上限 10 秒。按「關閉」可取消。");
        STORE.execute(() -> {
            if (!EPOCH.current(operation)) return;
            String message;
            try {
                var previous = store.read();
                String input = DraftInput.bridgeShare(share);
                if (test.cancelled()) {
                    message = "已取消連線測試。";
                } else if (previous.state() == TvXrayStore.State.DAMAGED) {
                    message = "請先修復或清除損壞的設定；尚未連線。";
                } else if (previous.state() == TvXrayStore.State.READY && DraftInput.needsPinReset(
                        previous.value().link(), previous.value().pin(), share, fingerprint)) {
                    message = "請先確認清除舊指紋；尚未連線。";
                } else if (TvDraftVerifier.needsTrust(host,input,fingerprint)) {
                    message = "尚未確認憑證；尚未連線。";
                } else {
                    long ms = test.measure(input, fingerprint, useUdp, useFragment);
                    if (ms < 0) throw new IllegalStateException("MISSING_MEASUREMENT");
                    message = "www.gstatic.com 回應 HTTPS 204：" + (ms == 0 ? "<1" : ms)
                            + " 毫秒。僅代表該站；不保證能播放，未儲存。";
                }
            } catch (TvDraftVerifier.Unavailable unavailable) {
                message = "原生驗證服務未回應或已中斷；尚未連線，未儲存。";
            } catch (java.io.InterruptedIOException timeout) {
                message = "www.gstatic.com 連線測試逾時；未儲存。";
            } catch (Exception | LinkageError rejected) {
                message = "www.gstatic.com 連線測試未通過；不代表所有片源都無法播放，未儲存。";
            }
            String result = message;
            MAIN.post(() -> {
                if (!EPOCH.current(operation)) return;
                EPOCH.finishMeasurement(operation);
                if (!editorVisible(host, dialog)) return;
                boolean unchanged;
                try {
                    unchanged = share.equals(DraftInput.singleShare(link.getText()))
                            && fingerprint.equals(DraftInput.fingerprint(pin.getText().toString()))
                            && useUdp == udp.isChecked() && useFragment == fragment.isChecked();
                } catch (IllegalArgumentException edited) { unchanged = false; }
                status.setText(test.cancelled() ? "已取消連線測試。" : unchanged ? result : "草稿已變更，請重新測試。");
                setEnabled(true, dialog, controls);
            });
        });
    }

    private static boolean keepPreviousUntilTrusted(Activity host,TvXrayStore store,TvXrayStore.Value draft) throws Exception {
        // All preference mutations use this same STORE executor. Neither a native
        // receipt nor this read writes a profile; the exact editor still owns commit.
        var previous=store.read();
        if (previous.state()!=TvXrayStore.State.READY) return false;
        var saved=previous.value();
        // Leave the store's existing, separately confirmed reset rule in charge for this share.
        if (DraftInput.needsPinReset(saved.link(),saved.pin(),draft.link(),draft.pin())) return false;
        // Offline trust eligibility only, not a claim that the prior endpoint can be reached.
        return !TvDraftVerifier.needsTrust(host,DraftInput.bridgeShare(saved.link()),saved.pin());
    }

    private static void clear(SettingsEpoch.Editor editor,AlertDialog dialog,Activity host,TvXrayStore store,
                              TextView status,View[] controls,boolean all,EditText link,EditText pin,EditText groups,EditText channels,
                              CheckBox builtin,CheckBox udp,CheckBox fragment) {
        if (!editorVisible(host, dialog)) return;
        var operation=EPOCH.begin(editor);
        if(operation==null) return;
        setEnabled(false,dialog,controls);
        STORE.execute(() -> {
            boolean[] changed={false};
            boolean accepted;
            try {
                accepted=EPOCH.commit(operation,() -> {
                    if(all) {store.clear();changed[0]=true;}
                    else changed[0]=store.resetVerifiedFingerprint();
                });
            } catch(Exception | LinkageError rejected) {accepted=false;}
            boolean result=accepted;
            MAIN.post(() -> {
                if(!EPOCH.current(operation) || !editorVisible(host, dialog)) return;
                if(result && changed[0]) {
                    pin.setText("");
                    if(all) {
                        link.setText("");groups.setText("");channels.setText("");
                        builtin.setChecked(false);udp.setChecked(false);fragment.setChecked(false);
                    }
                }
                status.setText(!result ? "清除未確認，請重試。"
                        : all ? "已全部清除。"
                        : changed[0] ? "手動指紋已清除；連結與其他設定保留。"
                        : "沒有可清除的已儲存手動指紋。");
                setEnabled(true,dialog,controls);
            });
        });
    }

    private static Button button(Activity host,LinearLayout form,String title) {
        Button button=new Button(host);
        button.setText(title);
        form.addView(button);
        return button;
    }

    private static EditText field(Activity host, LinearLayout form, TextView status, String title, String value, int length, boolean hide) {
        TextView label = new TextView(host);
        label.setText(title);
        form.addView(label);
        EditText field = new EditText(host);
        field.setSingleLine(hide);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                | (hide ? InputType.TYPE_TEXT_VARIATION_PASSWORD : InputType.TYPE_TEXT_FLAG_MULTI_LINE));
        field.setSaveEnabled(false);
        if (android.os.Build.VERSION.SDK_INT >= 26) field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        // A single-line EditText can install its own shorter LengthFilter.
        // Restore the verified stored text intact before limiting new edits.
        field.setFilters(new InputFilter[0]);
        field.setText(value);
        // A prefix can itself be valid (e.g. the first 64 digits of a longer
        // fingerprint). Refuse the entire edit, including selection replacement.
        field.setFilters(new InputFilter[]{(source, start, end, dest, from, to) -> {
            int room = length - (dest.length() - (to - from));
            if (start == end || end - start <= room) return null;
            // A copied full field can include a line ending or surrounding spaces.
            // Only the whole validated value may replace it; never trim a partial edit.
            if (hide && from == 0 && to == dest.length() && end - start <= 2 * length) {
                CharSequence whole = source.subSequence(start, end);
                try {
                    if (length == DraftInput.LIMIT) return DraftInput.singleShare(whole);
                    if (length == 64) {
                        String normalized = DraftInput.fingerprint(whole.toString());
                        if (!normalized.isEmpty()) return normalized;
                    }
                } catch (IllegalArgumentException ignored) {
                    // Keep the existing selection and report the rejected paste.
                }
            }
            status.setText(title + "內容過長，本次輸入未套用。");
            return dest.subSequence(from, to);
        }});
        form.addView(field);
        return field;
    }

    private static CheckBox option(Activity host, LinearLayout form, String label, boolean current) {
        CheckBox box = new CheckBox(host);
        box.setText(label);
        box.setChecked(current);
        box.setFocusable(true);
        form.addView(box);
        return box;
    }

    private static void setEnabled(boolean enabled, AlertDialog dialog, View... controls) {
        for (View control : controls) control.setEnabled(enabled);
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(enabled);
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setEnabled(enabled);
    }
}
