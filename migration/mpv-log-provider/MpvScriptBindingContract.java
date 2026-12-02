// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.function.Predicate;

public final class MpvScriptBindingContract {
  private static int checks;

  private static void check(boolean result, String label) {
    ++checks;
    if (!result) throw new AssertionError(label);
  }

  public static void main(String[] args) {
    List<String[]> requests = new ArrayList<>();
    Predicate<String[]> queue = cmd -> { requests.add(cmd); return true; };
    String name = "tv_0123456789abcdef0123456789abcdef/run";
    check(MpvScriptBinding.submit("script-binding", name, queue), "queue accepted");
    check(requests.size() == 1 && Arrays.equals(requests.get(0),
        new String[] {"script-binding", name}), "exact native argv");
    check(!MpvScriptBinding.submit("script-binding", name, cmd -> {
      requests.add(cmd); return false;
    }), "queue rejection");
    check(requests.size() == 2, "no retry or fabricated completion");
    for (String invalid : new String[] {null, "", "run", "/run", "tv_/", "x/y\n", "x/y\u0000"}) {
      check(!MpvScriptBinding.submit("script-binding", invalid, queue), "invalid binding");
    }
    char[] longName = new char[257];
    Arrays.fill(longName, 'x'); longName[1] = '/';
    check(!MpvScriptBinding.submit("script-binding", new String(longName), queue), "length bound");
    check(requests.size() == 2, "invalid inputs never enqueued");
    String exact = "custom/action with space";
    check(MpvScriptBinding.submit("script-binding", exact, queue), "raw binding accepted");
    check(Arrays.equals(requests.get(2), new String[] {"script-binding", exact}), "argument not split");
    System.out.println("PASS_MPV_SCRIPT_BINDING " + checks + " LOCAL_QUEUE_CONTRACT_NOT_NATIVE_EXECUTION");
  }
}
