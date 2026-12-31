package org.fingmi593.wholeproof;

import java.util.function.IntBinaryOperator;

/** Authored P09 cues, never OCR or a captured frame. */
final class P09Optics {
    static final int W=320,H=180;
    enum Kind { CLEAR, FULL, ONE, TOP_OFF }
    record Sample(int second,Kind kind) {}
    enum Refusal { CLOCK, GLYPH }
    record Assessment(Sample sample,Refusal refusal) {}
    private static Assessment unavailable(Refusal refusal){return new Assessment(null,refusal);}
    private static Assessment complete(int time,Kind kind){return new Assessment(new Sample(time,kind),null);}
    private static final class Ink {
        int count,minX=W,maxX=-1,minY=H,maxY=-1;
        final boolean[] xs=new boolean[W];
        void add(int x,int y){count++;xs[x]=true;minX=Math.min(x,minX);maxX=Math.max(x,maxX);
            minY=Math.min(y,minY);maxY=Math.max(y,maxY);}
        boolean absent(){return count<=2;}
        boolean glyphs(int a,int b){
            if(count<30||count>1900||maxX-minX<29||maxX-minX>152||maxY-minY<3||maxY-minY>16
                    ||minX<68||maxX>252||minY<a||maxY>b||Math.abs(minX+maxX-320)>42)return false;
            int separated=0, occupied=0;
            for(int i=minX;i<=maxX;i++)if(xs[i]){occupied++;if(i==minX||!xs[i-1])separated++;}
            return separated>=2&&occupied>=24&&count*100<92*(maxX-minX+1)*(maxY-minY+1);
        }
    }
    private static int type(int rgba) {
        int r=(rgba>>>16)&255,g=(rgba>>>8)&255,b=rgba&255;
        if(g>=145&&g-r>=65&&g-b>=55)return 0;
        if(r>=155&&r-g>=65&&b>=70&&b-g>=25)return 1;
        if(g>=135&&b>=155&&Math.min(g,b)-r>=65)return 2;
        if(r>=170&&g>=114&&r-g>=18&&g-b>=64)return 3;
        return -1;
    }
    private static int bit(IntBinaryOperator pixel,int x,int y){
        int hi=0,lo=0;
        for(int dx=-1;dx<=1;dx++)for(int dy=-1;dy<=1;dy++){
            int p=pixel.applyAsInt(x+dx,y+dy);
            if((p>>>24)!=255)return -1;
            int r=(p>>>16)&255,g=(p>>>8)&255,b=p&255;
            if(Math.max(r,Math.max(g,b))-Math.min(r,Math.min(g,b))>13)return -1;
            if(g>=170)hi++; else if(g<=55)lo++;
        }
        return hi==9?1:lo==9?0:-1;
    }
    private static int clock(IntBinaryOperator p,int y){
        int[] row=new int[17];
        for(int i=0;i<row.length;i++){row[i]=bit(p,77+10*i,y);if(row[i]<0)return -1;}
        if(row[0]!=1||row[1]!=0||row[2]!=1||row[3]!=0||row[4]!=0||row[5]!=1||row[15]!=1||row[16]!=0)return -1;
        int sec=0,parity=0;
        for(int i=6;i<14;i++){sec=(sec<<1)|row[i];parity^=row[i];}
        return sec<192&&row[14]==parity?sec:-1;
    }
    static Sample read(IntBinaryOperator pixel){return assess(pixel).sample();}
    static Assessment assess(IntBinaryOperator pixel){
        int t=clock(pixel,134);
        if(t<0||clock(pixel,150)!=t)return unavailable(Refusal.CLOCK);
        Ink[] a={new Ink(),new Ink(),new Ink(),new Ink()};
        // Scan the whole anchored video, not only the expected bands:
        // misplaced or GUI-sized chroma cannot pass absence or density.
        for(int y=0;y<H;y++)for(int x=0;x<W;x++) {
            int c=pixel.applyAsInt(x,y);
            if((c>>>24)!=255)return unavailable(Refusal.GLYPH);
            int id=type(c);
            if(id>=0)a[id].add(x,y);
        }
        if(a[0].absent()&&a[1].absent()&&a[2].absent()&&a[3].absent())return complete(t,Kind.CLEAR);
        if(!a[3].glyphs(154,178))return unavailable(Refusal.GLYPH);
        if(a[0].absent()&&a[1].absent()&&a[2].absent())return complete(t,Kind.TOP_OFF);
        if(!a[0].glyphs(0,15))return unavailable(Refusal.GLYPH);
        if(a[1].absent()&&a[2].absent())return complete(t,Kind.ONE);
        return a[1].glyphs(15,32)&&a[2].glyphs(31,49)&&a[0].maxY<a[1].minY&&a[1].maxY<a[2].minY
                ?complete(t,Kind.FULL):unavailable(Refusal.GLYPH);
    }
    private P09Optics(){}
}
