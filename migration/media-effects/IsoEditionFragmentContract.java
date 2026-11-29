package androidx.media3.datasource;

import androidx.media3.common.C;

/** Calls the actual AAR parser. No Android framework method or test double. */
public final class IsoEditionFragmentContract {
    private static int checks;
    private static void check(String fragment, int expected) {
        int actual = IsoUri.parseEditionFragment(fragment);
        if (actual != expected) {
            throw new AssertionError("edition fragment #" + checks + ": expected " + expected + " got " + actual);
        }
        checks++;
    }
    public static void main(String[] args) {
        for (String fragment : new String[]{null, "", "edition", "Edition=1", "xedition=1",
                "edition=", "edition=1&foo=2", "edition=1.0", "edition= 1", "edition=1 ",
                "edition=2147483648", "edition=-2147483649", "edition=%31", "edition=++1"}) {
            check(fragment, C.INDEX_UNSET);
        }
        check("edition=-2147483648", Integer.MIN_VALUE);
        check("edition=2147483647", Integer.MAX_VALUE);
        check("edition=-2", -2);
        check("edition=-1", C.INDEX_UNSET);
        check("edition=-0", 0);
        check("edition=\uFF11\uFF12", 12);
        for (int i=0;i<=1023;i++) {
            check("edition="+i, i);
            check("edition=+00"+i, i);
            check("edition=-"+i, -i);
        }
        System.out.println("PASS_ACTUAL_ISO_FRAGMENT_GRAMMAR "+checks+" NO_ANDROID_URI_OR_DISC_FACTORY");
    }
}
