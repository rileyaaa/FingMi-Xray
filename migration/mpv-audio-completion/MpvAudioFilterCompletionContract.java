// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.function.Consumer;

public final class MpvAudioFilterCompletionContract {
  private static final String LABEL = "media3_audio_effect";
  private static int checks;

  private static void check(boolean condition, String label) {
    checks++;
    if (!condition) throw new AssertionError(label);
  }

  private static List<String> command(String key, String value, String target) {
    return Arrays.asList("af-command", LABEL, key, value, target);
  }

  private static MpvAudioFilterCompletion.Graph graph(String graph, String a, String b) {
    return new MpvAudioFilterCompletion.Graph("@" + LABEL + ":lavfi=[" + graph + ":" + a + ":" + b + "]", graph,
        Arrays.asList(command("g", a, "equalizer@one"), command("volume", b, "volume@two")));
  }

  private static final MpvAudioFilterCompletion.Graph A = graph("eq", "1", "2");
  private static final MpvAudioFilterCompletion.Graph B = graph("eq", "3", "4");
  private static final MpvAudioFilterCompletion.Graph C = graph("eq", "5", "6");
  private static final MpvAudioFilterCompletion.Graph D = graph("other", "7", "8");
  private static final MpvAudioFilterCompletion.Graph EMPTY = new MpvAudioFilterCompletion.Graph("", "", new ArrayList<>());

  private static final class Harness {
    final Object session = new Object();
    final List<Boolean> events = new ArrayList<>();
    final List<String[]> commands = new ArrayList<>();
    final List<Consumer<Boolean>> callbacks = new ArrayList<>();
    final List<MpvAudioFilterCompletion.Owner> owners = new ArrayList<>();
    MpvAudioFilterCompletion.Owner owner;
    boolean accept = true;
    final MpvAudioFilterCompletion completion = new MpvAudioFilterCompletion(LABEL, () -> owner,
        (identity, command, callback) -> {
          commands.add(command.clone()); callbacks.add(callback); owners.add(identity);
          return accept;
        });

    Harness() { completion.setListener(events::add); }
    void file(long request, long entry) { owner = new MpvAudioFilterCompletion.Owner(session, request, entry); }
    void reply(int index, boolean ok) { callbacks.get(index).accept(ok); }
    void last(boolean ok) { reply(callbacks.size()-1, ok); }
    void argv(String label, String... expected) {
      check(Arrays.equals(commands.get(commands.size()-1), expected), label);
    }
    void count(int commandCount, int eventCount, String label) {
      check(commands.size() == commandCount && events.size() == eventCount, label);
    }
    void initial() {
      file(1, 1);
      check(completion.request(A), "initial admission");
      argv("initial graph argv", "af", "add", "@" + LABEL + ":lavfi=[eq:1:2]");
      count(1, 0, "queue not completion");
      last(true);
      check(events.equals(Arrays.asList(true)), "initial actual receipt");
    }
  }

  public static void main(String[] args) {
    Harness h = new Harness();
    check(h.completion.request(A), "deferred before file");
    h.count(0, 0, "no owner no commands");
    h.initial();
    check(h.completion.request(A), "same confirmed graph");
    h.count(1, 1, "no duplicate or fake receipt");
    check(h.completion.request(B), "runtime update admission");
    h.argv("first runtime command", "af-command", LABEL, "g", "3", "equalizer@one");
    h.count(2, 1, "one command in flight");
    h.reply(1, true);
    h.argv("second runtime command", "af-command", LABEL, "volume", "4", "volume@two");
    h.count(3, 1, "partial success not applied");
    h.reply(1, true);
    h.count(3, 1, "duplicate step receipt ignored");
    h.reply(2, false);
    check(h.events.equals(Arrays.asList(true, false)), "partial native failure");
    check(h.completion.request(B), "retry after partial failure");
    h.argv("partial failure rebuild", "af", "add", "@" + LABEL + ":lavfi=[eq:3:4]");
    h.last(true);
    check(h.events.equals(Arrays.asList(true, false, true)), "rebuild actual success");
    check(h.completion.request(D), "new graph");
    h.argv("replace own label only", "af", "add", "@" + LABEL + ":lavfi=[other:7:8]");
    h.last(true);
    check(h.completion.request(EMPTY), "clear graph");
    h.argv("remove own label only", "af", "remove", "@" + LABEL);
    h.last(true);
    check(h.events.size()==5 && h.events.get(4), "remove actual success");

    h = new Harness(); h.initial();
    check(h.completion.request(B), "update before replacement");
    check(h.completion.request(C), "coalesce latest graph");
    h.count(2, 1, "do not enqueue parallel transaction");
    h.reply(1, true);
    h.argv("replace partially changed graph", "af", "add", "@" + LABEL + ":lavfi=[eq:5:6]");
    h.count(3, 1, "superseded no success");
    h.reply(1, false);
    h.count(3, 1, "superseded duplicate no failure");
    h.last(true);
    check(h.events.equals(Arrays.asList(true, true)), "latest graph only");

    h = new Harness(); h.initial();
    check(h.completion.request(B), "update before rejected second");
    h.accept = false;
    h.last(true);
    h.count(3, 2, "second queue failure");
    check(!h.events.get(1), "second rejection is failure");
    h.reply(2, true);
    h.count(3, 2, "rejected late success ignored");
    h.accept = true;
    check(h.completion.request(B), "retry rejected second");
    h.argv("rejection rebuild", "af", "add", "@" + LABEL + ":lavfi=[eq:3:4]");
    h.last(true);

    h = new Harness(); h.initial();
    check(h.completion.request(B), "update before media change");
    h.file(2, 1);
    h.reply(1, true);
    h.count(2, 1, "stale file receipt ignored");
    check(h.completion.request(B), "new file needs graph");
    h.argv("new file rebuild", "af", "add", "@" + LABEL + ":lavfi=[eq:3:4]");
    h.last(true);
    check(h.events.size()==2 && h.events.get(1), "new file receipt");
    check(h.completion.request(C), "update before native session change");
    h.owner = new MpvAudioFilterCompletion.Owner(new Object(), 2, 1);
    h.last(true);
    h.count(4, 2, "new session same numeric IDs stale");
    check(h.completion.request(C), "new session apply");
    h.argv("new session rebuild", "af", "add", "@" + LABEL + ":lavfi=[eq:5:6]");
    h.last(true);
    check(h.events.size()==3, "new session actual reply");
    check(h.completion.request(B), "update before redirect");
    h.owner = new MpvAudioFilterCompletion.Owner(h.session, 2, 2);
    h.last(false);
    h.count(6, 3, "redirect old receipt ignored");
    check(h.completion.request(B), "redirect apply");
    h.argv("redirect rebuild", "af", "add", "@" + LABEL + ":lavfi=[eq:3:4]");
    h.last(true);
    check(h.completion.request(C), "update before release");
    h.completion.release();
    h.last(true);
    h.count(8, 4, "release discards pending");
    check(!h.completion.request(D), "released admission rejected");
    h.count(8, 4, "released no extra command");

    h = new Harness(); h.initial();
    check(h.completion.request(B), "update before output unknown");
    h.completion.defer();
    h.last(true);
    h.count(2, 1, "unknown output stops remaining steps");
    check(h.completion.request(EMPTY), "passthrough clear");
    h.argv("passthrough remove", "af", "remove", "@" + LABEL);
    h.last(true);
    check(h.events.equals(Arrays.asList(true, true)), "passthrough receipt");
    h.completion.reset();
    check(h.completion.request(EMPTY), "per-file options not applied proof");
    h.argv("reset clear reconciliation", "af", "remove", "@" + LABEL);
    h.last(true);

    h = new Harness(); h.initial();
    h.file(1, 1); // A freshly constructed token for the same owner is equivalent.
    check(h.completion.request(B), "complete two-step runtime update");
    h.argv("same owner first delta", "af-command", LABEL, "g", "3", "equalizer@one");
    h.last(true);
    h.count(3, 1, "first success still pending");
    h.last(true);
    check(h.events.equals(Arrays.asList(true, true)), "all runtime replies confirmed");
    check(h.completion.request(B), "confirmed runtime no repeat");
    h.count(3, 2, "completed runtime deduplicated");
    check(h.completion.request(C), "new update before stale error");
    check(h.completion.request(A), "newest target supersedes");
    h.last(false);
    h.argv("superseded failure rebuilds latest", "af", "add", "@" + LABEL + ":lavfi=[eq:1:2]");
    h.count(5, 2, "superseded error not delivered");
    h.last(true);
    check(h.events.equals(Arrays.asList(true, true, true)), "latest native receipt after error");
    check(h.completion.request(B), "pending before new owner requests");
    h.file(2, 2);
    check(h.completion.request(D), "new owner already submitted");
    h.reply(5, true);
    h.count(7, 3, "old transaction cannot complete current transaction");
    h.last(true);
    check(h.events.size()==4, "new transaction still completes");

    h = new Harness(); h.file(9, 10); h.accept = false;
    check(!h.completion.request(A), "initial queue rejection returned");
    check(h.events.equals(Arrays.asList(false)), "initial queue rejection failure");
    h.last(true);
    h.count(1, 1, "rejected first late reply ignored");
    System.out.println("PASS_MPV_AUDIO_FILTER_COMPLETION " + checks + " LOCAL_JVM_NOT_NATIVE_AUDIO");
  }
}
