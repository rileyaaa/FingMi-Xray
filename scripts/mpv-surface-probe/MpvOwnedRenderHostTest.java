package com.fingmi593.tv;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;

/** Actual libmpv worker, controlled owned Media3/OkHttp, and real Mesa drawable. */
public final class MpvOwnedRenderHostTest {
    private static native long newPlayer(boolean subtitles);
    private static native boolean seek(long player, int milliseconds);
    private static native boolean settledSubtitlePosition(long player, int milliseconds);
    private static native void destroyPlayer(long handle);
    private static native long newSurfaceOwner(long player);
    private static native void closeSurfaceOwner(long handle);
    private static native boolean surface(long handle, long drawable, int width, int height);
    private static native boolean beginMedia(long handle, long request);
    private static native long[] present(long handle, long drawable, MpvOwnedBridge.RenderTicket ticket,
                                         long request, long entry, boolean force, boolean wrongFrame);

    public static void main(String[] args) throws Exception {
        System.load(args[0]); // same Android framework property bootstrap as the real host tests
        System.load(args[1]); // one genuine libmpv closure and the actual source owner's JNI
        System.load(args[2]);
        byte[] red = Files.readAllBytes(Path.of(args[3])), green = Files.readAllBytes(Path.of(args[4]));
        MpvOwnerHttpInputTest.withOwnedBytes(red, first ->
                MpvOwnerHttpInputTest.withOwnedBytes(green, second -> prove(first, second)));
        System.out.println("PASS same owned HTTP/command/playlist/render worker, exact red and green pixels, swap and resize");
        byte[] subtitles = Files.readAllBytes(Path.of(args[5]));
        MpvOwnerHttpInputTest.withOwnedBytes(subtitles, first ->
                MpvOwnerHttpInputTest.withOwnedBytes(green, second -> dualSubtitles(first, second)));
        System.out.println("PASS same owned entry: dual subtitle composition, signed delays, independent visibility, replacement isolation");
    }

    private static void prove(MpvProgressiveInput first, MpvProgressiveInput second) {
        final long raw = newPlayer(false);
        check(raw != 0, "initialized real EGL-capable MPV");
        var offer = new MpvOwnedBridge.Initialization(raw);
        try (var player = MpvOwnedBridge.adopt(offer)) {
            long renderer = newSurfaceOwner(raw);
            check(renderer != 0, "real EGL renderer uses the same player");
            try {
                check(surface(renderer, 1, 160, 96) && beginMedia(renderer, 41), "bind first drawable and media");
                check(player.load(first,41) == 0, "owned red source submitted");
                check(player.readyEntry(41) == 0, "submission is not presentation");
                var ticketA = ready(player, 41);
                long entryA = ticketA.entry;
                long unrelated = newPlayer(false);
                check(unrelated != 0 && unrelated != raw, "actual distinct initialized core");
                try {
                    check(ticketA.accepts(raw,41,entryA) && !ticketA.accepts(unrelated,41,entryA),
                            "matching IDs alone cannot grant a different real player");
                } finally {
                    destroyPlayer(unrelated);
                }
                // An invented entry on the current drawable cannot paint even the real pending frame.
                for (int i = 0; i < 3; i++) {
                    long[] wrong = present(renderer,1,ticketA,41,entryA,true,true);
                    check(wrong != null && wrong[0] == 0 && wrong[4] == 0,
                            "an unrelated entry may not draw or get a swap callback");
                }
                long[] a = exactPixels(player,renderer,1,ticketA,true,160*96);
                check(a[4] == 1, "exact red frame got one post-swap current receipt");
                long[] duplicate = present(renderer,1,ticketA,41,entryA,true,false);
                check(duplicate != null && duplicate[4] == 0, "same drawable is not announced twice");

                check(surface(renderer, 2, 100, 60), "bind replacement drawable on same instance");
                long[] staleSurface = present(renderer,1,ticketA,41,entryA,true,false);
                check(staleSurface != null && staleSurface[0] == 0 && staleSurface[4] == 0,
                        "retired surface cannot draw or announce to a replacement");
                long[] rebound = exactPixels(player,renderer,2,ticketA,true,100*60);
                check(rebound[4] == 1, "same live entry can draw on a fresh surface");

                check(beginMedia(renderer,42) && player.load(second,42) == 0, "new owner on existing surface");
                check(player.readyEntry(41) == 0 && player.readyEntry(42) == 0, "old and pending media are not ready");
                long[] expired = present(renderer,2,ticketA,41,entryA,true,false);
                check(expired != null && expired[0] == 0 && expired[4] == 0,
                        "retired request cannot draw even when old pixels are retained");
                var ticketB = ready(player, 42);
                long entryB = ticketB.entry;
                check(entryB != entryA, "actual distinct native playlist entry");
                // Test wrong entry on current request regardless of whether libmpv retained A's picture.
                long[] staleEntry = present(renderer,2,ticketB,42,entryA,true,false);
                check(staleEntry != null && staleEntry[4] == 0 && staleEntry[0] == 0,
                        "native tag of the selected frame is required");
                long[] b = exactPixels(player,renderer,2,ticketB,false,100*60);
                check(b[4] == 1 && b[1] > 0, "green frame has its own actual native frame");
                check(player.stop(43) == 0 && player.readyEntry(42) == 0, "stop revokes visual ownership");
            } finally {
                // libmpv explicitly requires this renderer destruction before core termination.
                closeSurfaceOwner(renderer);
            }
        } finally {
            destroyPlayer(offer.takeUnadopted());
        }
    }

    private static void dualSubtitles(MpvProgressiveInput dual, MpvProgressiveInput replacement) {
        final long raw = newPlayer(true);
        check(raw != 0, "real dual-subtitle renderer");
        var offer = new MpvOwnedBridge.Initialization(raw);
        var defaults = new MpvOwnedBridge.SubtitlePresentation(0,0,true,true);
        try (var player = MpvOwnedBridge.adopt(offer)) {
            long renderer = newSurfaceOwner(raw);
            check(renderer != 0, "subtitle renderer uses same MPV");
            try {
                check(surface(renderer,1,160,96) && beginMedia(renderer,51), "own subtitle render");
                check(player.load(dual,51) == 0 && player.subtitlePresentation(51,1) == null &&
                        !player.setSubtitlePresentation(51,1,defaults), "submitted source is not current");
                var ticket = ready(player,51);
                check(defaults.equals(player.subtitlePresentation(ticket.request,ticket.entry)), "native defaults");
                check(!player.setSubtitlePresentation(ticket.request,ticket.entry + 1,defaults), "wrong native entry");
                check(!player.setSubtitlePresentation(ticket.request - 1,ticket.entry,defaults), "wrong media generation");
                boolean invalidRejected = false;
                try { new MpvOwnedBridge.SubtitlePresentation(300_001,0,true,true); }
                catch (IllegalArgumentException expected) { invalidRejected = true; }
                check(invalidRejected,"invalid TV offset cannot reach native owner");
                dualPixels(raw,renderer,player,ticket,720,true,true);

                var shifted = new MpvOwnedBridge.SubtitlePresentation(400,-240,true,true);
                check(player.setSubtitlePresentation(ticket.request,ticket.entry,shifted) &&
                        shifted.equals(player.subtitlePresentation(ticket.request,ticket.entry)), "exact signed offset readback");
                dualPixels(raw,renderer,player,ticket,440,false,true);
                dualPixels(raw,renderer,player,ticket,1160,true,false);
                dualPixels(raw,renderer,player,ticket,800,false,false);

                var mainOnly = new MpvOwnedBridge.SubtitlePresentation(0,0,true,false);
                check(player.setSubtitlePresentation(ticket.request,ticket.entry,mainOnly), "hide only secondary");
                dualPixels(raw,renderer,player,ticket,720,true,false);
                var secondOnly = new MpvOwnedBridge.SubtitlePresentation(0,0,false,true);
                check(player.setSubtitlePresentation(ticket.request,ticket.entry,secondOnly), "hide only primary");
                dualPixels(raw,renderer,player,ticket,720,false,true);
                var hideBoth = new MpvOwnedBridge.SubtitlePresentation(300_000,-300_000,false,false);
                check(player.setSubtitlePresentation(ticket.request,ticket.entry,hideBoth) &&
                        hideBoth.equals(player.subtitlePresentation(ticket.request,ticket.entry)), "UI range end is exact");
                dualPixels(raw,renderer,player,ticket,720,false,false);

                check(beginMedia(renderer,52) && player.load(replacement,52) == 0, "replacement submitted");
                check(player.subtitlePresentation(ticket.request,ticket.entry) == null &&
                        !player.setSubtitlePresentation(ticket.request,ticket.entry,secondOnly), "late subtitle cannot affect replacement");
                var next = ready(player,52);
                check(defaults.equals(player.subtitlePresentation(next.request,next.entry)), "previous file-local state must not persist");
                check(player.stop(53) == 0 && !player.setSubtitlePresentation(next.request,next.entry,defaults) &&
                        player.subtitlePresentation(next.request,next.entry) == null, "stop revokes subtitle controls");
            } finally {
                closeSurfaceOwner(renderer);
            }
        } finally {
            destroyPlayer(offer.takeUnadopted());
        }
    }

    private static void dualPixels(long raw, long renderer, MpvOwnedBridge player, MpvOwnedBridge.RenderTicket ticket,
                                   int at, boolean primary, boolean secondary) {
        check(seek(raw,at), "actual precise fixture seek");
        long until = System.nanoTime() + TimeUnit.SECONDS.toNanos(4);
        long[] observed = null;
        int matching = 0;
        while (System.nanoTime() < until) {
            player.pollOwnedEvent(14);
            if (!settledSubtitlePosition(raw,at)) { matching = 0; continue; }
            observed = present(renderer,1,ticket,ticket.request,ticket.entry,true,false);
            if (observed != null && observed[0] == ticket.entry && observed[2] > 12000 &&
                    (primary ? observed[5] > 12 : observed[5] == 0) &&
                    (secondary ? observed[6] > 12 : observed[6] == 0)) {
                if (++matching == 3) {
                    System.out.println("at " + at + " ms: cyan=" + observed[5] + " yellow=" + observed[6]);
                    return;
                }
            } else matching = 0;
        }
        throw new AssertionError("wrong real subtitle pixels at " + at + ": " + java.util.Arrays.toString(observed));
    }

    private static MpvOwnedBridge.RenderTicket ready(MpvOwnedBridge player, long request) {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
        var observed = new java.util.ArrayList<Integer>();
        while (System.nanoTime() < deadline) {
            int event = player.pollOwnedEvent(20);
            if (event > 0 && observed.size() < 64) observed.add(event);
            var ticket = player.renderTicket(request);
            if (ticket != null) return ticket;
        }
        throw new AssertionError("real load event did not grant a current playlist owner: " + observed);
    }

    private static long[] exactPixels(MpvOwnedBridge player, long render, long surface,
                                      MpvOwnedBridge.RenderTicket ticket, boolean red, int totalPixels) {
        long request = ticket.request, entry = ticket.entry;
        long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(6);
        while(System.nanoTime()<deadline) {
            player.pollOwnedEvent(15);
            check(player.readyEntry(request) == entry, "native current entry did not change before swap");
            var frame=present(render,surface,ticket,request,entry,true,false);
            check(frame!=null,"real EGL draw and swap");
            if (frame[4]!=0) {
                int wanted=red?2:3, other=red?3:2;
                check(frame[0]==entry && frame[1]>0 && frame[wanted]>=totalPixels*9/10 && frame[other]==0,
                        "post-swap receipt must correspond to expected real pixel colors: "
                        + java.util.Arrays.toString(frame));
                return frame;
            }
        }
        throw new AssertionError("no exact owned frame was confirmed within the deadline");
    }

    private static void check(boolean result, String explanation) {
        if (!result) throw new AssertionError(explanation);
    }
}
