package org.fingmi593.wholeproof;

import java.util.List;
import java.util.regex.Pattern;

/** Test-only: fixed synthetic labels + order + enclosing TV rows. */
final class GuideRows {
    private static final Pattern RANGE=Pattern.compile("(?:[01][0-9]|2[0-3]):[0-5][0-9] ~ (?:[01][0-9]|2[0-3]):[0-5][0-9]");
    record Box(int x,int y,int right,int bottom) {
        boolean valid(){return right>x&&bottom>y;}
        boolean contains(Box b){return valid()&&b.valid()&&x<=b.x&&y<=b.y&&right>=b.right&&bottom>=b.bottom;}
    }
    record GuideRow(String name,String interval,Box row,Box nameBox,Box timeBox) {}
    static boolean exact(Box pane,List<GuideRow> rows) {
        if(pane==null||!pane.valid()||rows==null||rows.size()!=2)return false;
        String[] names={"Atlas One Current","Atlas One Next"};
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
