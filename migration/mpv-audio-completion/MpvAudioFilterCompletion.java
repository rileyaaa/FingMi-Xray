// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.Supplier;

/** Application-looper coordinator; command receipts are not decoded-audio proof. */
public final class MpvAudioFilterCompletion {
  public static final class Owner {
    private final Object session;
    private final long request;
    private final long entry;

    public Owner(Object session, long request, long entry) {
      this.session = Objects.requireNonNull(session);
      if (request <= 0 || entry <= 0) throw new IllegalArgumentException("file identity");
      this.request = request;
      this.entry = entry;
    }

    @Override public boolean equals(Object value) {
      if (!(value instanceof Owner)) return false;
      Owner other = (Owner) value;
      return session == other.session && request == other.request && entry == other.entry;
    }

    @Override public int hashCode() {
      return Objects.hash(System.identityHashCode(session), request, entry);
    }
  }

  public static final class Graph {
    private final String filter;
    private final String key;
    private final List<List<String>> commands;

    public Graph(String filter, String key, List<List<String>> commands) {
      this.filter = Objects.requireNonNull(filter);
      this.key = Objects.requireNonNull(key);
      List<List<String>> copy = new ArrayList<>();
      for (List<String> command : commands) {
        if (command.size() != 5 || !"af-command".equals(command.get(0))) {
          throw new IllegalArgumentException("audio command argv");
        }
        for (String argument : command) Objects.requireNonNull(argument);
        copy.add(Collections.unmodifiableList(new ArrayList<>(command)));
      }
      this.commands = Collections.unmodifiableList(copy);
    }

    @Override public boolean equals(Object value) {
      if (!(value instanceof Graph)) return false;
      Graph other = (Graph) value;
      return filter.equals(other.filter) && key.equals(other.key) && commands.equals(other.commands);
    }

    @Override public int hashCode() {
      return Objects.hash(filter, key, commands);
    }
  }

  public interface Queue {
    boolean submit(Owner owner, String[] command, Consumer<Boolean> reply);
  }

  public interface Listener {
    void onApplied(boolean success);
  }

  private static final class Transaction {
    final Owner owner;
    final Graph target;
    final List<String[]> commands;
    int index;

    Transaction(Owner owner, Graph target, List<String[]> commands) {
      this.owner = owner;
      this.target = target;
      this.commands = commands;
    }
  }

  private final String label;
  private final Supplier<Owner> currentOwner;
  private final Queue queue;
  private Owner owner;
  private Graph desired;
  private Graph confirmed;
  private Transaction active;
  private Listener listener;
  private boolean released;

  public MpvAudioFilterCompletion(String label, Supplier<Owner> currentOwner, Queue queue) {
    this.label = Objects.requireNonNull(label);
    this.currentOwner = Objects.requireNonNull(currentOwner);
    this.queue = Objects.requireNonNull(queue);
  }

  public void setListener(Listener listener) {
    if (!released) this.listener = listener;
  }

  /** File submission and session invalidation never imply applied options. */
  public void reset() {
    owner = null;
    desired = null;
    confirmed = null;
    active = null;
  }

  public void release() {
    released = true;
    listener = null;
    reset();
  }

  private void refreshOwner() {
    Owner now = currentOwner.get();
    if (!Objects.equals(owner, now)) {
      reset();
      owner = now;
    }
  }

  /** Output identity unavailable: don't submit more steps until it is known. */
  public void defer() {
    if (released) return;
    refreshOwner();
    desired = null;
  }

  /** Returns admission (including deferred/coalesced work), not command completion. */
  public boolean request(Graph target) {
    if (released) return false;
    Objects.requireNonNull(target);
    refreshOwner();
    desired = target;
    return reconcile();
  }

  private boolean reconcile() {
    if (owner == null || desired == null || active != null || desired.equals(confirmed)) return true;
    Transaction transaction = new Transaction(owner, desired, plan(confirmed, desired));
    active = transaction;
    return submit(transaction);
  }

  private List<String[]> plan(Graph before, Graph target) {
    if (target.filter.isEmpty()) {
      return Collections.singletonList(new String[] {"af", "remove", "@" + label});
    }
    if (before != null && !before.filter.isEmpty() && before.key.equals(target.key)
        && before.commands.size() == target.commands.size()) {
      List<String[]> changes = new ArrayList<>();
      boolean sameCommands = true;
      for (int i = 0; i < target.commands.size(); i++) {
        List<String> old = before.commands.get(i), next = target.commands.get(i);
        if (!old.get(1).equals(next.get(1)) || !old.get(2).equals(next.get(2))
            || !old.get(4).equals(next.get(4))) {
          sameCommands = false;
          break;
        }
        if (!old.equals(next)) changes.add(next.toArray(new String[0]));
      }
      if (sameCommands && !changes.isEmpty()) return changes;
    }
    // Fixed mpv replaces the matching label in place. Never clear other filters.
    return Collections.singletonList(new String[] {"af", "add", target.filter});
  }

  private boolean submit(Transaction transaction) {
    int index = transaction.index;
    boolean accepted = queue.submit(transaction.owner, transaction.commands.get(index),
        success -> reply(transaction, index, success));
    if (!accepted) reply(transaction, index, false);
    return accepted;
  }

  private void reply(Transaction transaction, int index, boolean success) {
    if (released || active != transaction || transaction.index != index) return;
    if (!Objects.equals(transaction.owner, currentOwner.get())) {
      reset();
      return;
    }
    boolean latest = transaction.target.equals(desired);
    if (!success) {
      // A failed command can follow earlier successful steps. No complete graph is known.
      confirmed = null;
      active = null;
      if (latest) notifyListener(false);
      else reconcile();
      return;
    }
    transaction.index++;
    if (transaction.index == transaction.commands.size()) {
      confirmed = transaction.target;
      active = null;
      if (latest) notifyListener(true);
      else reconcile();
    } else if (!latest) {
      // Stop after the current real receipt, then reconcile the newest complete graph.
      confirmed = null;
      active = null;
      reconcile();
    } else {
      submit(transaction);
    }
  }

  private void notifyListener(boolean success) {
    if (listener != null) listener.onApplied(success);
  }
}
