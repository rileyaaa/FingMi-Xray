import androidx.media3.mpvplayer.audio.MpvAudioFilter;
import java.util.Locale;
public final class Contract {
  private static int passes;
  private static void check(boolean value) { if (!value) throw new AssertionError(); passes++; }
  private static void rejects(Runnable call) {
    try { call.run(); } catch (IllegalArgumentException | IllegalStateException | NullPointerException e) { passes++; return; }
    throw new AssertionError("accepted invalid input");
  }
  public static void main(String[] args) {
    Locale.setDefault(Locale.GERMANY);
    String expected = "dynaudnorm@loudness=targetrms=0.125:maxgain=4.0";
    MpvAudioFilter a = new MpvAudioFilter.Builder().addDynamicNormalization("loudness", 0.125, 4.0).build();
    check(a.getFilter().equals("lavfi=[" + expected + "]"));
    check(a.getGraphKey().equals(expected));
    check(a.getCommands().isEmpty());
    check(a.getLabeledFilter().equals("@media3_audio_effect:lavfi=[" + expected + "]"));
    check(new MpvAudioFilter.Builder().addDynamicNormalization("loudness", 0.125, 4.0).build().getGraphKey().equals(a.getGraphKey()));
    check(!new MpvAudioFilter.Builder().addDynamicNormalization("loudness", 0.126, 4.0).build().getGraphKey().equals(a.getGraphKey()));
    check(!new MpvAudioFilter.Builder().addDynamicNormalization("loudness", 0.125, 4.1).build().getGraphKey().equals(a.getGraphKey()));
    check(!new MpvAudioFilter.Builder().build().getGraphKey().equals(a.getGraphKey()));
    check(new MpvAudioFilter.Builder().addDynamicNormalization("x", -0.0, 1.0).build().getGraphKey().equals("dynaudnorm@x=targetrms=0.0:maxgain=1.0"));
    check(new MpvAudioFilter.Builder().addDynamicNormalization("x", 1.0, 100.0).build().getGraphKey().equals("dynaudnorm@x=targetrms=1.0:maxgain=100.0"));
    check(new MpvAudioFilter.Builder().addChannelMix(new float[][]{{1}}).addDynamicNormalization("loudness", .125, 4).build().getFilter().equals("lavfi=[pan=mono|c0=c0,"+expected+"]"));
    for (double x : new double[]{Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY, -.001, 1.001}) rejects(() -> new MpvAudioFilter.Builder().addDynamicNormalization("x", x, 4));
    for (double x : new double[]{Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY, .999, 100.001}) rejects(() -> new MpvAudioFilter.Builder().addDynamicNormalization("x", .125, x));
    for (String x : new String[]{"", "a,b", "a:b", "a]", null}) rejects(() -> new MpvAudioFilter.Builder().addDynamicNormalization(x, .125, 4));
    MpvAudioFilter.Builder b = new MpvAudioFilter.Builder(); b.build(); rejects(() -> b.addDynamicNormalization("x", .125, 4));
    System.out.println("PASS_DYNAMIC_NORMALIZATION_CONTRACT " + passes);
    System.out.println(expected);
  }
}
