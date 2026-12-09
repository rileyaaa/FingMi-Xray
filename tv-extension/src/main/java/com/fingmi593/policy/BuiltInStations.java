package com.fingmi593.policy;

import java.util.HashSet;
import java.util.Set;

/** Selected literal station names only; no provider endpoints or broad group rules. */
final class BuiltInStations {
    private static final Set<String> KEYS = new HashSet<>();
    static {
        // Hong Kong
        station("翡翠台|TVB翡翠台|TVB翡翠");
        station("明珠台|TVB明珠|TVB明珠台");
        station("TVB Plus");
        station("無綫新聞台|無線新聞台|无线新闻台");
        station("ViuTV");
        station("ViuTVsix|Viu6|Viu TV 6");
        station("HOY 76|HOY國際財經台|HOY国际财经台");
        station("HOY TV|HOY77|HOY 77");
        station("HOY 78|HOY資訊台|HOY资讯台");
        station("港台電視31|港台电视31|RTHK31|RTHK 31|RHK31|RHK 31");
        station("港台電視32|港台电视32|RTHK32|RTHK 32|RHK32|RHK 32");
        // Macau
        station("澳視澳門|澳视澳门|TDM Ou Mun|澳門電視台|澳门电视台");
        station("澳視葡文|澳视葡文|Canal Macau|澳門電視葡文台|澳门电视葡文台");
        station("澳門體育|澳门体育|澳視體育|澳视体育|澳門體育台|澳门体育台|TDM Sports|TDM Desporto");
        station("澳門資訊|澳门资讯|澳視資訊|澳视资讯|TDM Information|TDM Informação");
        station("澳門綜藝|澳门综艺|TDM Entertainment|TDM Entretenimento");
        station("澳門-Macau|澳门-Macau|Ou Mun-Macau");
        // Taiwan
        station("台視|台视|台視 TTV HD|台视 TTV HD|臺灣電視台|台湾电视台");
        station("台視新聞|台视新闻|台視新聞台|台视新闻台|台視新聞台 TTV News|台视新闻台 TTV News");
        station("台視綜合|台视综合|台視綜合台|台视综合台");
        station("台視財經|台视财经|台視財經台|台视财经台");
        station("中視|中视|中視綜合台|中视综合台");
        station("中視新聞|中视新闻|中視新聞台|中视新闻台");
        station("中視經典|中视经典|中視經典台|中视经典台|CTV-Classic");
        station("中視菁采|中视菁采|中視菁采台|中视菁采台|CTV-BRAVO");
        station("民視|民视|民視無線台|民视无线台");
        station("民視新聞台|民视新闻台|民視新聞|民视新闻|民視新聞台 FTV News|民视新闻台 FTV News");
        station("民視台灣台|民视台湾台");
        station("民視第一台|民视第一台");
        station("華視|华视|華視 CTS HD|华视 CTS HD|中華電視台|中华电视台");
        station("華視新聞|华视新闻|華視新聞資訊|华视新闻资讯|華視新聞資訊台|华视新闻资讯台");
        station("華視教育體育文化|华视教育体育文化|華視教育體育文化台|华视教育体育文化台");
        station("公視|公视|公共電視台|公共电视台");
        station("公視台語台|公视台语台");
        station("小公視|小公视|公視兒少台|公视儿少台|PTS XS|小公視 PTS XS|小公视 PTS XS");
        station("TaiwanPlus");
        station("客家電視台|客家电视台|客家電視|客家电视");
        station("原住民族電視台|原住民族电视台|原住民族電視|原住民族电视");
        station("國會頻道1|国会频道1|國會頻道1台|国会频道1台");
        station("國會頻道2|国会频道2|國會頻道2台|国会频道2台");
        station("TVBS|TVBS HD");
        station("TVBS新聞台|TVBS新闻台|TVBS新聞|TVBS新闻|TVBS News 新聞台|TVBS News 新闻台");
        station("TVBS精采台|TVBS精采");
        station("TVBS歡樂台|TVBS欢乐台");
        station("中天新聞|中天新闻|中天新聞台|中天新闻台|中天新聞 CTI News|中天新闻 CTI News");
        station("中天娛樂台|中天娱乐台");
        station("中天綜合台|中天综合台");
        station("三立新聞|三立新闻|三立新聞台|三立新闻台");
        station("三立新聞iNEWS|三立新闻iNEWS");
        station("三立台灣台|三立台湾台|三立台灣 Sanli Taiwan|三立台湾 Sanli Taiwan");
        station("三立都會台|三立都会台");
        station("三立戲劇台|三立戏剧台");
        station("三立綜合台|三立综合台|三立綜合 Sanli Metro|三立综合 Sanli Metro");
        station("東森新聞|东森新闻|東森新聞台|东森新闻台|東森新聞 ETTV News|东森新闻 ETTV News");
        station("東森財經新聞|东森财经新闻|東森財經新聞台|东森财经新闻台|東森財經新聞 ETTV Business|东森财经新闻 ETTV Business");
        station("東森綜合台|东森综合台|東森綜合 ETTV Metro|东森综合 ETTV Metro");
        station("東森戲劇台|东森戏剧台|東森戲劇|东森戏剧|東森戲劇 ETTV Drama|东森戏剧 ETTV Drama");
        station("東森電影台|东森电影台|東森電影|东森电影|東森電影 ETTV Movie|东森电影 ETTV Movie");
        station("東森洋片台|东森洋片台|東森洋片|东森洋片|東森洋片 ETTV Western|东森洋片 ETTV Western");
        station("東森幼幼台|东森幼幼台|東森幼幼|东森幼幼|東森幼幼 Yoyo TV|东森幼幼 Yoyo TV");
        station("八大第一台|八大第一 GTV First");
        station("八大綜合台|八大综合台|八大綜合 GTV Metro|八大综合 GTV Metro");
        station("八大戲劇台|八大戏剧台|八大戲劇 GTV Drama|八大戏剧 GTV Drama");
        station("八大娛樂台|八大娱乐台");
        station("緯來電影台|纬来电影台|緯來電影|纬来电影");
        station("緯來戲劇台|纬来戏剧台");
        station("緯來體育台|纬来体育台");
        station("緯來日本台|纬来日本台");
        station("緯來綜合台|纬来综合台");
        station("愛爾達體育1台|爱尔达体育1台|愛爾達體育1|爱尔达体育1|ELTA體育1台|ELTA体育1台|ELTA體育1|ELTA体育1");
        station("愛爾達體育2台|爱尔达体育2台|愛爾達體育2|爱尔达体育2|ELTA體育2台|ELTA体育2台|ELTA體育2|ELTA体育2");
        station("愛爾達體育3台|爱尔达体育3台|愛爾達體育3|爱尔达体育3|ELTA體育3台|ELTA体育3台|ELTA體育3|ELTA体育3");
        station("愛爾達體育4台|爱尔达体育4台|愛爾達體育4|爱尔达体育4|ELTA體育4台|ELTA体育4台|ELTA體育4|ELTA体育4");
    }
    private static void station(String formats) {
        for (String form : formats.split("\\|")) KEYS.add(ChannelRules.key(form));
    }
    static boolean includes(String key) { return KEYS.contains(key); }
    private BuiltInStations() {}
}
