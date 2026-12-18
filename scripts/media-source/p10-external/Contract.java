package org.fingmi593.p10atlas;

import java.util.regex.Pattern;

/** Ordinary external player return contract limited to the compiled-in synthetic source. */
final class Contract {
    private static final Pattern ROUTE=Pattern.compile("http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})/atlas-ep01[.]mp4");
    static final String TV="com.fongmi.android.tv", TITLE="Atlas Series 593";
    static final long RETURN_POINT=6200L;
    enum Choice {
        KEEP("P10 Keep position"), ZERO("P10 Return zero"), MARK("P10 Return marker");
        final String label;
        Choice(String label){this.label=label;}
    }
    static boolean admit(String caller,String action,String uri,String mime,boolean returns,String title,String[] headers) {
        if(!TV.equals(caller)||!"android.intent.action.VIEW".equals(action)||uri==null||
                !"video/*".equals(mime)||!returns||!TITLE.equals(title)||headers==null||headers.length!=0)return false;
        var match=ROUTE.matcher(uri);
        return match.matches()&&Integer.parseInt(match.group(1))<=65535;
    }
    static Number position(Choice choice) {
        return switch(choice) {
            case KEEP -> null;
            case ZERO -> Integer.valueOf(0);
            case MARK -> Long.valueOf(RETURN_POINT);
        };
    }
}
