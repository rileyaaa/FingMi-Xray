package org.fingmi593.wholeproof;

import java.util.List;
import android.graphics.Rect;

final class ScaleWholeHost implements ScaleWhole.Device {
  final String fault;
  long time=6000;
  int actions,frames,phaseStart;
  static ScaleReader.Hidden root(boolean different){
    return new ScaleReader.Hidden(new ScaleReader.Scope(different?67:65,null,null,null,null,null),null);
  }
  ScaleWholeHost(String f){fault=f;}
  public long now(){return time;}
  public void sleep(long ms){time+=ms;}
  public ScaleReader.Hidden current(){
    if(fault.equals("missing"))return null;
    return root(fault.equals("owner-between-frames")&&frames==2||
                fault.equals("owner-after-second-operation")&&actions==2);
  }
  public ScaleActor.Outcome action(String from,boolean use,long stop){
    int n=actions++;
    time+=680;
    phaseStart=frames;
    if(fault.equals("cut-gesture"))time=stop+1;
    return new ScaleActor.Outcome(ScaleActor.Result.READY,from,ScaleWhole.NEXT.get(n),
        use&&!fault.equals("no-ack")?time-88:0,root(false));
  }
  public ScaleReader.Optical capture(ScaleReader.Hidden keep){
    int local=frames++-phaseStart;
    long start=time;
    time+=75;
    return new ScaleReader.Optical(new ScalePixels.Verdict(
        fault.equals("wrong-projection")&&actions==2?ScalePixels.Mode.FIT:ScaleWhole.MODES.get(actions-1),
        fault.equals("frozen")||local<7?0:1),start,time);
  }
  public static void main(String[] args){
    var ok=new ScaleWholeHost("");
    var steps=ScaleWhole.run(ok,95500);
    if(steps.size()!=4||ok.actions!=4||steps.get(0).sent()!=0||steps.get(3).sent()<=steps.get(2).two().finish())
      throw new AssertionError("invalid baseline");
    for(int i=0;i<steps.size();i++){
      var current=steps.get(i);
      if(current.two().begin()-current.one().finish()<5200 ||
            (i>0 && current.sent()-steps.get(i-1).two().finish()<4500))
        throw new AssertionError("clock bracket dwell missing");
    }
    if(ok.now()-steps.get(3).two().finish()<4500)
      throw new AssertionError("last shutter did not reserve a new publication");
    String[] rejects={"owner-between-frames","owner-after-second-operation","missing","cut-gesture",
                      "no-ack","wrong-projection","frozen"};
    for(String f:rejects){
      var it=new ScaleWholeHost(f);
      if(!ScaleWhole.run(it,95500).isEmpty()||it.actions>2)throw new AssertionError(f);
    }
    System.out.println("P05_SCALE_SINGLE_ROOT_HOST 8/8; exact 4 modes, composed phase and clock inputs unverified on Android");
  }
}
