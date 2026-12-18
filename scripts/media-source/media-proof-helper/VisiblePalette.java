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
    static String phase(IntBinaryOperator pixels,int width,int height) {
        if(pixels==null||width<96||width>1280||height<54||height>720||width*9!=height*16)return NO;
        var found=new ArrayList<Integer>(CENTERS.size());
        for(var panel:CENTERS){
            var match=new int[8];
            for(int dx:OFFSETS)for(int dy:OFFSETS){
                int color=pixels.applyAsInt((panel.x()+dx)*width/100,(panel.y()+dy)*height/100);
                for(int incl:PRIMARIES)if(sparseMatch(color,incl))match[incl]++;
            }
            int exact=0;
            for(int incl:PRIMARIES)if(match[incl]>=20){
                if(exact!=0)return NO;
                exact=incl;
            }
            if(exact==0)return NO;
            found.add(exact);
        }
        return found.equals(List.of(1,2,4,3))?"PALETTE_EARLY":
               found.equals(List.of(6,5,3,4))?"PALETTE_LATE":NO;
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
