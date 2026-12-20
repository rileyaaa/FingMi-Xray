package org.fingmi593.wholeproof;

import java.util.List;
import java.util.regex.Pattern;

/** Test-only: fixed synthetic labels + order + enclosing TV rows. */
final class GuideRows {
    static boolean midnight(Box pane,List<GuideRow> rows) {
        if(!exact(pane,rows))return false;
        String earlier=rows.get(0).interval(),later=rows.get(1).interval();
        return earlier.startsWith("23:30 ~ ")&&earlier.substring(8).equals(later.substring(0,5));
    }
    private static final Pattern RANGE=Pattern.compile("(?:[01][0-9]|2[0-3]):[0-5][0-9] ~ (?:[01][0-9]|2[0-3]):[0-5][0-9]");
    record Box(int x,int y,int right,int bottom) {
        boolean valid(){return right>x&&bottom>y;}
        boolean contains(Box b){return valid()&&b.valid()&&x<=b.x&&y<=b.y&&right>=b.right&&bottom>=b.bottom;}
    }
    record GuideRow(String name,String interval,Box row,Box nameBox,Box timeBox) {}
    static boolean exact(Box pane,List<GuideRow> rows) {return station(pane,rows,false);}
    static boolean exactSecond(Box pane,List<GuideRow> rows) {return station(pane,rows,true);}
    enum SecondIssue {READY, PANE_OR_COUNT, TITLE_PAIR, TIME_FORMAT, ROW_BOUNDS}
    static SecondIssue secondIssue(Box pane,List<GuideRow> rows) {
        // The original exactSecond is still the only success predicate.
        // Failure codes below are fixed labels; never return any row data.
        if(exactSecond(pane,rows))return SecondIssue.READY;
        if(pane==null||!pane.valid()||rows==null||rows.size()!=2)return SecondIssue.PANE_OR_COUNT;
        if(rows.get(0)==null||rows.get(1)==null||
                !"Atlas Two Current".equals(rows.get(0).name())||
                !"Atlas Two Next".equals(rows.get(1).name()))return SecondIssue.TITLE_PAIR;
        for(var row:rows)if(row.interval()==null||!RANGE.matcher(row.interval()).matches())
            return SecondIssue.TIME_FORMAT;
        return SecondIssue.ROW_BOUNDS;
    }
    private static boolean station(Box pane,List<GuideRow> rows,boolean second) {
        if(pane==null||!pane.valid()||rows==null||rows.size()!=2)return false;
        String[] names=second?new String[]{"Atlas Two Current","Atlas Two Next"}
                             :new String[]{"Atlas One Current","Atlas One Next"};
        int y=pane.y();
        for(int i=0;i<names.length;i++){
            var r=rows.get(i);
            if(r==null||!names[i].equals(r.name())||r.interval()==null||!RANGE.matcher(r.interval()).matches()
                    ||r.row()==null||r.nameBox()==null||r.timeBox()==null||r.row().y()<y||!pane.contains(r.row())
                    ||!r.row().contains(r.nameBox())||!r.row().contains(r.timeBox()))return false;
            y=r.row().bottom();
        }
        return true;
    }
}
