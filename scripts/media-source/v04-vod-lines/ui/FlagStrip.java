package org.fingmi593.wholeproof;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

final class FlagStrip {
    static final List<String> LABELS=Collections.unmodifiableList(
            Arrays.asList("AtlasPrimary","AtlasAlternate","AtlasUnavailable","AtlasReserve"));
    static final String SHOW="Atlas Series 593";
    record Area(int l,int t,int r,int b) {
        boolean valid() { return l>=0 && t>=0 && r<=4096 && b<=4096 && l<r && t<b; }
        boolean inside(Area enclosing) {
            return valid() && enclosing.valid() && enclosing.l<=l && enclosing.t<=t && r<=enclosing.r && b<=enclosing.b;
        }
    }
    record Cell(String label, Area area, boolean selected, boolean focused, boolean actionable) {}
    record Shape(Area strip, List<Cell> cells, int selected, int focused) {
        String wire() {
            return "V04_LINE_STRIP_READY;"+(selected+1)+";"+(focused+1);
        }
        // Only a real adjacent ordinary move in the same complete row counts.
        // Geometry may change on focus, but only if each snapshot independently
        // still owns the expected non-overlapping row and menu.
        boolean movedRightTo(Shape next,int target) {
            return next!=null && target>=1 && target<=3 && strip.equals(next.strip) &&
                   selected==focused && focused+1==target && next.selected==target && next.focused==target;
        }
    }
    static Shape accept(Area strip,Area window,List<Cell> cells) {
        if(strip==null || window==null || !strip.inside(window) || cells==null || cells.size()!=4)return null;
        int curr=-1, focus=-1;
        Cell prev=null;
        for(int i=0;i<cells.size();i++){
            Cell cell=cells.get(i);
            if(cell==null || !LABELS.get(i).equals(cell.label) || !cell.actionable || cell.area==null ||
                    !cell.area.inside(strip) ||
                    (prev!=null && (prev.area.r>cell.area.l ||
                     Math.min(prev.area.b,cell.area.b)-Math.max(prev.area.t,cell.area.t)<1)))return null;
            if(cell.selected){if(curr!=-1)return null;curr=i;}
            if(cell.focused){if(focus!=-1)return null;focus=i;}
            prev=cell;
        }
        return curr!=-1 ? new Shape(strip,Collections.unmodifiableList(new ArrayList<>(cells)),curr,focus) : null;
    }
}
