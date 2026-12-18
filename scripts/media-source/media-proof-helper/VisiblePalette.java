package org.fingmi593.wholeproof;

import java.util.ArrayList;
import java.util.List;
import java.util.function.IntBinaryOperator;

/** Reads only authored quadrant patterns from a held synthetic player rectangle. */
final class VisiblePalette {
    static final String NO="PALETTE_NOT_WITNESSED";
    private record Panel(int x,int y){}
    private static final List<Panel> CENTERS=List.of(new Panel(25,25),new Panel(75,25),new Panel(25,75),new Panel(75,75));
    private static final int[] OFFSETS={-7,-3,0,3,7};
    private static final int[] PRIMARIES={1,2,4,3,5,6};
    private static final String EARLY="PALETTE_EARLY", LATE="PALETTE_LATE";
    private static final List<Integer> FIRST=List.of(1,2,4,3), SECOND=List.of(6,5,3,4);
    private static List<Integer> fourMasks(IntBinaryOperator pixels,int width,int height) {
        if(pixels==null||width<96||width>1280||height<54||height>720||width*9!=height*16)return List.of();
        var found=new ArrayList<Integer>(CENTERS.size());
        for(var panel:CENTERS){
            var match=new int[8];
            for(int dx:OFFSETS)for(int dy:OFFSETS){
                int color=pixels.applyAsInt((panel.x()+dx)*width/100,(panel.y()+dy)*height/100);
                for(int incl:PRIMARIES)if(sparseMatch(color,incl))match[incl]++;
            }
            int exact=0;
            for(int incl:PRIMARIES)if(match[incl]>=20){
                if(exact!=0)return List.of();
                exact=incl;
            }
            if(exact==0)return List.of();
            found.add(exact);
        }
        return found;
    }
    static String phase(IntBinaryOperator pixels,int width,int height) {
        var found=fourMasks(pixels,width,height);
        return found.equals(FIRST)?EARLY:found.equals(SECOND)?LATE:NO;
    }
    static String refusalDetail(IntBinaryOperator pixels,int width,int height) {
        if(pixels==null||width!=160||height!=90||!NO.equals(phase(pixels,width,height)))return NO;
        // Match exactly the same four colours at two independently sized
        // centred crops. This can explain a miss, never satisfy the test.
        int one=72,two=58;
        String a=phase(inset(pixels,width,height,one),width,height);
        String b=phase(inset(pixels,width,height,two),width,height);
        if(!NO.equals(a)&&a.equals(b))return "PALETTE_ONLY_CENTER_INSET";
        var found=fourMasks(pixels,width,height);
        if(found.size()==4){
            // Only a complete, consistent permutation of all primary roles
            // is categorized. No inferred color-space or decoder diagnosis.
            for(int[] order:new int[][]{{0,2,1},{1,0,2},{1,2,0},{2,0,1},{2,1,0}}){
                var corrected=new ArrayList<Integer>(4);
                for(int mask:found){
                    int value=0;
                    for(int bit=0;bit<3;bit++)if((mask&(1<<order[bit]))!=0)value|=1<<bit;
                    corrected.add(value);
                }
                if(corrected.equals(FIRST)||corrected.equals(SECOND))return "PALETTE_COMPONENTS_PERMUTED";
            }
        }
        return dark(pixels,width,height)?"PALETTE_DARK_SAMPLE":NO;
    }
    private static IntBinaryOperator inset(IntBinaryOperator pixels,int width,int height,int pct){
        int w=width*pct/100,h=height*pct/100;
        return (x,y)->pixels.applyAsInt((width-w)/2+x*w/width,(height-h)/2+y*h/height);
    }
    static boolean dark(IntBinaryOperator pixels,int width,int height){
        if(pixels==null||width<96||width>1280||height<54||height>720||width*9!=height*16)return false;
        for(var panel:CENTERS)for(int dx:OFFSETS)for(int dy:OFFSETS){
            int color=pixels.applyAsInt((panel.x()+dx)*width/100,(panel.y()+dy)*height/100);
            if(((color>>>16)&255)>38||((color>>>8)&255)>38||(color&255)>38)return false;
        }
        return true;
    }
    private static boolean component(int actual,boolean wanted){
        return wanted?actual>=175:actual<=85;
    }
    private static boolean sparseMatch(int color,int mask){
        return component((color>>>16)&255,(mask&1)!=0)&&component((color>>>8)&255,(mask&2)!=0)
               &&component(color&255,(mask&4)!=0);
    }
}
