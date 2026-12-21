package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.os.SystemClock;
import java.util.List;
import java.util.ArrayList;

/** Four visible aspect modes and synthetic frames under one retained Android root. */
final class ScaleWhole {
  static final String MODE="PV_MODE_FULL";
  // MediaSession publishes separately from composed images. Reserve bounded
  // time before and after the shots to bracket both with fresh observations.
  private static final long LEAD=3700, GAP=5200, TAIL=4500, FLANK=620;
  static final String REJECTED="P05_MODE_ORDERED_UNWITNESSED";
  static final String PREFIX="P05_MODE_BATCH_PRIVATE;";
  static final List<String> PREVIOUS=List.of("Original","Original","Fill","Zoom");
  static final List<String> NEXT=List.of("Original","Fill","Zoom","Original");
  static final List<ScalePixels.Mode> MODES=List.of(ScalePixels.Mode.FIT,ScalePixels.Mode.FILL,
                                                    ScalePixels.Mode.ZOOM,ScalePixels.Mode.FIT);
  interface Device {
    long now();
    void sleep(long ms);
    ScaleReader.Hidden current();
    ScaleActor.Outcome action(String from,boolean use,long stop);
    ScaleReader.Optical capture(ScaleReader.Hidden expect);
  }
  record Frame(int phase,long begin,long finish) {}
  record Stage(long sent,Frame one,Frame two) {}

  private static Stage photos(Device d,ScaleReader.Hidden keep,ScalePixels.Mode mode,long sent,long end){
    if(d.now()+LEAD>=end||!keep.equals(d.current()))return null;
    d.sleep(LEAD);
    Frame first=null;int tries=0;
    var phaseRun=new ArrayList<Frame>(8);
    while(d.now()+130<end&&tries++<35){
      if(!keep.equals(d.current()))return null;
      var got=d.capture(keep);
      if(!keep.equals(d.current())||d.now()>=end)return null;
      if(got!=null&&got.verdict().mode()==mode&&got.begin()>0&&got.finish()>got.begin()&&
             got.finish()-got.begin()<=900&&got.finish()<=d.now()&&(sent==0||got.begin()>=sent)){
        var newest=new Frame(got.verdict().phase(),got.begin(),got.finish());
        if(!phaseRun.isEmpty()&&phaseRun.get(0).phase()!=newest.phase())phaseRun.clear();
        // Select the middle shutter only when the same normal composed
        // phase has visibly lasted on both sides. Keep at most eight
        // tiny timing records, never frame data or unrelated widgets.
        Frame full=null;
        for(int i=phaseRun.size()-1;i>0;i--){
          var mid=phaseRun.get(i);
          if(mid.begin()-phaseRun.get(0).finish()>=FLANK && newest.begin()-mid.finish()>=FLANK){
            full=mid;break;
          }
        }
        if(phaseRun.size()==8)phaseRun.remove(0);
        phaseRun.add(newest);
        if(full!=null){
          if(first==null)first=full;
          else if(full.begin()-first.finish()>=GAP&&full.phase()==1-first.phase()){
            return new Stage(sent,first,full);
          }else if(full.phase()==first.phase()&&full.begin()-first.finish()>=6200)first=full;
        }
      }else phaseRun.clear();
      d.sleep(350);
    }
    return null;
  }

  static List<Stage> run(Device d,long end) {
    var root=d.current();
    if(root==null||end-d.now()<20000||end-d.now()>98000)return List.of();
    var sequence=new ArrayList<Stage>();
    for(int i=0;i<4;i++){
      long start=d.now(),cut=Math.min(end,start+7300);
      if(!root.equals(d.current())||cut-start<900)return List.of();
      var mode=d.action(PREVIOUS.get(i),i!=0,cut);
      if(d.now()>=cut||mode.result()!=ScaleActor.Result.READY||!root.equals(mode.owner())
            ||!PREVIOUS.get(i).equals(mode.from())||!NEXT.get(i).equals(mode.to())
            ||(i==0?mode.acknowledged()!=0:mode.acknowledged()<=start||mode.acknowledged()>d.now()))
        return List.of();
      var pics=photos(d,root,MODES.get(i),mode.acknowledged(),Math.min(end,d.now()+14700));
      if(pics==null||d.now()+TAIL>=end||!root.equals(d.current()))return List.of();
      d.sleep(TAIL);  // No key before the host has time to see a fresh post-pulse publication.
      if(d.now()>=end||!root.equals(d.current()))return List.of();
      sequence.add(pics);
    }
    return List.copyOf(sequence);
  }

  static String android(UiAutomation ui) {
    var device=new Device(){
      public long now(){return SystemClock.elapsedRealtime();}
      public void sleep(long ms){SystemClock.sleep(ms);}
      public ScaleReader.Hidden current(){return ScaleReader.hidden(ui);}
      public ScaleActor.Outcome action(String from,boolean use,long stop){
        return ScaleActor.run(ScaleActor.android(ui),from,use,stop);
      }
      public ScaleReader.Optical capture(ScaleReader.Hidden expected){return ScaleReader.observe(ui,expected);}
    };
    var out=run(device,device.now()+89500);
    if(out.size()!=4)return REJECTED;
    var rows=new ArrayList<String>();
    for(var stage:out){
      var a=stage.one();var b=stage.two();
      rows.add(stage.sent()+","+a.phase()+","+a.begin()+","+a.finish()+","+b.phase()+","+b.begin()+","+b.finish());
    }
    return PREFIX+String.join(";",rows);
  }
}
