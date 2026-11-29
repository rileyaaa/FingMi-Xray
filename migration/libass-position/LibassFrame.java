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

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Result of rendering an ASS track at one playback position. */
/* package */ final class LibassFrame {

  /** Whether the image list changed since the previous render call. */
  public final boolean changed;

  /** Images to draw when {@link #changed} is true. An empty list clears the subtitle overlay. */
  public final List<LibassImage> images;

  /* package */ LibassFrame(int change, LibassImage[] images) {
    changed = change != 0;
    this.images = images == null ? Collections.emptyList() :
        Collections.unmodifiableList(new ArrayList<>(Arrays.asList(images)));
  }
}
