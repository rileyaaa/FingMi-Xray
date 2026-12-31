package org.fingmi593.p10atlas;
import android.app.Activity;
import android.os.Bundle;
/** Inert second own option; never chosen by the case, never opens input. */
public final class UnusedActivity extends Activity {
    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        setResult(RESULT_CANCELED);
        finish();
    }
}
