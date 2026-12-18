package org.fingmi593.wholeproof;

import java.util.function.IntBinaryOperator;

/** Finite classification only for the existing matched synthetic video shape. */
final class GridDiagnostic {
    static final String UNKNOWN="GRID_DIAG_UNWITNESSED";
    static final String DARK="GRID_DIAG_DARK_CROP";
    static final String VISIBLE="GRID_DIAG_NONMATCHING_CROP";
    static final String SHIFTED="GRID_DIAG_SHIFTED_EXPECTED";
    static final String OPPOSITE="GRID_DIAG_OPPOSITE_PATTERN";
    static final String EXACT="GRID_DIAG_EXACT_PATTERN";

    static String observe(IntBinaryOperator pixels,String phase) {
        if(pixels==null||!FrameGrid.FIRST.equals(phase)&&!FrameGrid.SECOND.equals(phase))return UNKNOWN;
        String center=FrameGrid.phase(pixels,160,90);
        if(phase.equals(center))return EXACT;
        if(!FrameGrid.NONE.equals(center))return OPPOSITE;
        int dark=0,bright=0,opaque=0;
        for(int j=0;j<12;j++)for(int i=0;i<16;i++){
            int argb=pixels.applyAsInt(5+i*10,4+j*7);
            if((argb>>>24)!=255)continue;
            opaque++;
            int r=(argb>>>16)&255,g=(argb>>>8)&255,b=argb&255;
            int largest=Math.max(r,Math.max(g,b));
            if(largest<=36)dark++;
            if(largest>=132)bright++;
        }
        if(opaque<184)return UNKNOWN;
        if(dark>=184&&bright<3)return DARK;
        // A normal inset/letterbox might leave the strict center grid
        // misaligned. Use only two fixed, centered transforms for diagnosis;
        // these outcomes never count as the primary exact-frame witness.
        for(int descaled:new int[]{70,55}){
            String resized=FrameGrid.phase((x,y)->pixels.applyAsInt(
                   80+(x-80)*descaled/100,45+(y-45)*descaled/100),160,90);
            if(phase.equals(resized))return SHIFTED;
            if(!FrameGrid.NONE.equals(resized))return OPPOSITE;
        }
        return VISIBLE;
    }
}
