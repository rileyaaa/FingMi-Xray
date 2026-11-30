// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

/** Timestamp quantization and wrap; no Android renderer or physical presentation. */
public final class SourceClockContract {
  private static int checks;
  private static void check(boolean ok,String why){checks++;if(!ok)throw new AssertionError(why);}
  public static void main(String[] args){
    long mask=(1L<<33)-1;
    for(long raw:new long[]{0,1,2,8,9,10,89999,90000,90001,mask-1,mask,mask+1,mask+2,-1,-2,-90001}){
      // Equivalent truncation to the fixed TimestampAdjuster.ptsToUs conversion.
      long microseconds=raw*100/9;
      for(long offset:new long[]{0,-1234567,90000000000L})
        check(HdmvSourceClock.rendererUsToPts90k(microseconds+offset,offset)==(raw&mask),"raw ticks "+raw);
    }
    try {HdmvSourceClock.rendererUsToPts90k(Long.MAX_VALUE,-1);throw new AssertionError("overflow accepted");}
    catch(ArithmeticException expected){checks++;}
    System.out.println("PASS_HDMV_SOURCE_CLOCK checks="+checks+" QUANTIZATION_ONLY_NOT_RENDERER_BINDING");
  }
}
