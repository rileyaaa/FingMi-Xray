package org.fingmi593.wholeproof;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
/** Host read of one bounded legacy API30, RGBA/sRGB synthetic raster. */
final class RawScaleFrame {
  static int n(String s) {
    if(!s.matches("[0-9]{1,4}"))throw new IllegalArgumentException("BAD_INT");
    return Integer.parseInt(s);
  }
  static void run(String[] a,InputStream stream) throws Exception {
    if(a.length!=6)throw new IllegalArgumentException("SHAPE");
    int w=n(a[0]),h=n(a[1]),l=n(a[2]),t=n(a[3]),r=n(a[4]),b=n(a[5]);
    if(w<320||h<240||w>1920||h>1920||4L*w*h+16>8_000_000||l<0||t<0||r>w||b>h||l>=r||t>=b)
      throw new IllegalArgumentException("GEOMETRY");
    byte[] header=stream.readNBytes(16);
    if(header.length!=16)throw new IllegalArgumentException("HEADER");
    var p=ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN);
    if(p.getInt()!=w||p.getInt()!=h||p.getInt()!=1||p.getInt()!=1)
      throw new IllegalArgumentException("FORMAT");
    int count=4*w*h;
    byte[] frame=stream.readNBytes(count+1);
    if(frame.length!=count)throw new IllegalArgumentException("BOUNDS");
    var visible=ScalePixels.classify((x,y)->{
      int j=(y*w+x)*4;
      if((frame[j+3]&255)<250)throw new IllegalArgumentException("TRANSPARENT");
      return ((frame[j+3]&255)<<24)|((frame[j]&255)<<16)|((frame[j+1]&255)<<8)|(frame[j+2]&255);
    },w,h,l,t,r,b);
    System.out.println(visible==null?"RAW_ASPECT_UNWITNESSED":"RAW_ASPECT_"+visible.mode()+"_"+visible.phase());
  }
  public static void main(String[] a) {
    try {run(a,System.in);}
    catch(Exception e){System.out.println("RAW_ASPECT_REFUSED");}
  }
}
