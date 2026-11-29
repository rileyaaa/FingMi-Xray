/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.text;

import androidx.media3.common.text.CueGroup;
import androidx.media3.common.util.UnstableApi;
import java.util.Collections;

/** Internal owned output used by the actual player and its logical secondary text slot. */
@UnstableApi
public interface OwnedTextOutput extends TextOutput, OrdinaryCueDispatch.Sink<CueGroup> {
  /** Distinct from a decoder's ordinary empty cue; consumers clear delayed bitmap caches now. */
  CueGroup BOUNDARY_CLEAR = new CueGroup(Collections.emptyList(), 0);
}
