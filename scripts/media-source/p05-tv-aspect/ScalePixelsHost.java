package org.fingmi593.wholeproof;
import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.util.function.IntBinaryOperator;

final class ScalePixelsHost {
  public static void main(String[] args)throws Exception {
    try(DataInputStream stream=new DataInputStream(new BufferedInputStream(System.in))){
      int w=stream.readInt(),h=stream.readInt(),valid=0,reject=0;
      for(int index=0;index<24;index++){
        int mode=stream.readByte(),phase=stream.readByte();
        var pixels=stream.readNBytes(w*h);
        if(pixels.length!=w*h)throw new AssertionError("incomplete host test");
        IntBinaryOperator argb=(x,y)->(255<<24)|((pixels[y*w+x]&255)*65793);
        // Guest passes a same-owner crop entirely inside its screenshot. Test an
        // offset projection too, with the same exact authored pixels.
        IntBinaryOperator offset=(x,y)->argb.applyAsInt(x-12,y-24);
        var got=ScalePixels.classify(offset,w+28,h+52,12,24,w+12,h+24);
        if(mode>=0){
          if(got==null||got.mode().ordinal()!=mode||got.phase()!=phase)throw new AssertionError("missing true fixture "+index);
          if(ScalePixels.classify(argb,w,h,-1,0,w,h)!=null)throw new AssertionError("outside screen");
          if(ScalePixels.classify(argb,w,h,0,0,640,480)!=null)throw new AssertionError("equivalent ratio is not identifiable");
          valid++;
        }else{
          if(got!=null)throw new AssertionError("unexpected crop/phase approval "+index);
          reject++;
        }
      }
      if(stream.read()!=-1||valid!=6||reject!=18)throw new AssertionError("test input count");
      System.out.println("P05_COMPOSITOR_JAVA_HOST "+valid+"/6 actual images, "+reject+"/18 corrupt, wrong crop and no-pixel controls");
    }
  }
}
