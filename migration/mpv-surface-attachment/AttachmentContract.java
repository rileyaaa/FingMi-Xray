// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.video;
import android.content.Context;
import android.view.Surface;
import androidx.media3.common.util.Size;
import androidx.media3.mpvplayer.nativebridge.MpvClient;
import is.xyz.mpv.MPVLib;

public final class AttachmentContract {
  static int checks;
  static void check(boolean ok, String reason) {
    if (!ok) throw new AssertionError(reason);
    checks++;
  }
  public static void main(String[] args) {
    MpvClient client = new MpvClient();
    MpvNativeSurface target = new MpvNativeSurface(client, () -> true);
    Surface a = new Surface(), b = new Surface();
    target.setSurfaceSize(new Size(640, 360));
    check(target.setSurface(a).changed(), "initial attach");
    long first = MPVLib.surfaceId;
    check(first > 0 && !MPVLib.wait && MPVLib.surface == a, "initial async request");
    check(client.hasVideoSurfaceRequest(a) && client.getConfirmedVideoSurfaceId(a) == 0
        && client.getConfirmedVideoSurfaceWid(a) == 0, "admission is not confirmation");
    check(!target.setSurface(a).changed() && MPVLib.surfaceId == first, "pending same surface unchanged");
    client.onCommandReply(first + 999, 0, 101);
    check(client.getConfirmedVideoSurfaceId(a) == 0, "wrong receipt accepted");
    client.onCommandReply(first, -11, 0);
    check(!client.hasVideoSurfaceRequest(a), "failed attach must retire request");
    check(target.setSurface(a).changed() && MPVLib.wait, "same surface must retry after actual failure");
    long second = MPVLib.surfaceId;
    check(second != first, "same object fresh request");
    client.onCommandReply(first, 0, 101);
    check(client.getConfirmedVideoSurfaceId(a) == 0, "old same-object reply accepted");
    client.onCommandReply(second, 0, 102);
    check(client.getConfirmedVideoSurfaceId(a) == second && client.getConfirmedVideoSurfaceWid(a) == 102,
        "matching receipt not retained");
    check(!target.setSurface(a).changed(), "confirmed same surface unchanged");
    client.attachOsdSurface(b);
    check(MPVLib.osd == b && client.getConfirmedVideoSurfaceId(a) == second, "OSD independence");
    check(target.setSurface(b).changed() && MPVLib.wait, "replacement");
    long third = MPVLib.surfaceId;
    check(client.getConfirmedVideoSurfaceId(a) == 0 && client.getConfirmedVideoSurfaceId(b) == 0,
        "replacement must revoke old confirmation");
    client.onCommandReply(second, 0, 102);
    check(client.getConfirmedVideoSurfaceId(b) == 0, "old other-surface reply accepted");
    client.onCommandReply(third, 0, 0);
    check(!client.hasVideoSurfaceRequest(b), "missing wid accepted");
    MPVLib.nextError = -11;
    check(!target.setSurface(b).changed() && !client.hasVideoSurfaceRequest(b), "immediate failure");
    check(target.setSurface(b).changed(), "retry after immediate rejection");
    long fourth = MPVLib.surfaceId;
    check(target.setSurface(null).changed(), "detach");
    client.onCommandReply(fourth, 0, 104);
    check(!client.hasVideoSurfaceRequest(b) && client.getConfirmedVideoSurfaceWid(b) == 0, "detach revoked pending");
    check(target.setSurface(a).changed() && !MPVLib.wait, "reattach");
    long fifth = MPVLib.surfaceId;
    client.clearPendingRequests(); target.onNativeSessionEnded();
    client.onCommandReply(fifth, 0, 105);
    check(client.getConfirmedVideoSurfaceId(a) == 0, "session-ended reply accepted");
    check(client.create(new Context()) && target.setSurface(a).changed(), "recreated session");
    long sixth = MPVLib.surfaceId;
    client.onCommandReply(fifth, 0, 105);
    check(client.getConfirmedVideoSurfaceId(a) == 0 && sixth != fifth, "previous session id accepted");
    client.onCommandReply(sixth, 0, -1);
    check(!client.hasVideoSurfaceRequest(a), "invalid wid accepted");
    check(target.setSurface(a).changed(), "retry invalid wid");
    long seventh = MPVLib.surfaceId;
    // A native attachment is not a file identity or frame. A load does not replace the attachment.
    check(client.loadFile(new String[]{"loadfile", "fixture"}, () -> {}), "load queued");
    long load = MPVLib.commandId;
    check(load != seventh && client.getConfirmedVideoSurfaceId(a) == 0, "load and surface ids independent");
    client.onCommandReply(load, 0, 31);
    check(client.getConfirmedVideoSurfaceId(a) == 0, "load receipt is not attach receipt");
    client.onCommandReply(seventh, 0, 106);
    check(client.getConfirmedVideoSurfaceWid(a) == 106, "valid binding survives media load");
    final boolean[] ordinary = {false};
    check(client.setPropertyDouble("volume", 42, success -> ordinary[0] = success), "ordinary command queued");
    client.onCommandReply(MPVLib.commandId, 0, 0);
    check(ordinary[0], "ordinary command reply retained");
    check(client.destroy(), "destroy");
    client.onCommandReply(seventh, 0, 106);
    check(client.getConfirmedVideoSurfaceId(a) == 0, "destroy invalidates confirmed binding");
    System.out.println("PASS_MPV_VIDEO_ATTACHMENT_JAVA_FIXTURE checks=" + checks);
  }
}
