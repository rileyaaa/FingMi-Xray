// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class MpvScriptRequestsContract {
  private static int checks;
  private static final long BIG = (1L << 40) + 17;
  private static final long R = (1L << 42) + 1;
  private static final String PATH = "/owned/user scripts/runner.lua";

  private static void check(boolean ok, String label) {
    ++checks;
    if (!ok) throw new AssertionError(label);
  }

  public static void main(String[] args) {
    MpvScriptRequests requests = new MpvScriptRequests();
    List<String> callbacks = new ArrayList<>();
    List<Boolean> receipts = new ArrayList<>();
    List<String[]> commands = new ArrayList<>();
    List<Long> ids = new ArrayList<>();
    MpvScriptRequests.LoadCallback loaded = (ok, id) -> callbacks.add(ok + ":" + id);
    MpvScriptRequests.LoadQueue loadQueue = (id, key, cmd) -> {
      check(key.equals("client_id"), "real client_id key");
      ids.add(id); commands.add(cmd); return true;
    };
    MpvScriptRequests.CommandQueue queue = (id, cmd) -> {
      ids.add(id); commands.add(cmd); return true;
    };
    check(!requests.load(R, PATH, loaded, loadQueue), "inactive load");
    requests.start();
    Object owner = requests.sessionToken();
    check(owner != null, "active owner token");
    check(!requests.load(R, "relative.lua", loaded, loadQueue), "relative path rejected");
    check(!requests.load(R, "/x\0.lua", loaded, loadQueue), "NUL rejected");
    check(!requests.load(R, PATH, null, loadQueue), "missing callback rejected");
    check(requests.load(R, PATH, loaded, loadQueue), "load enqueue");
    check(ids.get(0) == R && Arrays.equals(commands.get(0), new String[] {"load-script", PATH}), "exact load argv and request");
    check(callbacks.isEmpty() && receipts.isEmpty(), "enqueue is not completion");
    check(!requests.unload(R+1, owner, BIG, queue), "unowned ID rejected");
    check(!requests.load(R, PATH, loaded, loadQueue), "duplicate request rejected");
    check(!requests.reply(R+1, 0, BIG, receipts::add), "foreign reply ignored");
    check(requests.reply(R, 0, BIG, receipts::add), "actual load reply");
    check(callbacks.equals(Arrays.asList("true:" + BIG)), "64 bit load ID");
    check(receipts.equals(Arrays.asList(true)), "load receipt success");
    check(!requests.reply(R, 0, BIG, receipts::add), "duplicate reply ignored");
    check(requests.unload(R+2, owner, BIG, queue), "owned unload admitted");
    check(ids.get(1) == R+2 && Arrays.equals(commands.get(1), new String[] {"unload-script", Long.toString(BIG)}), "64 bit unload argv");
    check(!requests.unload(R+3, owner, BIG, queue), "unload already pending");
    check(requests.reply(R+2, -12, 0, receipts::add), "unload error reply");
    check(!receipts.get(receipts.size()-1), "unload failure reported");
    check(!requests.unload(R+3, owner, BIG, (id, cmd) -> false), "unload queue rejection");
    check(!requests.reply(R+3, 0, 0, receipts::add), "rejected unload no pending receipt");
    check(requests.unload(R+4, owner, BIG, queue), "failed unload can retry");
    check(requests.reply(R+4, 0, 0, receipts::add), "unload command receipt");
    check(!requests.unload(R+5, owner, BIG, queue), "retired ownership");
    check(!requests.load(R+6, PATH, loaded, (id, key, cmd) -> false), "load queue rejection");
    check(!requests.reply(R+6, 0, BIG, receipts::add) && callbacks.size()==1, "rejected load ignored");
    for (int i=0; i<3; i++) {
      long req=R+10+i;
      check(requests.load(req, PATH, loaded, loadQueue), "failure case enqueue");
      check(requests.reply(req, i==0 ? -12 : 0, i==0 ? BIG : i==1 ? 0 : -1, receipts::add), "failure case reply");
      check(callbacks.get(callbacks.size()-1).equals("false:0") && !receipts.get(receipts.size()-1), "error or missing client ID");
    }
    check(requests.load(R+20, PATH, (ok, id) -> {
      check(ok && id == Long.MAX_VALUE, "replaced runner receives real ID");
      check(requests.unload(R+21, owner, id, queue), "reentrant stale runner unload");
    }, loadQueue), "replacement load");
    check(requests.reply(R+20, 0, Long.MAX_VALUE, receipts::add), "replacement load reply");
    check(requests.reply(R+21, 0, 0, receipts::add), "replacement unload reply");
    check(requests.load(R+22, PATH, loaded, loadQueue), "first owned client");
    check(requests.reply(R+22, 0, BIG, receipts::add), "first owned reply");
    check(requests.load(R+23, PATH, loaded, loadQueue), "duplicate client request");
    check(requests.reply(R+23, 0, BIG, receipts::add), "duplicate client reply consumed");
    check(callbacks.get(callbacks.size()-1).equals("false:0"), "duplicate native ID not granted twice");
    check(requests.load(R+24, PATH, loaded, loadQueue), "pending at release");
    check(requests.unload(R+25, owner, BIG, queue), "unload pending at release");
    int count=callbacks.size(), receiptCount=receipts.size();
    requests.end();
    check(requests.sessionToken() == null, "ended owner cleared");
    check(!requests.reply(R+24, 0, BIG+1, receipts::add), "late released load ignored");
    check(!requests.reply(R+25, 0, 0, receipts::add), "late released unload ignored");
    requests.start();
    Object nextOwner = requests.sessionToken();
    check(nextOwner != null && nextOwner != owner, "new native session token");
    check(!requests.unload(R+26, owner, BIG, queue), "prior session ID rejected");
    check(requests.load(R+27, PATH, loaded, loadQueue), "new session load");
    check(!requests.reply(R+24, 0, BIG+1, receipts::add), "old reply cannot claim new session");
    check(callbacks.size()==count && receipts.size()==receiptCount, "no stale callbacks");
    check(requests.reply(R+27, 0, BIG, receipts::add), "new session same numeric ID");
    check(callbacks.size()==count+1 && callbacks.get(count).equals("true:"+BIG), "new session ownership");
    check(!requests.unload(R+28, owner, BIG, queue), "old token cannot unload reused numeric ID");
    check(requests.unload(R+29, nextOwner, BIG, queue), "new session unload");
    System.out.println("PASS_MPV_SCRIPT_REQUESTS " + checks + " LOCAL_JVM_QUEUE_NOT_NATIVE");
  }
}
