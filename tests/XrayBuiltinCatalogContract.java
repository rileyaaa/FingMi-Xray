package com.fingmi.xray.config;

import java.util.Locale;

/** JVM-only identity contract shared by both supported TV lines; no network or stream data. */
public final class XrayBuiltinCatalogContract {
    private static void require(boolean value, String label) {
        if (!value) throw new AssertionError(label);
    }
    public static void main(String[] args) {
        Locale previous = Locale.getDefault();
        try {
            Locale.setDefault(Locale.forLanguageTag("tr-TR"));
            for (String name : new String[]{"翡翠台", "無綫新聞台", "港台电视31", "hoy 78", "澳视澳门", "澳門體育台",
                    "TDM Informação", "TVBS", " TVBS精采台\u3000", "中視菁采台", "爱尔达体育4", "民視台灣台"}) {
                require(XrayBuiltinLiveCatalog.isUnqualifiedExact(name), "missing literal: " + name);
                require(XrayBuiltinLiveCatalog.matches(null, name, null), "missing channel match");
                require(XrayBuiltinLiveCatalog.matches("mixed", null, name), "missing display-name match");
            }
            for (String name : new String[]{null, "", " ", "TVB Jade", "TVBS Asia", "中天亞洲台", "HOY", "央卫代理",
                    "CCTV-1", "廣東珠江", "翡翠台備用", "TVBS新聞台2", "愛爾達體育10台", "國會頻道", "HBO", "AXN"}) {
                require(!XrayBuiltinLiveCatalog.isUnqualifiedExact(name), "overbroad literal: " + name);
                require(!XrayBuiltinLiveCatalog.matches("港澳台", name, name), "region or prefix selected nonmember");
            }
            require(!XrayBuiltinLiveCatalog.matches("TVBS", "Unlisted", null), "station name used as group");
            System.out.println("PASS_BUILTIN_HK_MACAU_TAIWAN_EXACT_NAMES");
        } finally { Locale.setDefault(previous); }
    }
}
