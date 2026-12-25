import java.util.*;
public class OutputHarness {
    static int total,passed;
    static void need(boolean value,String why){if(!value)throw new AssertionError(why);}
    static void test(String name,Runnable action){
        total++;VideoProjection.OutputSetting.tunneling=false;VideoProjection.OutputSetting.policy=0;VideoProjection.Notify.calls=0;
        try{action.run();passed++;System.out.println("PASS "+name);}catch(Throwable e){System.out.println("FAIL "+name+": "+e.getMessage());}
    }
    public static void main(String[] args){
        test("ordinary tunneling switch performs one authorized UI action and readback",()->{
            var p=new VideoProjection(false);p.bind();p.binding.tunnel.setChecked(true);
            need(p.player.tunnelWrites==1&&VideoProjection.OutputSetting.tunneling&&p.binding.tunnel.checked,"tunnel action/readback");
        });
        test("player refuses changed capability: checkbox refresh reflects actual preference",()->{
            var p=new VideoProjection(false);p.bind();p.player.refuseTunnel=true;p.binding.tunnel.setChecked(true);
            need(p.player.tunnelWrites==1&&!VideoProjection.OutputSetting.tunneling&&!p.binding.tunnel.checked,"unapplied checked value");
        });
        test("tunnel capability removed in active panel hides/disables row without command and recovers",()->{
            var p=new VideoProjection(false);p.bind();p.player.canTunnel=false;p.event(p.eventSource);
            need(!p.binding.tunnelRow.shown&&!p.binding.tunnel.enabled&&p.player.tunnelWrites==0,"unavailable still usable");
            p.player.canTunnel=true;VideoProjection.OutputSetting.tunneling=true;p.event(p.eventSource);
            need(p.binding.tunnelRow.shown&&p.binding.tunnel.enabled&&p.binding.tunnel.checked&&p.player.tunnelWrites==0,"programmatic command or not refreshed");
        });
        test("retired panel or unrelated button cannot change current tunneling",()->{
            var p=new VideoProjection(false);p.bind();p.wrongButton();p.player.current=new VideoProjection.Player();p.tunnel(true);
            need(p.player.tunnelWrites==0,"obsolete output writes");
        });
        test("hidden tunnel row cannot apply a delayed toggle",()->{
            var p=new VideoProjection(false);p.bind();p.binding.tunnelRow.shown=false;p.tunnel(true);
            need(p.player.tunnelWrites==0,"hidden output toggled");
        });
        test("MPV unavailable controls are disabled, pending disabled, available restored",()->{
            var p=new VideoProjection(true);var b=p.binding.mpvOutput.mpvGpuNext;
            p.switches(b,null,false,false);need(!b.enabled&&!b.clickable,"still focusable when unavailable");
            p.switches(b,true,false,true);need(!b.enabled&&!b.clickable&&b.checked,"pending usable");
            p.switches(b,null,false,true);need(b.enabled&&b.clickable&&!b.checked,"not restored");
        });
        test("normal MPV output controls invoke their existing public request once per press",()->{
            var p=new VideoProjection(true);p.gpu();p.vulkan();need(p.player.gpuWrites==2,"normal output commands lost");
        });
        test("disabled and hidden video output controls cannot send queued command",()->{
            var p=new VideoProjection(true);p.binding.mpvOutput.mpvGpuNext.enabled=false;p.gpu();
            p.binding.mpvOutput.mpvVulkanRow.shown=false;p.vulkan();
            need(p.player.gpuWrites==0,"unavailable command");
        });
        test("normal Dolby vision selection sends one existing public request",()->{
            var p=new VideoProjection(false);p.policy(VideoProjection.R.id.dolbyVisionOn);need(p.player.policyWrites==1,"selection lost");
        });
        test("retired output callback cannot alter replacement view, prefs or notify",()->{
            var p=new VideoProjection(false);p.policy(VideoProjection.R.id.dolbyVisionOn);p.player.current=new VideoProjection.Player();
            var future=p.player.pending;future.finish(new IllegalStateException());
            p.policy(VideoProjection.R.id.dolbyVisionOff);
            need(p.player.policyWrites==1&&p.controlReads==0&&p.outputReads==0&&VideoProjection.Notify.calls==0,"obsolete callback applied");
        });
        test("retired async MPV output completion does not refresh replacement",()->{
            var p=new VideoProjection(true);p.gpu();var future=p.player.pending;p.player.current=new VideoProjection.Player();
            future.finish(new IllegalStateException());
            need(p.outputReads==1&&p.controlReads==0&&VideoProjection.Notify.calls==0,"late completion refreshed");
        });
        test("ordinary same view async output failure reports and readbacks",()->{
            var p=new VideoProjection(false);p.policy(VideoProjection.R.id.dolbyVisionOn);
            p.player.pending.finish(new IllegalStateException());
            need(p.controlReads==1&&p.outputReads==1&&VideoProjection.Notify.calls==1,"current failure not reported");
        });
        test("normal effects slider writes only from user",()->{
            var p=new VideoProjection(false);var item=new VideoProjection.ViewSettingSliderBinding();float[] last={0};
            p.bindSlider(item,v->last[0]=v);item.slider.queued(1.3f,false).run();need(last[0]==0&&p.player.applies==0,"programmatic changed prefs");
            item.slider.queued(1.5f,true).run();need(last[0]==1.5f&&p.player.applies==1,"user value didn't save");
        });
        test("slider callback queued before rebinding or hidden tab cannot change replacement settings",()->{
            var p=new VideoProjection(false);var item=new VideoProjection.ViewSettingSliderBinding();float[] last={0};
            p.bindSlider(item,v->last[0]=v);var old=item.slider.queued(1.1f,true);p.bindSlider(item,v->last[0]=v);
            old.run();item.slider.shown=false;item.slider.queued(1.2f,true).run();
            need(last[0]==0&&p.player.applies==0,"old or hidden slider preference");
        });
        test("closed sheet or replaced engine rejects queued slider and normal old presets/reset",()->{
            var p=new VideoProjection(false);var item=new VideoProjection.ViewSettingSliderBinding();float[] last={0};
            p.bindSlider(item,v->last[0]=v);var old=item.slider.queued(1.5f,true);p.release();old.run();
            p.preset(new VideoProjection.ChipGroup());p.reset();p.resetAllInput();
            need(last[0]==0&&p.presets==0&&p.resets==0,"closed sheet wrote");
        });
        test("current visible effect preset and normal resets still work",()->{
            var p=new VideoProjection(false);p.preset(new VideoProjection.ChipGroup());p.reset();p.resetAllInput();
            need(p.presets==1&&p.resets==2,"normal effects lost");
        });
        test("compare restores original source on ordinary close",()->{
            var p=new VideoProjection(false);p.preview(true);p.release();need(p.player.previewCalls==2&&!p.player.preview,"comparison left enabled");
        });
        test("comparison cleanup never changes replacement source",()->{
            var p=new VideoProjection(false);p.preview(true);p.player.current=new VideoProjection.Player();p.release();
            need(p.player.previewCalls==1,"replacement comparison altered");
        });
        test("retired Player event cannot update old sheet even same engine object",()->{
            var p=new VideoProjection(false);p.release();p.event(p.eventSource);p.refreshOutput();
            need(p.controlReads==0&&p.outputReads==0&&p.motionPanel.updates==0,"closed sheet updated");
        });
        System.out.println("TV_VIDEO_OUTPUT_PANEL_OWNER_HOST "+passed+"/"+total);
        if(passed!=total)System.exit(1);
    }
}
