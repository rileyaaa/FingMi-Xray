// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;
import com.fingmi593.policy.ChannelRules;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.playback.live.LivePlayRequest;
import com.fongmi.android.tv.playback.live.LiveSourceAdmission;
import static com.fingmi593.tv.CatalogActivity.*;
import static com.fingmi593.tv.DraftProjection.*;
import java.util.*;
public final class CatalogAcceptance {
    static int checks;
    static final String LINK="vless://00000000-0000-4000-8000-000000000001@offline.invalid:443?security=tls";
    static final String GROUPS="  測試保護組，測試保護組\r\n  第二組  ";
    static final String CHANNELS="  Private-1 ， Private-* ,  TVBS  \r\n tvbs";
    static void check(boolean ok,String message){checks++;if(!ok)throw new AssertionError(message);}
    static TvXrayStore.Value draft(boolean include){
        return DraftProjection.capture(new Edit(LINK),new Edit("AA".repeat(32)),new Edit(GROUPS),new Edit(CHANNELS),
                new Option(include),new Option(false),new Option(false));
    }
    static void raw(TvXrayStore store,boolean on){
        var saved=store.read();
        check(saved.state()==TvXrayStore.State.READY,"store is ready after same profile save");
        check(saved.value().groups().equals(GROUPS)&&saved.value().channels().equals(CHANNELS)
            && saved.value().builtin()==on,"exact raw UTF-8, punctuation and case stayed intact");
    }
    private static EditorProjection reopen(android.content.Context context) {
        var read=new TvXrayStore(context).read();
        check(read.state()==TvXrayStore.State.READY,"reopened preferences decrypted");
        return new EditorProjection(read.value());
    }

    private static void saveDraft(EditorProjection editor,TvXrayStore store) {
        editor.draft(true,store); EditorProjection.work().run(); EditorProjection.ui();
        check(editor.status.text.startsWith("已儲存"),"settings Save completed");
        editor.close();
    }

    private static void settingsReopen(android.content.Context context) throws Exception {
        var store=new TvXrayStore(context);
        var live=new CatalogActivity(new CatalogPipe(context));
        var source=new Group("來源分組");
        var customGroup=new Group("　自訂　");
        var hk=new Channel("fixture spelling","  VIUTV  ",source);
        var mo=new Channel("澳视澳门","unknown",source);
        var tw=new Channel("台視","台视 TTV HD",source);
        var cn=new Channel("CCTV-1","中央一套",source);
        var alias=new Channel("PRIVATE-I","fixture",source);
        var groupOnly=new Channel("not a preset","custom group only",customGroup);
        var dupe=new Channel("TVBS","tvbs hd",customGroup);
        var areas=List.of(hk,mo,tw);
        Locale original=Locale.getDefault();
        Locale.setDefault(Locale.forLanguageTag("tr-TR"));
        try {
            var editor=reopen(context);
            editor.link.setText(TrustWitness.NORMAL);
            editor.pin.setText("");
            editor.groups.setText("");
            editor.channels.setText("");
            editor.builtin.setChecked(false);
            saveDraft(editor,store);
            editor=reopen(context);
            check(!editor.builtin.isChecked() && editor.groups.getText().isEmpty() && editor.channels.getText().isEmpty(),
                "off and empty stays off after reopen");
            for(var station:areas)check(!live.capture(station,false).protectsRemotePointer(),"off excludes all three areas");
            editor.builtin.setChecked(true);
            editor.draft(false,store); EditorProjection.work().run(); EditorProjection.ui();
            check(!store.read().value().builtin() && !live.capture(hk,false).protectsRemotePointer(),
                "checkbox in check-only draft does not affect runtime");
            saveDraft(editor,store);
            editor=reopen(context);
            check(editor.builtin.isChecked() && editor.groups.getText().isEmpty() && editor.channels.getText().isEmpty(),
                "saved on flag reloads without injecting raw entries");
            for(var station:areas)check(live.capture(station,false).protectsRemotePointer(),"each area uses saved on flag");
            check(!live.capture(cn,false).protectsRemotePointer(),"mainland station not added by catalog");

            String rawGroups="　自訂， 自訂　\r\n";
            String rawChannels="\u00a0Private-I　，　TVBS HD　\r\n tvbs hd";
            editor.groups.setText(rawGroups);
            editor.channels.setText(rawChannels);
            saveDraft(editor,store);
            editor=reopen(context);
            check(editor.builtin.isChecked() && editor.groups.getText().equals(rawGroups)
                && editor.channels.getText().equals(rawChannels),"exact Unicode pads and separators survive reopen");
            check(live.capture(alias,false).protectsRemotePointer() && live.capture(groupOnly,false).protectsRemotePointer(),
                "custom matching independent of Turkish default locale");
            var picked=live.capture(dupe,false);
            int[] count={0,0};
            check("held".equals(LiveSourceAdmission.resolve(picked,true,
                ()->{count[0]++;return "ordinary";},()->{count[1]++;return "held";}))
                && count[0]==0 && count[1]==1,"persisted duplicate admits one protected resolver");
            editor.builtin.setChecked(false);
            saveDraft(editor,store);
            editor=reopen(context);
            check(!editor.builtin.isChecked() && editor.groups.getText().equals(rawGroups)
                && editor.channels.getText().equals(rawChannels),"toggle off preserves raw text after reopen");
            for(var station:areas)check(!live.capture(station,false).protectsRemotePointer(),"off removes only catalog reasons");
            check(live.capture(alias,false).protectsRemotePointer() && live.capture(groupOnly,false).protectsRemotePointer()
                && live.capture(dupe,false).protectsRemotePointer(),"custom-only channels and groups still admitted");
            editor.close();
        } finally {Locale.setDefault(original);}
    }

    public static void main(String[] args)throws Exception{
        if(args.length>0)System.load(args[0]);
        var state=new CatalogStoreBoundary();
        var context=state.context();
        var store=new TvXrayStore(context);
        var pipe=new CatalogPipe(context);
        var a=new CatalogActivity(pipe);
        var known=new Group("測試保護組");
        var other=new Group("其他組");
        var hk=new Channel("unknown-hk","无线新闻台",other);
        var mo=new Channel("澳視澳門","澳门电视台",other);
        var tw=new Channel("台視","台湾电视台",other);
        var dupe=new Channel("TVBS","TVBS HD",known);
        var cn=new Channel("CCTV-1","中央一套",other);
        var groupOnly=new Channel("SYNTHETIC-GROUP-ONLY","group-only",known);
        var custom=new Channel("Private-1","fixture",other);
        check(store.read().state()==TvXrayStore.State.ABSENT,"fresh setting absent");
        check(!pipe.automaticLive("","翡翠台","",false,false),"fresh install default off");
        var off=draft(false);
        store.saveValidated(off); raw(store,false);
        check(!state.disk.get("record").contains(GROUPS)&&!state.disk.get("record").contains(LINK),"actual ciphertext excludes raw text");
        check(!pipe.automaticLive("",hk.getName(),hk.getShow(),false,false),"off excludes HK catalog-only station");
        check(pipe.automaticLive("",custom.getName(),custom.getShow(),false,false),"off preserves custom station");
        check(pipe.automaticLive(known.getName(),groupOnly.getName(),groupOnly.getShow(),false,false),"off preserves custom group");
        check(pipe.automaticLive("",dupe.getName(),dupe.getShow(),false,false),"same catalog entry still selected explicitly when off");
        var on=draft(true);
        store.saveValidated(on); raw(store,true);
        for(var s:List.of(hk,mo,tw))check(pipe.automaticLive("",s.getName(),s.getShow(),false,false),"regional alias selected");
        check(pipe.automaticLive("",custom.getName(),custom.getShow(),false,false),"on does not replace custom station");
        check(!pipe.automaticLive("",cn.getName(),cn.getShow(),false,false),"no mainland station in auto catalog");
        check(!pipe.automaticLive("港台組","港台綜合","翡翠台備用",false,false),"no implicit regional/substring wildcard");
        var both=new ChannelRules(on.groups(),on.channels(),on.builtin()).decide(known.getName(),dupe.getName(),dupe.getShow(),false);
        check(both.customGroup()&&both.customChannel()&&both.builtIn()&&both.selected(),"three matching reasons still one boolean route");
        a.mGroup=known;a.mChannel=dupe;
        var ticket=a.capture(dupe,false);
        check(ticket.isCurrent()&&ticket.protectsRemotePointer(),"one owned protected request for deduplicated route");
        check("held".equals(LiveSourceAdmission.resolve(ticket,true,()->"ordinary",()->"held")),"scoped branch chosen once");
        a.manualToggle();
        var manualOff=a.capture(dupe,false);
        check(!ticket.isCurrent()&&!manualOff.protectsRemotePointer(),"manual OFF priority and earlier request retired");
        check(!a.capture(dupe,false).protectsRemotePointer(),"manual OFF survives same station replay");
        check(!a.capture(dupe,true).protectsRemotePointer(),"automatic catalog does not apply catch-up");
        a.manualToggle();
        check(a.capture(dupe,true).protectsRemotePointer(),"explicit manual ON may request protected catch-up; parser support is separate");
        a.mGroup=other;a.mChannel=cn;
        check(!a.capture(cn,false).protectsRemotePointer(),"manual toggle does not follow into another station");
        store.saveValidated(off); raw(store,false);
        check(!pipe.automaticLive("",tw.getName(),tw.getShow(),false,false),"switch back off subtracts only catalog");
        check(pipe.automaticLive("",custom.getName(),custom.getShow(),false,false),"plus/minus switch does not erase custom rules");
        check(store.resetVerifiedFingerprint(),"record rewrite can reset only pin");
        raw(store,false); check(store.read().value().pin().isEmpty(),"pin reset did not rewrite playlist text");

        int ordinary=0,held=0;
        for(boolean focusOnly:new boolean[]{false,true}){
            a.mGroup=focusOnly?other:known; a.mChannel=groupOnly;
            var route=a.capture(groupOnly,false);
            String decision=LiveSourceAdmission.resolve(route,true,()->"ordinary",()->"held");
            check(route.protectsRemotePointer()==true,"same captured source, different UI focus");
            if(decision.equals("ordinary"))ordinary++;else if(decision.equals("held"))held++;
        }
        check(ordinary==0&&held==2,"correct number of ordinary vs held branches across focus");
        a.mGroup=known;a.mChannel=groupOnly;
        a.manualToggle();
        check(!a.capture(groupOnly,false).protectsRemotePointer(),"selected user's manual OFF still applies when same group focused");
        a.mGroup=other;
        a.capture(groupOnly,false); // method compares identity of focused group + same station
        a.mGroup=known;
        check(!a.capture(groupOnly,false).protectsRemotePointer(),"same station manual OFF must survive focus");
        var wrongStation=new Channel("Synthetic-unmatched","other-station",other);
        a.mGroup=known; a.mChannel=wrongStation;
        check(!a.capture(wrongStation,false).protectsRemotePointer(),"focus on protected group must not claim another station");
        {
            check(!a.effectiveChoice(),"result-to-player routing cannot borrow UI focus");
            var queued=LivePlayRequest.live(groupOnly,0);
            groupOnly.setGroup(other);
            a.mGroup=other;
            check(a.capture(queued).protectsRemotePointer(),"already queued request keeps immutable original group");
            check(!queued.matches(groupOnly),"main controller rejects the result for an actual group replacement");
            check(!a.capture(groupOnly,false).protectsRemotePointer(),"new actual group opens a new eligibility decision");
            // Manual OFF for one group must not become OFF for an actual other group.
            groupOnly.setGroup(known);a.mGroup=other;a.mChannel=groupOnly;
            a.manualToggle();
            check(!a.capture(groupOnly,false).protectsRemotePointer()&&!a.effectiveChoice(),"manual and admission share owner key, independently of visible focus");
            groupOnly.setGroup(new Group("第二組"));
            check(a.capture(groupOnly,false).protectsRemotePointer(),"true channel group change retires old manual override");
            var ungrouped=new Channel("Unknown","unmatched",null);
            a.mGroup=known;a.mChannel=ungrouped;
            check(!a.capture(ungrouped,false).protectsRemotePointer()&&!a.effectiveChoice(),"no actual group means empty rule input, not UI group");
        }
        settingsReopen(context);
        state.disk.remove("iv");
        check(store.read().state()==TvXrayStore.State.DAMAGED,"actual wrong storage shape rejected");
        check(pipe.automaticLive("",cn.getName(),cn.getShow(),false,false),"damaged ordinary auto profile does not silently downgrade");
        check(pipe.automaticLive("",cn.getName(),cn.getShow(),false,true),"damaged profile still blocks LAN exemption");
        check(!pipe.automaticLive("",dupe.getName(),dupe.getShow(),true,false),"catch-up excluded from auto decision");
        System.out.println("PASS_EXISTING_SWITCH_STORE_MANUAL_AND_ADMISSION assertions="+checks);
        System.out.println("FIX_FOCUS_INDEPENDENT_ROUTE"+" same_channel=true same_config=true sole_focus_moved=true expected_proxy=true ordinary_extractor_selected="+ordinary+" held="+held+" manual_override_lost=false reverse_false_match=false");
    }
}
