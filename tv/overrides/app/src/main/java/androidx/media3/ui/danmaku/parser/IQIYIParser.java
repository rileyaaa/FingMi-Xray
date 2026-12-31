// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.ui.danmaku.parser;
import androidx.media3.ui.danmaku.Danmaku;
import java.io.*;
import java.nio.ByteBuffer;
import java.util.*;

/** Bounded protobuf reader for the published comment schema, not a media decoder.
 * Schema reference: bkhq/tvbox d54e38183fae27c8abbe8128903865b92cd54652,
 * backup/media/libraries/ui_danmaku/.../parser/IQIYIParser.java (Apache-2.0).
 * Danmu.entry=6, Entry.bullet=2; content=2, seconds=6, color=8. */
public final class IQIYIParser implements Parser {
    public static final IQIYIParser INSTANCE = new IQIYIParser();
    private IQIYIParser() {}
    private static long varint(ByteBuffer b) throws IOException {
        long value = 0;
        for (int i = 0; i < 10; i++) {
            if (!b.hasRemaining()) throw new IOException("Truncated comment varint");
            int next = b.get() & 255;
            if (i == 9 && (next & 254) != 0) throw new IOException("Comment varint overflow");
            value |= (long)(next & 127) << (7 * i);
            if ((next & 128) == 0) return value;
        }
        throw new IOException("Unterminated comment varint");
    }
    private static ByteBuffer bytes(ByteBuffer b) throws IOException {
        long size = varint(b);
        if (size < 0 || size > b.remaining()) throw new IOException("Truncated comment field");
        ByteBuffer slice = b.slice();slice.limit((int)size);b.position(b.position()+(int)size);return slice;
    }
    private static String string(ByteBuffer b) throws IOException {
        ByteBuffer field=bytes(b);
        if (field.remaining()>16384) throw new IOException("Comment string too long");
        byte[] data=new byte[field.remaining()];field.get(data);return ParserUtil.utf8(data);
    }
    private static void skip(ByteBuffer b,int wire) throws IOException {
        switch(wire){
            case 0 -> varint(b);
            case 2 -> bytes(b);
            case 1,5 -> {int n=wire==1?8:4;if(b.remaining()<n)throw new IOException("Truncated comment number");b.position(b.position()+n);}
            default -> throw new IOException("Unsupported comment wire type");
        }
    }
    private static int tag(ByteBuffer b)throws IOException{
        long value=varint(b);
        if(value<=0||value>0xffffffffL||(value>>>3)==0)throw new IOException("Invalid comment tag");
        return (int)value;
    }
    private static Danmaku comment(ByteBuffer b)throws IOException{
        String text=null,time=null,color=null;
        while(b.hasRemaining()){
            int t=tag(b),field=t>>>3,wire=t&7;
            if(wire==2&&(field==2||field==6||field==8)){
                String value=string(b);
                if(field==2)text=value;else if(field==6)time=value;else color=value;
            }else skip(b,wire);
        }
        if(text==null||time==null)return null;
        try{
            long ms=ParserUtil.milliseconds(Double.parseDouble(time)*1000d);
            int rgb=0xffffffff;
            if(color!=null&&!color.isBlank()){
                String c=color.trim();
                rgb=ParserUtil.parseHexColor(c,0);
                if(rgb==0){long n=Long.parseLong(c);if(n<0||n>0xffffff)throw new IllegalArgumentException("Color");rgb=(int)n|0xff000000;}
            }
            return new Danmaku(text,ms,Danmaku.TYPE_SCROLL,rgb,0,null);
        }catch(IllegalArgumentException invalid){return null;}
    }
    private static void fields(ByteBuffer b,int level,List<Danmaku> out,int[] seen)throws IOException{
        while(b.hasRemaining()){
            ParserUtil.checkCancelled();
            int t=tag(b),field=t>>>3,wire=t&7;
            if(wire==2&&field==(level==0?6:2)){
                ByteBuffer nested=bytes(b);
                if(level==0)fields(nested,1,out,seen);
                else{
                    if(++seen[0]>100000)throw new IOException("Too many comments");
                    Danmaku row=comment(nested);if(row!=null)out.add(row);
                }
            }else skip(b,wire);
        }
    }
    @Override public boolean sniff(InputStream in,int sniffLength)throws IOException{
        if(sniffLength<3)return false;
        // This is only a hint. The full parse validates all lengths and wire types.
        return in.read()==50;
    }
    @Override public List<Danmaku> parse(InputStream in)throws IOException{
        List<Danmaku> rows=new ArrayList<>();fields(ByteBuffer.wrap(ParserUtil.readBytes(in)),0,rows,new int[1]);
        rows.sort(Comparator.comparingLong(row->row.timeMs));return List.copyOf(rows);
    }
}
