// SPDX-License-Identifier: Apache-2.0
package androidx.media3.exoplayer.trackselection;

import static org.junit.Assert.assertEquals;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

/** Real Media3 types and selector hooks; codec metadata and player callbacks remain fixtures. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class DecoderManagerTest {
  @Test public void actualMedia3DecoderPolicyAndSelectorHooks() throws Exception {
    assertEquals(32, DecoderContract.run(RuntimeEnvironment.getApplication()));
  }
}
