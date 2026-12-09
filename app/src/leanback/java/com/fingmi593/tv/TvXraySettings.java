package com.fingmi593.tv;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Handler;
import android.os.Looper;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import com.fingmi593.bridge.Bridge;
import com.fingmi593.policy.ChannelRules;
import com.fingmi593.policy.SettingsEpoch;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Compact Leanback entry. Draft editing is independent from playback configuration. */
public final class TvXraySettings {
    private static final ExecutorService STORE = Executors.newSingleThreadExecutor();
    private static final SettingsEpoch EPOCH = new SettingsEpoch();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private TvXraySettings() {}

    public static void open(Activity host) {
        var editor = EPOCH.openEditor();
        TvXrayStore store = new TvXrayStore(host);
        TvXrayStore.Read initial = store.read();
        TvXrayStore.Value current = initial.value();

        LinearLayout form = new LinearLayout(host);
        form.setOrientation(LinearLayout.VERTICAL);
        int dp = (int) (24 * host.getResources().getDisplayMetrics().density);
        form.setPadding(dp, 0, dp, 0);
        EditText link = field(host, form, "Xray 分享連結", current.link(), 16384, true);
        EditText pin = field(host, form, "已確認的憑證 SHA-256（舊節點需要時）", current.pin(), 64, true);
        EditText groups = field(host, form, "直播自訂分組", current.groups(), 4096, false);
        EditText channels = field(host, form, "直播自訂頻道", current.channels(), 4096, false);
        CheckBox builtin = option(host, form, "使用內建清單", current.builtin());
        CheckBox udp = option(host, form, "支援 UDP", current.udp());
        CheckBox fragment = option(host, form, "TLS 分段", current.fragment());
        TextView status = new TextView(host);
        status.setText(switch(initial.state()) {
            case ABSENT -> "尚未儲存設定。";
            case READY -> "已有設定；尚未驗證實際播放。";
            case DAMAGED -> "設定無法讀取，可清除或用有效設定取代。";
        });
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        form.addView(status);
        ScrollView scroll = new ScrollView(host);
        scroll.addView(form);
        AlertDialog dlg = new AlertDialog.Builder(host).setTitle("Xray").setView(scroll)
                .setPositiveButton("儲存", null)
                .setNegativeButton("關閉", null)
                .setNeutralButton("清除", null)
                .create();
        dlg.setOnDismissListener(dialog -> EPOCH.close(editor));
        dlg.setOnShowListener(e -> {
            dlg.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
                TvXrayStore.Value snapshot = new TvXrayStore.Value(link.getText().toString().trim(), pin.getText().toString().trim(),
                        groups.getText().toString(), channels.getText().toString(), builtin.isChecked(), udp.isChecked(), fragment.isChecked());
                var operation = EPOCH.begin(editor);
                if (operation == null) return;
                setEnabled(false, dlg, link, pin, groups, channels, builtin, udp, fragment);
                status.setText("正在離線驗證設定…");
                STORE.execute(() -> {
                    String outcome;
                    try {
                        new ChannelRules(snapshot.groups(), snapshot.channels(), snapshot.builtin());
                        Bridge.checkOptions(snapshot.link(), snapshot.pin(), snapshot.udp(), snapshot.fragment());
                        boolean needsTrust = Bridge.needsCertificateTrust(snapshot.link(), snapshot.pin());
                        if (!EPOCH.commit(operation, () -> store.saveValidated(snapshot))) return;
                        outcome = needsTrust ? "已儲存，但尚未確認憑證。確認正確的 SHA-256 指紋前不會播放。"
                                : "已儲存；尚未驗證實際播放。";
                    } catch (Exception | LinkageError ignored) {
                        outcome = "設定無法驗證或儲存；未確認有效的設定不會覆蓋舊值。";
                    }
                    String result = outcome;
                    MAIN.post(() -> {
                        if (!EPOCH.current(operation) || !dlg.isShowing() || host.isDestroyed()) return;
                        status.setText(result);
                        setEnabled(true, dlg, link, pin, groups, channels, builtin, udp, fragment);
                    });
                });
            });
            dlg.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v ->
                    new AlertDialog.Builder(host).setMessage("清除已儲存的連結、憑證及直播規則？")
                            .setNegativeButton("取消", null).setPositiveButton("清除", (d, w) -> {
                                var operation = EPOCH.begin(editor);
                                if (operation == null) return;
                                setEnabled(false, dlg, link, pin, groups, channels, builtin, udp, fragment);
                                STORE.execute(() -> {
                                    boolean cleared;
                                    try { cleared = EPOCH.commit(operation, store::clear); } catch (Exception | LinkageError ignored) { cleared = false; }
                                    boolean result = cleared;
                                    MAIN.post(() -> {
                                        if (!EPOCH.current(operation) || !dlg.isShowing() || host.isDestroyed()) return;
                                        if (result) {
                                            link.setText(""); pin.setText(""); groups.setText(""); channels.setText("");
                                            builtin.setChecked(false); udp.setChecked(false); fragment.setChecked(false);
                                        }
                                        status.setText(result ? "已清除。" : "清除未確認，請重試。");
                                        setEnabled(true, dlg, link, pin, groups, channels, builtin, udp, fragment);
                                    });
                                });
                            }).show());
        });
        dlg.show();
    }

    private static EditText field(Activity host, LinearLayout form, String title, String value, int length, boolean hide) {
        TextView label = new TextView(host);
        label.setText(title);
        form.addView(label);
        EditText field = new EditText(host);
        field.setSingleLine(hide);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                | (hide ? InputType.TYPE_TEXT_VARIATION_PASSWORD : InputType.TYPE_TEXT_FLAG_MULTI_LINE));
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(length)});
        field.setSaveEnabled(false);
        if (android.os.Build.VERSION.SDK_INT >= 26) field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        field.setText(value);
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
