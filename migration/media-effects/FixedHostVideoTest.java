package fingmi.audit;

import static org.junit.Assert.*;
import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.lang.reflect.InvocationTargetException;
import java.nio.charset.StandardCharsets;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/**
 * Runs the actual, separately compiled JDK21 fixed TV host classes with the
 * real same-source Media3 module implementations and Android JVM framework.
 * The only playback boundary double is the host contract's message sink.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class FixedHostVideoTest {
    @Test public void profilesAndPausedRedrawUseRealEffectSnapshots() throws Throwable {
        PrintStream previous = System.out;
        ByteArrayOutputStream captured = new ByteArrayOutputStream();
        try (PrintStream output = new PrintStream(captured, true, "UTF-8")) {
            System.setOut(output);
            try {
                Class<?> contract = Class.forName("com.fongmi.android.tv.player.effect.video.HostVideoContract");
                contract.getMethod("main", String[].class).invoke(null, (Object)new String[0]);
            } catch (InvocationTargetException e) {
                throw e.getCause();
            } finally {
                System.setOut(previous);
            }
        }
        String text = new String(captured.toByteArray(), StandardCharsets.UTF_8);
        String label = null;
        for (String line : text.split("\\R")) {
            if (line.matches("PASS_FIXED_TV_VIDEO_PROFILE_AND_LIVE_CONTROLLER [1-9][0-9]* PLAYER_MESSAGE_BOUNDARY_DOUBLE_NO_DEVICE")) {
                assertNull("duplicate contract result", label);
                label = line;
            }
        }
        assertNotNull("missing actual host contract result", label);
        assertTrue(Integer.parseInt(label.split(" ")[1]) >= 300);
        System.out.println(label);
    }
}
