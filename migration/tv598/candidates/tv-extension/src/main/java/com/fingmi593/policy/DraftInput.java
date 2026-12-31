package com.fingmi593.policy;

import java.nio.charset.StandardCharsets;
import java.util.Locale;

/** In-memory TV editor data: never a subscription fetch, file/URI coercion, or a store action. */
public final class DraftInput {
    public static final int LIMIT = 16_384;

    private DraftInput() {}

    public static String singleShare(CharSequence input) {
        if (input == null || input.length() > LIMIT * 2) throw new IllegalArgumentException("DRAFT_SIZE");
        String text = withoutOuterSpace(input);
        if (text.isEmpty() || text.getBytes(StandardCharsets.UTF_8).length > LIMIT)
            throw new IllegalArgumentException("DRAFT_SIZE");
        int separator=text.indexOf("://");
        if (separator<=0 || separator+3>=text.length()) throw new IllegalArgumentException("DRAFT_SHARE_REQUIRED");
        String protocol=text.substring(0,separator).toLowerCase(Locale.ROOT);
        switch(protocol) {
            case "vless","vmess","trojan","ss","hy2","hysteria2" -> {}
            default -> throw new IllegalArgumentException("DRAFT_SHARE_REQUIRED");
        }
        int labelStart=text.indexOf('#',separator+3);
        int end=labelStart<0 ? text.length() : labelStart;
        if (end==separator+3) throw new IllegalArgumentException("DRAFT_SHARE_REQUIRED");
        for (int offset=0;offset<text.length();) {
            int cp=text.codePointAt(offset);
            int category=Character.getType(cp);
            if (Character.isISOControl(cp) || category==Character.SURROGATE ||
                category==Character.LINE_SEPARATOR || category==Character.PARAGRAPH_SEPARATOR ||
                (offset<end && (category==Character.FORMAT || Character.isWhitespace(cp) || Character.isSpaceChar(cp)))) {
                throw new IllegalArgumentException("DRAFT_SINGLE_SHARE_REQUIRED");
            }
            offset+=Character.charCount(cp);
        }
        return protocol+text.substring(separator);
    }

    /** For validated drafts only. Keep labels in the editor and persisted share.
     * The bridge decodes legacy VMess QR data before it removes URI fragments. */
    public static String bridgeShare(String link) {
        if (!link.startsWith("vmess://")) return link;
        int label = link.indexOf('#');
        if (label < 0) return link;
        int at = link.indexOf('@');
        return at >= 0 && at < label ? link : link.substring(0, label);
    }

    public static String fingerprint(String input) {
        String value=withoutOuterSpace(input);
        if (!value.isEmpty() && !value.matches("[0-9a-fA-F]{64}"))
            throw new IllegalArgumentException("DRAFT_BAD_FINGERPRINT");
        return value.toLowerCase(Locale.ROOT);
    }

    /** A link's pcs takes precedence in the native converter. Never confirm a
     * different manual value as if it would be used. Native validation is still required. */
    public static boolean consistentPin(String link, String pin) {
        if (link == null || pin == null) return false;
        if (pin.isEmpty()) return true;
        if (!pin.matches("[0-9a-fA-F]{64}")) return false;
        String share = identity(link);
        int start = share.indexOf('?');
        if (start < 0) return true;
        boolean seen = false;
        try {
            for (String pair : share.substring(start + 1).split("&")) {
                int eq = pair.indexOf('=');
                String rawKey = eq < 0 ? pair : pair.substring(0, eq);
                if (!"pcs".equals(java.net.URLDecoder.decode(rawKey, "UTF-8"))) continue;
                if (seen) return false;
                seen = true;
                String value = eq < 0 ? "" : java.net.URLDecoder.decode(pair.substring(eq + 1), "UTF-8");
                if (!value.isEmpty() && (!value.matches("[0-9a-fA-F]{64}") || !value.equalsIgnoreCase(pin)))
                    return false;
            }
            return true;
        } catch (IllegalArgumentException | java.io.UnsupportedEncodingException malformed) {
            return false;
        }
    }

    /** Require a separately confirmed reset before a stored pin can change for the same share. */
    public static boolean needsPinReset(String oldShare,String oldPin,String newShare,String newPin) {
        return oldPin!=null && !oldPin.isEmpty() && identity(oldShare).equals(identity(newShare))
                && !oldPin.equalsIgnoreCase(newPin);
    }

    public static boolean sameShare(String earlier,String later) {
        return identity(earlier).equals(identity(later));
    }

    private static String identity(String input) {
        String text=withoutOuterSpace(input);
        int sep=text.indexOf("://");
        if (sep>0) text=text.substring(0,sep).toLowerCase(Locale.ROOT)+text.substring(sep);
        int label=text.indexOf('#');
        return label<0 ? text : text.substring(0,label); // an edited display label does not change trust.
    }

    private static String withoutOuterSpace(CharSequence input) {
        if (input==null) return "";
        int start=0,end=input.length();
        // Strip formatting whitespace around a copy/paste, not control bytes such as NUL.
        while (start<end && outer(input.charAt(start))) start++;
        while (end>start && outer(input.charAt(end-1))) end--;
        return input.subSequence(start,end).toString();
    }

    private static boolean outer(char ch) {
        return ch=='\r' || ch=='\n' || ch=='\t' || Character.isSpaceChar(ch);
    }
}
