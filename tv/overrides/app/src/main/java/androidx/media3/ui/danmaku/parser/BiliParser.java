// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.ui.danmaku.parser;
import androidx.media3.ui.danmaku.Danmaku;
import androidx.media3.ui.danmaku.DanmakuXml;
import java.io.*;import java.util.List;
/** Reuses the existing bounded plain-text XML implementation and its entity rejection. */
public final class BiliParser implements Parser {
    public static final BiliParser INSTANCE=new BiliParser();
    private BiliParser(){}
    @Override public boolean sniff(InputStream in,int length)throws IOException{
        String text=ParserUtil.readSniffHeader(in,length).trim();
        if(text.startsWith("<?xml")){int end=text.indexOf("?>");if(end>=0)text=text.substring(end+2).trim();}
        return text.startsWith("<i>")||text.startsWith("<i ");
    }
    @Override public List<Danmaku> parse(InputStream in)throws IOException{
        String text=ParserUtil.utf8(ParserUtil.readBytes(in));
        if(text.startsWith("\ufeff"))text=text.substring(1);
        java.util.ArrayList<Danmaku> rows=new java.util.ArrayList<>();
        for(Danmaku row:DanmakuXml.parse(text)){
            if(row.type==Danmaku.TYPE_POSITIONED&&row.text.startsWith("[")){
                try{
                    ParserUtil.checkEmbeddedJson(row.text);
                    org.json.JSONArray data=new org.json.JSONArray(row.text);
                    rows.add(row.positioned(data.getString(4),data.getDouble(0),data.getDouble(1)));
                }catch(org.json.JSONException|IllegalArgumentException ignored){}
            }else rows.add(row);
        }
        return List.copyOf(rows);
    }
}
