// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.datasource;

import android.net.Uri;
import androidx.media3.common.C;

/** UI-only suffix. The raw URI is always retained separately by requestMetadata. */
public final class IsoUri {
    private static final String MARK = "fm593-edition=";

    private IsoUri() {}

    public static Uri withEditionSelection(Uri uri, androidx.media3.common.MediaEdition edition) {
        return edition == null ? uri : withEditionIndex(uri, edition.index);
    }

    public static Uri withEditionIndex(Uri uri, int index) {
        if (index < 0 || index > 99999) throw new IllegalArgumentException("Invalid disc index");
        return uri.buildUpon().encodedFragment(MARK + index).build();
    }

    public static int editionIndex(Uri view, Uri original) {
        if (view.equals(original)) return C.INDEX_UNSET;
        String fragment = view.getEncodedFragment();
        if (fragment != null && fragment.startsWith(MARK) && fragment.length() <= MARK.length() + 5) {
            try {
                int number = Integer.parseInt(fragment.substring(MARK.length()));
                if (number >= 0 && withEditionIndex(original, number).equals(view)) return number;
            } catch (NumberFormatException ignored) {
                // Not one of our internal selections.
            }
        }
        throw new IllegalArgumentException("Disc selection does not match the source");
    }
}
