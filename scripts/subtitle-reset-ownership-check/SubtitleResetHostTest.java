// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player;

import android.os.Looper;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;

import java.util.Objects;

/** Actual stock Media3 player and track identity, no app resources, renderer or devices. */
public final class SubtitleResetHostTest {
    private static int checks;
    public static void main(String[] args) {
        System.load(args[0]);
        var item = new MediaItem.Builder().setMediaId("same-episode").setUri("memory://local-fixture").build();
        var player = new HostPlayer(item);
        var before = track();
        var after = track();
        check(before != after && before.equals(after), "different selection generations can compare equal");
        check(player.getCurrentMediaItem() == item && player.getPlaybackState() == Player.STATE_READY,
                "stock ready current item");

        check(oldWouldApply(player, player, item, before, after), "the old dialog would reset same-item retry");
        var retry = request(player, 40, 3);
        check(!retry.take(player, "play-A", 41, 3), "same media and track on a new attempt must not reset");
        check(!retry.take(player, "play-A", 40, 3), "a rejected click is spent, not deferred");
        check(oldWouldApply(player, player, item, before, after), "the old dialog would reset same-value reselection");
        check(!request(player,40,3).take(player,"play-A",40,5), "selection changed away and back");
        check(!request(player,40,3).take(player,"play-B",40,3), "different playback ID with recycled attempt");
        check(!request(player,40,3).take(new HostPlayer(item),"play-A",40,3), "different player, same media");
        check(!request(player,40,3).take(null,"play-A",40,3), "released player");
        check(!new SubtitleResetScope(player,null,"play-A",40,3).take(player,"play-A",40,3), "no captured media");
        check(!new SubtitleResetScope(player,item,null,40,3).take(player,null,40,3), "no active playback epoch");
        var dismissed = request(player,40,3);
        dismissed.close();
        check(!dismissed.take(player,"play-A",40,3), "dismissed confirmation cannot reset");

        // Pause on the same actual stock Player is not a source replacement.
        var paused = request(player,40,3);
        player.pause();
        check(!player.getPlayWhenReady() && paused.take(player,"play-A",40,3), "normal pause preserves exact request");
        check(!paused.take(player,"play-A",40,3), "current confirmation applies only once");
        var stopped = request(player,40,3);
        player.stop();
        check(player.getPlaybackState() == Player.STATE_IDLE && item.equals(player.getCurrentMediaItem()), "stop retains stock item");
        check(oldWouldApply(player,player,item,before,after), "the old dialog would reset during stop");
        check(!stopped.take(player,"play-A",40,3), "stop rejects confirmation despite retained item");
        player.backendBuffering();
        Looper.to(30);
        check(player.getPlaybackState() == Player.STATE_BUFFERING &&
                request(player,41,5).take(player,"play-A",41,5), "healthy buffering on current attempt is not stop");
        check(!new SubtitleResetScope(player,new MediaItem.Builder().setMediaId("old").setUri("memory://local-fixture").build(),
                "play-A",41,5).take(player,"play-A",41,5), "different installed value fails even with the same clocks");
        System.out.println("SUBTITLE_RESET_OWNERSHIP_PASS checks=" + checks);
    }

    private static boolean oldWouldApply(Player source, Player current, MediaItem media,
                                         TrackSelectionOverride captured, TrackSelectionOverride now) {
        return source == current && Objects.equals(media,current.getCurrentMediaItem()) && captured.equals(now);
    }

    private static SubtitleResetScope request(Player player, long attempt, long selectionRevision) {
        return new SubtitleResetScope(player,player.getCurrentMediaItem(),"play-A",attempt,selectionRevision);
    }

    private static TrackSelectionOverride track() {
        var format = new Format.Builder().setId("text-2").setSampleMimeType("text/x-ssa").setLanguage("zho").build();
        return new TrackSelectionOverride(new TrackGroup("embedded",format),0);
    }

    private static void check(boolean pass, String message) {
        if (!pass) throw new AssertionError(message);
        ++checks;
    }
}
