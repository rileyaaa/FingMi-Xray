/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.trackselection;

import java.nio.file.Path;
import java.util.Arrays;

/** Executes the actual AGP AAR policy class. Android renderer activation is a separate gate. */
public final class SecondaryTextPolicyContract {
  private static int checks;

  private static void check(boolean condition, String label) {
    if (!condition) throw new AssertionError(label);
    checks++;
  }

  public static void main(String[] args) throws Exception {
    Path actual = Path.of(SecondaryTextPolicy.class.getProtectionDomain().getCodeSource()
        .getLocation().toURI()).toRealPath();
    check(actual.equals(Path.of(args[0]).toRealPath()), "actual AAR code source");
    for (int mask = 0; mask < 32; mask++) {
      boolean[] supported = new boolean[5];
      for (int i = 0; i < supported.length; i++) supported[i] = (mask & (1 << i)) != 0;
      boolean[] copy = supported.clone();
      for (int primary = -1; primary <= 5; primary++) {
        for (int requested = -2; requested <= 5; requested++) {
          for (boolean auto : new boolean[]{false, true}) {
            for (boolean enabled : new boolean[]{false, true}) {
              int expected = -1;
              if (enabled && primary >= 0 && primary < 5 && supported[primary]) {
                if (requested == -1 && auto) {
                  for (int i = 0; i < 5; i++)
                    if (i != primary && supported[i]) { expected = i; break; }
                } else if (requested >= 0 && requested < 5 && requested != primary
                    && supported[requested]) expected = requested;
              }
              check(SecondaryTextPolicy.secondary(primary, requested, auto, enabled, supported)
                  == expected, "selection mask=" + mask + " primary=" + primary + " requested=" + requested);
            }
          }
        }
        for (int previous = -1; previous <= 5; previous++) {
          for (boolean cleared : new boolean[]{false, true})
            for (boolean disabled : new boolean[]{false, true})
              for (boolean same : new boolean[]{false, true}) {
                int expected = primary == -1 && cleared && !disabled && same && previous >= 0
                    && previous < 5 && supported[previous] ? previous : -1;
                check(SecondaryTextPolicy.promoted(primary, cleared, disabled, same, previous,
                    supported) == expected, "promotion media generation");
              }
        }
      }
      check(Arrays.equals(supported, copy), "input support not modified");
    }
    System.out.println("PASS_SECONDARY_TEXT_POLICY_ACTUAL_AAR " + checks);
  }
}
