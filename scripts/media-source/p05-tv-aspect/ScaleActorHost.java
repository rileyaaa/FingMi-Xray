package org.fingmi593.wholeproof;

import java.util.ArrayList;
import java.util.List;
import android.graphics.Rect;

final class ScaleActorHost implements ScaleActor.Device {
  static final List<String> MODES=List.of("Original","Fill","Zoom");
  static final List<String> NAMES=List.of("next","prev","replay","repeat","speed","scale","text");
  final String fault;
  int move,center,back,menu,idx,openAt;
  long clock=6000;
  boolean opened, other;
  ScaleActorHost(String fault,int index,boolean opened){this.fault=fault;this.idx=index;this.opened=opened;}
  static ScaleReader.Scope scope(boolean other){
    return new ScaleReader.Scope(other?4:3,null,null,null,null,null);
  }
  public long now(){return clock;}
  public void sleep(long ms){clock+=ms;}
  public ScaleReader.Scope scope(){return fault.equals("no-owner")?null:scope(other);}
  public ScaleReader.Hidden hidden(){
    return opened || fault.equals("no-owner") ? null:new ScaleReader.Hidden(scope(other),null);
  }
  public ScaleReader.Strip read(){
    if(!opened||fault.equals("slow")&&clock<6450)return null;
    if(fault.equals("lose-owner")&&move>0)other=true;
    var leaves=new ArrayList<ScaleDpad.Leaf>();
    int focused=fault.equals("freeze")?0:Math.min(move,5);
    for(int i=0;i<NAMES.size();i++)
      leaves.add(new ScaleDpad.Leaf(NAMES.get(i),i*88,i*88+75,i==focused,true,true));
    Object root=other?"another":"same";
    var row=new ScaleDpad.Row(root,other?4:3,"chips",0,790,leaves);
    return new ScaleReader.Strip(scope(other),row,MODES.get(idx));
  }
  public boolean open(ScaleReader.Hidden a,ScaleReader.Hidden b){menu++;opened=true;return true;}
  public boolean nav(ScaleReader.Strip a,ScaleReader.Strip b,boolean c){
    if(c){
      center++;
      if(!fault.equals("unchanged"))idx=(idx+1)%3;
      if(fault.equals("lose-after"))other=true;
      return !fault.equals("bad-center-ack");
    }
    move++;
    return !fault.equals("bad-right-ack");
  }
  public boolean hide(ScaleReader.Strip a,ScaleReader.Strip b){
    back++;
    if(!fault.equals("stay-open"))opened=false;
    if(fault.equals("bad-exit-owner"))other=true;
    return !fault.equals("bad-back-ack");
  }
  static ScaleActorHost test(String err,int from,boolean startVisible,boolean change,ScaleActor.Result goal){
    var run=new ScaleActorHost(err,from,startVisible);
    var out=ScaleActor.run(run,MODES.get(from),change,run.clock+6900);
    if(out.result()!=goal)throw new AssertionError(err+":"+out.result()+" vs "+goal);
    if(goal==ScaleActor.Result.READY&&(run.center!=(change?1:0)||run.back!=1||run.menu!=(startVisible?0:1)
       ||!out.to().equals(MODES.get(change?(from+1)%3:from))||out.owner()==null))
      throw new AssertionError("duplicated normal actions");
    return run;
  }
  static void need(boolean b){if(!b)throw new AssertionError("unsafe actions");}
  public static void main(String[] a){
    for(int n=0;n<3;n++)test("",n,false,true,ScaleActor.Result.READY);
    test("",0,true,false,ScaleActor.Result.READY);
    test("slow",1,false,true,ScaleActor.Result.READY);
    var r=test("no-owner",0,false,true,ScaleActor.Result.HIDDEN_OWNER_UNWITNESSED);
    need(r.menu==0&&r.move==0&&r.center==0&&r.back==0);
    r=test("lose-owner",0,false,true,ScaleActor.Result.FOCUS_UNWITNESSED);
    need(r.move==1&&r.center==0&&r.back==0);
    r=test("bad-right-ack",0,true,true,ScaleActor.Result.KEY_UNACKNOWLEDGED);
    need(r.move==1&&r.center==0&&r.back==0);
    r=test("freeze",0,false,true,ScaleActor.Result.FOCUS_UNWITNESSED);
    need(r.move==1&&r.center==0&&r.back==0);
    r=test("unchanged",1,true,true,ScaleActor.Result.MODE_UNWITNESSED);
    need(r.center==1&&r.back==0);
    r=test("lose-after",1,true,true,ScaleActor.Result.MODE_UNWITNESSED);
    need(r.center==1&&r.back==0);
    r=test("bad-center-ack",1,true,true,ScaleActor.Result.KEY_UNACKNOWLEDGED);
    need(r.center==1&&r.back==0);
    r=test("stay-open",1,true,true,ScaleActor.Result.RESTORE_UNWITNESSED);
    need(r.center==1&&r.back==1);
    r=test("bad-exit-owner",1,true,true,ScaleActor.Result.RESTORE_UNWITNESSED);
    need(r.center==1&&r.back==1);
    r=test("bad-back-ack",1,true,true,ScaleActor.Result.RESTORE_UNWITNESSED);
    need(r.center==1&&r.back==1);
    r=new ScaleActorHost("",0,false);
    need(ScaleActor.run(r,"Zoom",true,12900).result()==ScaleActor.Result.MODE_REFUSED);
    need(r.center==0&&r.back==0);
    System.out.println("P05_SCALE_ACTOR HOST 16/16; unchanged owner, one genuine operation plan and no extra input on refusal");
  }
}
