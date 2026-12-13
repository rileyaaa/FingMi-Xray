// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.playback.vod;
import com.fongmi.android.tv.bean.*;
import androidx.media3.common.MediaMetadata;
import okhttp3.Call;
import java.util.*;
class Witness {
    static int checked;
    private static void c(boolean good,String label){checked++;if(!good)throw new AssertionError(label);}
    private static Result remote(String name,String header){return new Result("https://media.invalid/"+name,"synthetic",Map.of("X-Fixture",header));}
    private static Result local(){return new Result("file:///fixture/local.mp4","synthetic",Map.of());}
    private static VodPlayRequest item(int ep){
        var e=new Episode("ep"+ep);
        return VodPlayRequest.create("site",new Flag("synthetic",true,0,List.of(e)),e);
    }
    static final Call.Factory OWNED_FACTORY=request->{throw new AssertionError("no HTTP in fixture");};
    public static void main(String[] args)throws Exception{
        System.load(args[0]);
        boolean fixed=true;
        var b=new Custody();
        c(b.mVod.captureResolvedSource(null)==null,"no null Result can name a current VOD source");
        var a=item(1);
        b.select(a);b.resolve(a,remote("shared-address","episode-1"));
        c(b.isBindingOwner()&&b.isOwner()&&b.player().starts.size()==1,"initial direct selected normally");
        c(b.player().starts.get(0).factory==null,"direct has no scoped factory");

        b.manualToggle(); // exact TvPlaybackPipe toggle + VoldPlaybackController reload + inherited stop/clear
        c(b.isBindingOwner()&&!b.isOwner()&&b.player().spec==null,"refresh clears old spec while navigation binding is unchanged");
        var same=b.state.getPendingRequest();
        c(same!=null&&same!=a&&same.matches(a),"same episode new resolution generation");
        var updated=remote("shared-address","episode-1-refreshed");
        b.resolve(same,updated);
        c(b.mVod.isCurrentResult(updated)&&b.fingmiPipe.opened==1,"this result is current and opened scoped transport");
        var live=new com.fongmi.android.tv.playback.live.LiveSourceAdmission.Owner();
        var lease=live.replace(true);
        c(!b.startScopedHttpPlayback("synthetic-series",updated,15000,17,MediaMetadata.EMPTY,OWNED_FACTORY,lease),
                "a VOD history key cannot admit this result as the live URL");
        c(!b.startScopedHttpPlayback(updated.getRealUrl(),updated,15000,17,MediaMetadata.EMPTY,OWNED_FACTORY,null),
                "a URL without its live ticket cannot replace a pending VOD commit");
        live.retire();
        c(!b.startScopedHttpPlayback(updated.getRealUrl(),updated,15000,17,MediaMetadata.EMPTY,OWNED_FACTORY,lease),
                "a retired live ticket cannot replace a pending VOD commit");
        c(b.fingmiPipe.active.deliver(OWNED_FACTORY),"exact active pipe acknowledged current scoped factory");
        if(fixed) {
            c(b.player().starts.size()==2&&b.player().spec.factory==OWNED_FACTORY&&b.fingmiPipe.discarded==0,
                "active new VOD request with valid lease commits even after old spec.clear");
            c(b.player().spec.headers.equals(Map.of("X-Fixture","episode-1-refreshed")),"current result's exact headers committed");
        } else c(b.player().starts.size()==1&&b.player().spec==null&&b.fingmiPipe.discarded==1,
                "legitimate refreshed result silently dropped by stale key test");
        c(b.events.stream().noneMatch(s->s.startsWith("error:")),"current rejection did not report even unsupported");
        System.out.println((fixed?"FIX":"REPRO")+"_CURRENT_SCOPED_REFRESH current_result=true binding=true same_episode=true old_spec_empty=true proxy_ack=true start="+(b.player().starts.size()-1)+" error=0 discarded="+b.fingmiPipe.discarded);

        var d=new Custody();
        d.select(a);d.resolve(a,remote("same-url","headers-A"));
        d.fingmiPipe.toggle(d.mVod.resolvedIdentity(),false);
        var sameOwned=item(1);
        d.select(sameOwned);
        d.resolve(sameOwned,remote("same-url","headers-B"));
        c(d.fingmiPipe.active.deliver(OWNED_FACTORY),"no-clear positive callback");
        var actual=d.player().spec;
        c(actual.factory==OWNED_FACTORY&&actual.url.endsWith("same-url")&&actual.headers.get("X-Fixture").equals("headers-B")
            &&d.player().starts.size()==2,"same URL current content uses exact new headers and factory when an old PlaySpec happens to remain");

        var f=new Custody();
        f.select(a);f.resolve(a,remote("episode1","headers-A"));
        f.fingmiPipe.toggle(f.mVod.resolvedIdentity(),false);
        var fA=item(1);
        f.select(fA);var old=remote("episode1","headers-A2");f.resolve(fA,old);
        var stalePipe=f.fingmiPipe.active;
        f.skipEpisode();
        var next=item(2);
        f.select(next);
        c(!f.mVod.isCurrentResult(old)&&f.isBindingOwner()&&f.state.getPendingRequest()==next,"old resolve lost generation while same binding still current");
        stalePipe.failFixture();
        boolean sentStaleError=f.events.contains("error:pending-ep2")&&f.events.contains("reset");
        c(sentStaleError!=fixed,"old network failure does not belong to pending new episode");
        System.out.println((fixed?"FIX":"REPRO")+"_STALE_VOD_FAILURE old_result_current=false new_episode_pending=true old_error_mutates_new_session="+sentStaleError);

        var g=new Custody();
        g.select(a);g.resolve(a,remote("same-url","original"));
        g.fingmiPipe.toggle(g.mVod.resolvedIdentity(),false);
        var g1=item(1);g.select(g1);var oldSame=remote("same-url","stale");g.resolve(g1,oldSame);
        var oldSamePipe=g.fingmiPipe.active;
        var sameEpisodeNewGeneration=item(1);g.select(sameEpisodeNewGeneration);
        c(sameEpisodeNewGeneration.matches(g1)&&sameEpisodeNewGeneration!=g1&&g.isOwner(),"same episode identity can still have a different live request generation");
        c(oldSamePipe.deliver(OWNED_FACTORY),"delivered stale ready at transport boundary without a new transport yet");
        c(g.player().starts.size()==(fixed?1:2),"same key/episode/URL cannot authorize an older request");

        var r=new Custody();
        r.select(a);r.resolve(a,remote("same-url","original"));
        r.fingmiPipe.toggle(r.mVod.resolvedIdentity(),false);
        var ra=item(1);r.select(ra);var result=remote("same-url","retired");r.resolve(ra,result);
        var retired=r.fingmiPipe.active;
        r.state.clearPlayRequest();
        c(r.mVod.isCurrentResult(result)&&r.state.getPlayingRequest()==null,"existing isCurrentResult alone accepts a retired Result when no pending request");
        c(retired.deliver(OWNED_FACTORY)&&r.player().starts.size()==(fixed?1:2),"explicit request lease also rejects cleared source before the next source exists");

        var ce=new Custody();
        ce.select(a);ce.resolve(a,remote("same-url","original"));
        ce.fingmiPipe.toggle(ce.mVod.resolvedIdentity(),false);
        var ca=item(1);ce.select(ca);ce.resolve(ca,remote("same-url","new"));
        ce.fingmiPipe.active.failFixture();
        c(ce.events.contains("error:current")&&ce.events.contains("reset")&&ce.player().starts.size()==1,
            "current failure is still reported and does not silently start a direct fallback");

        for(String event:List.of("current","ownerGone","newEpisode")) {
            var v=new Custody();
            v.select(a);v.resolve(a,remote("same-url","original"));
            v.fingmiPipe.toggle(v.mVod.resolvedIdentity(),false);
            var current=item(1);v.select(current);v.resolve(current,remote("same-url","current"));
            Runnable reset=v.fingmiPipe.reset;
            if(event.equals("ownerGone"))v.rotateBinding();
            if(event.equals("newEpisode"))v.select(item(2));
            reset.run();
            c(v.events.contains("reset")==event.equals("current") &&
                v.events.stream().noneMatch(s->s.startsWith("error:")) && v.player().starts.size()==1,
                "profile retirement only terminates the owning request without retry: "+event);
        }

        var localDirect=new Custody();
        localDirect.select(a);localDirect.resolve(a,local());
        c(localDirect.player().spec.url.startsWith("file:")&&localDirect.player().spec.factory==null,"local direct file unchanged");
        localDirect.fingmiPipe.toggle(localDirect.mVod.resolvedIdentity(),false);
        var currentLocal=item(1);localDirect.select(currentLocal);localDirect.resolve(currentLocal,local());
        c(localDirect.fingmiPipe.opened==0&&localDirect.events.contains("error:current")
            &&localDirect.player().starts.size()==1,"protected local file blocked without unscoped fallback start");

        var optical=new Custody();
        optical.select(a);optical.resolve(a,remote("original.mp4","original"));
        optical.fingmiPipe.toggle(optical.mVod.resolvedIdentity(),false);
        var image=item(1);optical.select(image);optical.resolve(image,remote("fixture.iso","image"));
        c(optical.fingmiPipe.active.deliver(OWNED_FACTORY)&&optical.fingmiPipe.discarded==1 &&
                optical.player().starts.size()==1 && optical.events.stream().noneMatch(s->s.startsWith("error:")),
                "real App optical intake rejects even when a valid episode owns the scoped lease, without starting another source");

        var e=new Custody();
        e.select(a);e.resolve(a,remote("episode1","headers-A"));
        e.fingmiPipe.toggle(e.mVod.resolvedIdentity(),false);
        var ek=item(1);e.select(ek);e.resolve(ek,remote("episode1","headers-B"));
        var scoped=e.fingmiPipe.active;
        e.rotateBinding();
        c(scoped.deliver(OWNED_FACTORY)&&e.fingmiPipe.discarded==1
           &&e.player().starts.size()==1,"old binding callback never commits");
        System.out.println("PASS_VOD_SCOPE_BOUNDARY assertions="+checked+" HOST_PROJECTION_ONLY");
    }
}
