/*
 * Copyright (C) 2026 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
package androidx.media3.exoplayer.libass;

import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.NoSampleRenderer;

/** No-sample renderer that translates ExoPlayer renderer time into media subtitle time. */
@UnstableApi
/* package */ final class LibassClockRenderer extends NoSampleRenderer {

  /** Receives the current media subtitle position in microseconds. */
  public interface Listener {
    void onPositionUs(long positionUs);
  }

  private final Listener listener;
  private long rendererPositionUs;
  private long rendererOffsetUs;

  public LibassClockRenderer(Listener listener) {
    this.listener = listener;
  }

  @Override
  public String getName() {
    return "LibassClockRenderer";
  }

  @Override
  public void render(long positionUs, long elapsedRealtimeUs) {
    rendererPositionUs = positionUs;
    notifyPosition();
  }

  @Override
  protected void onRendererOffsetChanged(long offsetUs) {
    rendererOffsetUs = offsetUs;
  }

  @Override
  protected void onPositionReset(long positionUs, boolean joining, boolean sampleStreamIsResetToKeyFrame) {
    rendererPositionUs = positionUs;
    notifyPosition();
  }

  private void notifyPosition() {
    listener.onPositionUs(Math.max(0, rendererPositionUs - rendererOffsetUs));
  }
}
