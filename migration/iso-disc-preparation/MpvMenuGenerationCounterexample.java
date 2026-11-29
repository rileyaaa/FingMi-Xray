/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer.nativebridge;

/** Source-level counterexample, not a native event trace. */
public final class MpvMenuGenerationCounterexample {
  public static void main(String[] args) {
    MpvLoadGeneration generation = new MpvLoadGeneration();
    generation.onLoadRequested();
    generation.onStartFile();
    long first = generation.captureActive();
    generation.onLoadRequested();
    if (generation.isCurrent(first)) throw new AssertionError("old captured generation accepted");
    generation.onStartFile();
    long second = generation.captureActive();
    if (!generation.isCurrent(second) || first == second) throw new AssertionError("sequential load");
    System.out.println("PASS_MPV_GENERATION_SEQUENTIAL_CONTRAST");
    MpvLoadGeneration overlap = new MpvLoadGeneration();
    overlap.onLoadRequested(); // A, before native START_FILE delivery
    overlap.onLoadRequested(); // B, before A's delayed START_FILE delivery
    overlap.onStartFile(); // The fixed callback carries no playlist entry identity.
    long attributedA = overlap.captureActive();
    overlap.onStartFile(); // B's START_FILE is indistinguishable here.
    long attributedB = overlap.captureActive();
    if (attributedA != attributedB || !overlap.isCurrent(attributedA)) {
      throw new AssertionError("fixed source counterexample no longer reproduced");
    }
    System.out.println("PASS_REPRODUCED_MPV_START_FILE_AMBIGUITY A=" + attributedA
        + " B=" + attributedB + " SYNTHETIC_SCHEDULE_NOT_NATIVE_EVENT_TRACE");
  }
}
