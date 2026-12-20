package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.os.SystemClock;
import java.util.List;
import java.util.function.Supplier;

/** Bounded normal scale-control journey. Only finite roles and guest-local timing leave the helper. */
final class ScaleActor {
  enum Result { READY, HIDDEN_OWNER_UNWITNESSED, CONTROL_OWNER_UNWITNESSED, FOCUS_UNWITNESSED,
                MODE_REFUSED, KEY_UNACKNOWLEDGED, MODE_UNWITNESSED, RESTORE_UNWITNESSED, TIMEOUT }
  private static final List<String> MODES=List.of("Original","Fill","Zoom");
  interface Device {
    long now();
    void sleep(long ms);
    ScaleReader.Scope scope();
    ScaleReader.Hidden hidden();
    ScaleReader.Strip read();
    boolean open(ScaleReader.Hidden a,ScaleReader.Hidden b);
    boolean nav(ScaleReader.Strip a,ScaleReader.Strip b,boolean center);
    boolean hide(ScaleReader.Strip a,ScaleReader.Strip b);
  }
  record Outcome(Result result,String from,String to,long acknowledged,ScaleReader.Hidden owner) {}

  private static Outcome refuse(Result e){return new Outcome(e,"","",0,null);}
  private static boolean remains(ScaleReader.Scope before,ScaleReader.Scope after){
    return before!=null&&after!=null&&before.equals(after);
  }
  private static <T> T twice(Device d,Supplier<T> read,long end){
    T one=read.get();
    if(one==null||d.now()+45>=end)return null;
    d.sleep(45);
    T two=read.get();
    return one.equals(two)&&d.now()<end?two:null;
  }

  private static ScaleReader.Strip waitOwned(Device d,ScaleReader.Scope prior,long end,
                                              java.util.function.Predicate<ScaleReader.Strip> ok){
    int count=0;
    while(d.now()+95<end&&count++<12){
      if(!remains(prior,d.scope()))return null;
      var a=d.read();
      if(a!=null&&!remains(prior,a.scope()))return null;
      if(a!=null&&ok.test(a)){
        d.sleep(45);
        if(!remains(prior,d.scope()))return null;
        var b=d.read();
        if(b!=null&&!remains(prior,b.scope()))return null;
        if(d.now()<end&&a.equals(b))return b;
      }
      d.sleep(50);
    }
    return null;
  }

  static Outcome run(Device d,String from,boolean change,long end){
    int index=MODES.indexOf(from);
    if(index<0)return refuse(Result.MODE_REFUSED);
    if(end-d.now()<900||end-d.now()>15000)return refuse(Result.TIMEOUT);
    var hidden=twice(d,d::hidden,end);
    var found=twice(d,d::read,end);
    if(found==null){
      if(hidden==null||!hidden.equals(d.hidden()))return refuse(Result.HIDDEN_OWNER_UNWITNESSED);
      if(d.now()>=end||!d.open(hidden,hidden))return refuse(Result.KEY_UNACKNOWLEDGED);
      found=waitOwned(d,hidden.scope(),Math.min(end,d.now()+1400),s->true);
    }else if(hidden!=null&&!remains(hidden.scope(),found.scope()))return refuse(Result.CONTROL_OWNER_UNWITNESSED);
    if(found==null)return refuse(Result.CONTROL_OWNER_UNWITNESSED);
    var initial=found.scope();
    int steps=0;
    while(steps++<15){
      if(d.now()+200>=end)return refuse(Result.TIMEOUT);
      var move=ScaleDpad.plan(found.row());
      if(move==null)return refuse(Result.FOCUS_UNWITNESSED);
      if(move.key()==ScaleDpad.Key.CENTER)break;
      var was=found;
      if(!d.nav(was,was,false))return refuse(Result.KEY_UNACKNOWLEDGED);
      found=waitOwned(d,initial,Math.min(end,d.now()+940),
              n->ScaleDpad.advanced(was.row(),n.row(),n.row(),move));
      if(found==null)return refuse(Result.FOCUS_UNWITNESSED);
    }
    var action=ScaleDpad.plan(found.row());
    if(action==null||action.key()!=ScaleDpad.Key.CENTER)return refuse(Result.FOCUS_UNWITNESSED);
    if(!from.equals(found.label()))return refuse(Result.MODE_REFUSED);
    String to=change?MODES.get((index+1)%MODES.size()):from;
    long acknowledged=0;
    if(change){
      var before=found;
      if(d.now()+180>=end||!d.nav(found,found,true))return refuse(Result.KEY_UNACKNOWLEDGED);
      acknowledged=d.now();
      found=waitOwned(d,initial,Math.min(end,acknowledged+1200),
             n->to.equals(n.label())&&before.row().rowToken().equals(n.row().rowToken())&&
                 n.row().leaves().stream().anyMatch(x->x.focused()&&x.id().equals("scale")));
      if(found==null)return refuse(Result.MODE_UNWITNESSED);
    }
    if(d.now()+140>=end||!d.hide(found,found))return refuse(Result.RESTORE_UNWITNESSED);
    int read=0;
    while(d.now()+95<end&&read++<14){
      if(!remains(initial,d.scope()))return refuse(Result.RESTORE_UNWITNESSED);
      var h=twice(d,d::hidden,end);
      if(h!=null){
        if(!remains(initial,h.scope()))return refuse(Result.RESTORE_UNWITNESSED);
        return new Outcome(Result.READY,from,to,acknowledged,h);
      }
      d.sleep(50);
    }
    return refuse(Result.RESTORE_UNWITNESSED);
  }

  static Device android(UiAutomation ui) {
    return new Device(){
      public long now(){return SystemClock.elapsedRealtime();}
      public void sleep(long ms){SystemClock.sleep(ms);}
      public ScaleReader.Scope scope(){return ScaleReader.scope(ui);}
      public ScaleReader.Hidden hidden(){return ScaleReader.hidden(ui);}
      public ScaleReader.Strip read(){return ScaleReader.read(ui);}
      public boolean open(ScaleReader.Hidden a,ScaleReader.Hidden b){return ScaleReader.open(ui,a,b);}
      public boolean nav(ScaleReader.Strip a,ScaleReader.Strip b,boolean center){
        return ScaleReader.navigate(ui,a,b,center);
      }
      public boolean hide(ScaleReader.Strip a,ScaleReader.Strip b){return ScaleReader.hide(ui,a,b);}
    };
  }
}
