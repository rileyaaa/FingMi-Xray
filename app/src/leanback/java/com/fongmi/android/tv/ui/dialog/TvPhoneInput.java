// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.ui.dialog;

import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Bitmap;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import androidx.fragment.app.FragmentActivity;

import com.fingmi593.policy.PhoneDraft;
import com.fingmi593.tv.TvXraySettings;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.fongmi.android.tv.utils.QRCode;

import java.io.IOException;
import java.net.Inet4Address;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** One TV settings owner. The transient HTTP listener never sees the store or current values. */
public final class TvPhoneInput implements TvXraySettings.PhoneInput {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final ExecutorService IO = Executors.newSingleThreadExecutor();
    private static final String GONE = "傳送已取消或逾時，草稿未變更。";
    private static final String NO_LAN = "請連上同一個信任的 Wi-Fi 或有線區域網路，再重新掃碼。";
    private final FragmentActivity host;
    private Session current;

    public TvPhoneInput(FragmentActivity host) { this.host = host; }

    @Override public void show(PhoneDraft.Kind kind, PhoneDraft draft, Runnable confirm) {
        cancel();
        Session session = current = new Session(kind, draft, confirm);
        try {
            // Permission UI may suspend or never return a callback. The window's
            // single deadline covers permission, transfer and TV review together.
            MAIN.postDelayed(session.deadline, draft.remainingMs(SystemClock.elapsedRealtime()));
            PermissionUtil.requestLocalNetwork(host, granted -> {
                if (session != current) {
                    if (granted && current == null && !host.isFinishing() && !host.isDestroyed())
                        tell("已允許區域網路。請再按一次手機傳送。");
                    return;
                }
                if (!granted) session.end("區域網路權限未開啟，草稿未變更。");
                else session.open();
            });
        } catch (RuntimeException unavailable) {
            session.end(NO_LAN);
        }
    }

    @Override public boolean isOpen() { return current != null; }

    @Override public void cancel() {
        if (current != null) current.end(null);
    }

    private void tell(String message) { Toast.makeText(host, message, Toast.LENGTH_LONG).show(); }

    // Local addresses only, on the actual default network. Never follow a switch to another network.
    private record Lan(Network network, String device, Inet4Address ip, int prefix, Inet4Address gateway) {
        static Lan read(ConnectivityManager manager) {
            Network network = manager.getActiveNetwork();
            if (network == null) return null;
            NetworkCapabilities caps = manager.getNetworkCapabilities(network);
            LinkProperties props = manager.getLinkProperties(network);
            if (!allowed(caps)) return null;
            Lan result = from(network, props);
            return network.equals(manager.getActiveNetwork()) ? result : null;
        }

        static boolean allowed(NetworkCapabilities caps) {
            return caps != null && !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                    && !caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)
                    && (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    || caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET));
        }

        static Lan from(Network network, LinkProperties props) {
            if (props == null || props.getInterfaceName() == null) return null;
            Inet4Address gateway = null;
            for (var route : props.getRoutes())
                if (route.isDefaultRoute() && route.getGateway() instanceof Inet4Address v4) gateway = v4;
            for (var local : props.getLinkAddresses()) {
                if (local.getAddress() instanceof Inet4Address ip && PhoneTransfer.usable(ip, local.getPrefixLength()))
                    return new Lan(network, props.getInterfaceName(), ip, local.getPrefixLength(), gateway);
            }
            return null;
        }
    }

    private final class Session {
        final PhoneDraft.Kind kind;
        final PhoneDraft draft;
        final Runnable confirm;
        final Runnable deadline = () -> end(GONE);
        private ConnectivityManager manager;
        private PowerManager power;
        private Lan lan;
        private volatile boolean open;
        private boolean watching, listening;
        private AlertDialog dialog;
        private ImageView image;
        private int qrDp;
        private TextView prompt;
        private PhoneTransfer server;

        Session(PhoneDraft.Kind kind, PhoneDraft draft, Runnable confirm) {
            this.kind = kind;
            this.draft = draft;
            this.confirm = confirm;
        }

        private final BroadcastReceiver screen = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                if (Intent.ACTION_SCREEN_OFF.equals(intent.getAction())) end(null);
            }
        };
        private final ConnectivityManager.NetworkCallback changes = new ConnectivityManager.NetworkCallback() {
            @Override public void onLost(Network network) { if (network.equals(lan.network())) changed(true); }
            @Override public void onAvailable(Network network) { changed(!network.equals(lan.network())); }
            // Compare the event itself before posting. A quick switch back must not
            // revive this QR while the main thread is processing other callbacks.
            @Override public void onLinkPropertiesChanged(Network network, LinkProperties props) {
                changed(!lan.equals(Lan.from(network, props)));
            }
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                changed(!network.equals(lan.network()) || !Lan.allowed(caps));
            }

            private void changed(boolean lost) {
                if (lost) {
                    open = false;
                    draft.cancel();
                }
                MAIN.post(() -> { if (current == Session.this && !attached()) end(NO_LAN); });
            }
        };

        boolean attached() {
            try {
                return open && power != null && power.isInteractive() && lan.equals(Lan.read(manager))
                        && draft.active(SystemClock.elapsedRealtime()) && open;
            } catch (RuntimeException unavailable) {
                return false;
            }
        }

        void open() {
            if (host.isFinishing() || host.isDestroyed() || !draft.active(SystemClock.elapsedRealtime())) {
                end(GONE);
                return;
            }
            try {
                manager = host.getSystemService(ConnectivityManager.class);
                power = host.getSystemService(PowerManager.class);
                lan = Lan.read(manager);
                if (lan == null) { end(NO_LAN); return; }
                open = true;
                manager.registerDefaultNetworkCallback(changes);
                watching = true;
                IntentFilter filter = new IntentFilter(Intent.ACTION_SCREEN_OFF);
                if (Build.VERSION.SDK_INT >= 33) host.registerReceiver(screen, filter, Context.RECEIVER_NOT_EXPORTED);
                else host.registerReceiver(screen, filter);
                listening = true;
                if (!attached()) { end(NO_LAN); return; }
                buildDialog();
                IO.execute(this::start);
            } catch (RuntimeException unavailable) { end(NO_LAN); }
        }

        void buildDialog() {
            LinearLayout panel = new LinearLayout(host);
            panel.setOrientation(LinearLayout.VERTICAL);
            panel.setGravity(Gravity.CENTER_HORIZONTAL);
            var metrics = host.getResources().getDisplayMetrics();
            int pad = (int) (20 * metrics.density);
            panel.setPadding(pad, 0, pad, 0);
            prompt = new TextView(host);
            prompt.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            prompt.setText("準備手機傳送…");
            panel.addView(prompt);
            image = new ImageView(host);
            qrDp = Math.max(1, Math.min(QRCode.DEFAULT_SIZE, (int) (metrics.heightPixels * 0.4f / metrics.density)));
            int width = (int) (qrDp * metrics.density);
            panel.addView(image, width, width);
            image.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                @Override public void onViewAttachedToWindow(View view) {}
                @Override public void onViewDetachedFromWindow(View view) { dialog = null; end(null); }
            });
            dialog = new AlertDialog.Builder(host)
                    .setTitle(kind == PhoneDraft.Kind.SHARE ? "手機傳送分享連結" : "手機傳送直播規則")
                    .setView(panel).setNegativeButton("取消", null).setPositiveButton("確認帶入", null).create();
            dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
            dialog.setOnDismissListener(d -> end(null));
            dialog.show();
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(false);
            dialog.getButton(AlertDialog.BUTTON_NEGATIVE).requestFocus();
        }

        // Serial worker: a cancelled bind cannot outlive its editor or close the next listener.
        void start() {
            if (!attached()) { MAIN.post(() -> end(NO_LAN)); return; }
            PhoneTransfer candidate = new PhoneTransfer(lan.ip(), lan.prefix(), kind, draft,
                    SystemClock::elapsedRealtime, this::attached, () -> MAIN.post(this::review));
            try {
                candidate.start(5000, true);
                Bitmap code = QRCode.getWhiteBitmap(candidate.qr(), qrDp, 4);
                if (code != null && attached() && MAIN.post(() -> ready(candidate, code))) return;
            } catch (IOException | RuntimeException unavailable) {
                // No credentials or pairing address in diagnostics.
            }
            candidate.stop();
            MAIN.post(() -> end(NO_LAN));
        }

        void ready(PhoneTransfer candidate, Bitmap code) {
            if (current != this || !attached() || !dialog.isShowing()) {
                IO.execute(candidate::stop);
                end(NO_LAN);
                return;
            }
            server = candidate;
            prompt.setText("請用手機掃碼，3 分鐘內送出並確認。僅限信任的區域網路，HTTP 未加密。");
            image.setImageBitmap(code);
        }

        void review() {
            if (current != this || !attached() || !dialog.isShowing()) { end(GONE); return; }
            stopListening();
            image.setImageDrawable(null);
            image.setVisibility(View.GONE);
            String message = switch (draft.review(SystemClock.elapsedRealtime())) {
                case SHARE -> "要用手機傳來的分享連結取代目前草稿嗎？";
                case RULES -> "要取代目前的直播分組和頻道草稿嗎？";
                case CLEAR_GROUPS -> "要清空分組，並取代頻道草稿嗎？";
                case CLEAR_CHANNELS -> "要取代分組，並清空頻道草稿嗎？";
                case CLEAR_BOTH -> "要清空分組和頻道兩欄草稿嗎？";
                case NONE -> null;
            };
            if (message == null) { end(GONE); return; }
            prompt.setText(message + " 確認後還需要另按「儲存」。");
            var apply = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
            apply.setEnabled(true);
            apply.setOnClickListener(v -> {
                if (current != this || !dialog.isShowing() || !v.hasWindowFocus() || !attached()) {
                    end(GONE);
                    return;
                }
                try { confirm.run(); }
                finally { end(null); }
            });
        }

        private void stopListening() {
            PhoneTransfer old = server;
            server = null;
            if (old != null) IO.execute(old::stop);
        }

        void end(String reason) {
            if (current != this) return;
            current = null;
            open = false;
            draft.cancel();
            MAIN.removeCallbacks(deadline);
            stopListening();
            if (watching) {
                try { manager.unregisterNetworkCallback(changes); } catch (RuntimeException ignored) {}
            }
            if (listening) {
                try { host.unregisterReceiver(screen); } catch (RuntimeException ignored) {}
            }
            if (image != null) image.setImageDrawable(null);
            if (dialog != null && dialog.isShowing()) dialog.dismiss();
            if (reason != null && !host.isFinishing() && !host.isDestroyed()) tell(reason);
        }
    }
}
