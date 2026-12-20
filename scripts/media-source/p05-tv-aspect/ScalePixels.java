package org.fingmi593.wholeproof;
import java.util.Arrays;
import java.util.function.IntBinaryOperator;

/** Only classifies authored synthetic composited frames. No controls or pixel export. */
final class ScalePixels {
  enum Mode { FIT, FILL, ZOOM }
  record Verdict(Mode mode, int phase) {}
  private static final double[] ANCHORS={.056,.151,.278,.399,.523,.644,.748,.852,.944};
  private static final int[] LEVEL={34,73,116,164,213};
  private static final float ASPECT=320f/240f;

  private static int light(int argb){
    return (((argb>>16)&255)*54+((argb>>8)&255)*183+(argb&255)*19+128)>>8;
  }

  static Verdict classify(IntBinaryOperator image,int w,int h,int left,int top,int right,int bottom){
    if(image==null||left<0||top<0||right>w||bottom>h||w>4096||h>4096)return null;
    int vw=right-left,vh=bottom-top;
    if(vw<640||vh<360||Math.abs(ASPECT/((float)vw/vh)-1)<.09)return null;
    Verdict only=null;
    for(Mode mode:Mode.values()){
      for(int phase=0;phase<2;phase++){
        if(!match(image,left,top,vw,vh,mode,phase))continue;
        if(only!=null)return null;
        only=new Verdict(mode,phase);
      }
    }
    return only;
  }

  private static boolean match(IntBinaryOperator image,int left,int top,int vw,int vh,Mode mode,int phase){
    int width=vw,height=vh;
    float deform=ASPECT/((float)vw/vh)-1;
    if(mode==Mode.FIT){if(deform>0)height=(int)(vw/ASPECT);else width=(int)(vh*ASPECT);}
    if(mode==Mode.ZOOM){if(deform>0)width=(int)(vh*ASPECT);else height=(int)(vw/ASPECT);}
    double dx=(vw-width)/2d,dy=(vh-height)/2d;
    int good=0; var samples=new int[49];
    for(double ay:ANCHORS)for(double ax:ANCHORS){
      int x=(int)(vw*ax),y=(int)(vh*ay);
      double a=(x-dx)/width,b=(y-dy)/height;
      int expected;
      if(a>0&&a<1&&b>0&&b<1){
        double rx=a*8%1,ry=b*6%1;
        if(Math.min(Math.min(rx,1-rx),Math.min(ry,1-ry))<.095)continue;
        int col=(int)(a*8),row=(int)(b*6);
        expected=LEVEL[(3*col+2*row+col*row%3+phase*(2+col%2))%LEVEL.length];
      }else{
        if(Math.min(Math.min(Math.abs(a),Math.abs(1-a)),Math.min(Math.abs(b),Math.abs(1-b)))<=.025)continue;
        // Accept genuine black or near-black bars; non-video chrome is not accepted.
        expected=-1;
      }
      int i=0;
      for(int yy=y-3;yy<=y+3;yy++)for(int xx=x-3;xx<=x+3;xx++)
        samples[i++]=light(image.applyAsInt(left+xx,top+yy));
      Arrays.sort(samples);
      if((expected<0?samples[24]>20:Math.abs(samples[24]-expected)>9)
          ||samples[44]-samples[4]>16)return false;
      good++;
    }
    return good>=30;
  }
}
