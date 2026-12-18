package org.fingmi593.wholeproof;

import java.util.Set;

/** Semantic empty state; a known placeholder string alone is not enough. */
final class StorageHint {
    private static final Set<String> HINTS=Set.of("Please enter the config…","請輸入配置…","请输入配置…");
    static boolean empty(boolean showing,CharSequence hint,CharSequence actual) {
        if(!showing||hint==null)return false;
        String exact=hint.toString();
        return HINTS.contains(exact)&&(actual==null||actual.length()==0||exact.contentEquals(actual));
    }
}
