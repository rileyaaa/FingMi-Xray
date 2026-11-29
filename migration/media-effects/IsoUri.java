/*
 * Copyright (C) 2016 The Android Open Source Project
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
/*
 * SPDX-License-Identifier: Apache-2.0
 * Source-compatible edition selector for the fixed FongMi/media ISO producer
 * 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d, IsoMediaSource.java
 * (blob e126d2897a460eb5ad92bdd6696430993cddb8f9).
 * Parser logic is moved from that Apache-licensed source without semantic
 * changes; the writer is the inverse used by fixed TV MediaItemFactory.
 */
package androidx.media3.datasource;

import android.net.Uri;
import androidx.media3.common.C;
import java.util.Objects;

/** URI edition selector. The producer's whole-fragment grammar is edition=N. */
public final class IsoUri {
    private static final String EDITION_FRAGMENT_PREFIX = "edition=";

    private IsoUri() {}

    public static Uri withEditionIndex(Uri uri, int index) {
        Objects.requireNonNull(uri);
        // The fixed host never calls this with INDEX_UNSET. Preserve the URI
        // verbatim when no new selection is requested.
        if (index == C.INDEX_UNSET) return uri;
        if (index < 0) throw new IllegalArgumentException("Negative ISO edition");
        if (!uri.isHierarchical()) throw new IllegalArgumentException("Opaque ISO URI");
        // The pre-existing producer consumes the whole fragment. Do not append
        // a second fragment, mutate the encoded query/path, or add a query param.
        return uri.buildUpon().encodedFragment(EDITION_FRAGMENT_PREFIX + index).build();
    }

    public static int parseEditionIndex(Uri uri) {
        return parseEditionFragment(uri.getFragment());
    }

    // The same producer grammar, separated from Android Uri access so the
    // real parser can also be checked on a plain JVM. Uri/Factory integration
    // still requires the original Android/Robolectric test.
    static int parseEditionFragment(String fragment) {
        if (fragment != null && fragment.startsWith(EDITION_FRAGMENT_PREFIX)) {
            try {
                return Integer.parseInt(fragment.substring(EDITION_FRAGMENT_PREFIX.length()));
            } catch (NumberFormatException ignored) {
            }
        }
        return C.INDEX_UNSET;
    }
}
