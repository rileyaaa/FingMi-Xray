package org.fingmi.tv598bridgecontrol;

import android.app.Activity;
import android.os.Bundle;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;

/** Test-only offline startup phases. No user data, credentials, network permission or sockets. */
public final class BridgeControl extends Activity {
    private void phase(String label) throws Exception {
        try (FileOutputStream file = openFileOutput("phases", MODE_APPEND)) {
            file.write((label + "\n").getBytes(StandardCharsets.US_ASCII));
            file.getFD().sync();
        }
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        new Thread(() -> {
            try {
                phase("SEQ_ENTER");
                go.Seq.setContext(getApplicationContext());
                phase("SEQ_RETURN");
                String version = com.fingmi593.bridge.Bridge.version();
                if (version == null || version.isBlank() || version.length() > 128) throw new IllegalStateException();
                phase("VERSION_RETURN");
                String link = "trojan://fake+password@example.invalid:443";
                com.fingmi593.bridge.Bridge.checkOptions(link, "", false, false);
                phase("OFFLINE_CHECK_RETURN");
                if (com.fingmi593.bridge.Bridge.needsCertificateTrust(link, "")) throw new IllegalStateException();
                phase("TRUST_NOT_REQUIRED");
                phase("PASS");
            } catch (Throwable failure) {
                try { phase("JAVA_FAILURE"); } catch (Exception ignored) { }
            }
        }, "BridgeControl").start();
    }
}
