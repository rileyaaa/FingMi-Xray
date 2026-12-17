package org.fingmi593.bridgecallproof;

import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;

/** Test-only: fixed offline vectors against the installed TV app's own class loader. */
public final class BridgeCallProbe extends Instrumentation {
    static final String TARGET = "com.fongmi.android.tv";
    static final String BRIDGE = "com.fingmi593.bridge.Bridge";
    static final String SHARE = "trojan://fake+password@example.invalid:443";
    String mode;
    public void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        mode = bundle == null ? null : bundle.getString("mode");
        start();
    }
    void phase(String value) {
        Bundle status = new Bundle();
        status.putString("phase", value);
        sendStatus(1, status);
    }
    public void onStart() {
        String result = "REFUSED";
        try {
            if (!java.util.Set.of("INIT", "VERSION", "CHECK", "TRUST").contains(mode)) throw new IllegalArgumentException();
            var context = getTargetContext();
            var info = context.getPackageManager().getPackageInfo(TARGET, 0);
            if (!TARGET.equals(context.getPackageName()) || info.versionCode != 593 || !"5.9.3".equals(info.versionName))
                throw new IllegalArgumentException();
            ClassLoader loader=context.getClassLoader();
            phase("RESOLVE_ENTER");
            Class<?> bridge=Class.forName(BRIDGE,false,loader);
            if(bridge.getClassLoader()!=loader) throw new IllegalStateException();
            phase("RESOLVE_RETURN");
            phase("SEQ_ENTER");
            Class<?> seq=Class.forName("go.Seq",true,loader);
            if(seq.getClassLoader()!=loader) throw new IllegalStateException();
            phase("SEQ_RETURN");
            phase("INIT_ENTER");
            if(Class.forName(BRIDGE,true,loader)!=bridge) throw new IllegalStateException();
            phase("INIT_RETURN");
            if("VERSION".equals(mode)){
                Method version=bridge.getMethod("version");
                phase("VERSION_ENTER");
                Object value=version.invoke(null);
                if(!(value instanceof String v)||v.trim().isEmpty()||v.length()>128)throw new IllegalStateException();
                phase("VERSION_RETURN");
            } else if ("CHECK".equals(mode)) {
                Method check = bridge.getMethod("checkOptions", String.class, String.class, boolean.class, boolean.class);
                phase("CHECK_ENTER");
                check.invoke(null, SHARE, "", false, false);
                phase("CHECK_RETURN");
            } else if ("TRUST".equals(mode)) {
                Method trust = bridge.getMethod("needsCertificateTrust", String.class, String.class);
                phase("TRUST_ENTER");
                Object value = trust.invoke(null, SHARE, "");
                if (!Boolean.FALSE.equals(value)) throw new IllegalStateException();
                phase("TRUST_RETURN_NOT_REQUIRED");
            }
            result = "VERIFIED";
        } catch (InvocationTargetException error) {
            result = "TARGET_EXCEPTION";
        } catch(ClassNotFoundException | NoSuchMethodException error){
            result="BINDING_UNAVAILABLE";
        } catch (LinkageError error) {
            result = "LINKAGE_ERROR";
        } catch (Throwable error) {
            result = "REFUSED";
        }
        Bundle out = new Bundle();
        out.putString("result", result);
        finish("VERIFIED".equals(result) ? Activity.RESULT_OK : Activity.RESULT_CANCELED, out);
    }
}
