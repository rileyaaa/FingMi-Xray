import java.util.*;

public class NavigationHarness {
    static int passed, total;
    static void check(boolean ok, String why) { if (!ok) throw new AssertionError(why); }
    static void test(String name, Runnable body) {
        total++;
        try { body.run(); passed++; System.out.println("PASS " + name); }
        catch (Throwable failed) { System.out.println("FAIL " + name + ": " + failed.getMessage()); }
    }
    static Channel c(String name,String... ids){
        return new Channel(name,Arrays.stream(ids).map(id->"http://127.0.0.1:8123/"+id).toArray(String[]::new));
    }
    static Group g(String name,Channel... rows){return new Group(name,false,rows);}
    static Group favorites(Channel... rows){return new Group("Favorites",true,rows);}
    static Controller setup(boolean across,Group owner,int position,Group... groups){
        LiveSetting.across=across;
        Controller controller=new Controller(new Host(groups));
        owner.setPosition(position);
        controller.selectGroup(owner);
        if(position>=0 && position<owner.getChannel().size())controller.selectChannel(owner.current());
        controller.host.tunes.clear();
        controller.host.displayed.clear();
        return controller;
    }
    static void tunes(Controller c,Channel... expected){
        check(c.host.tunes.equals(List.of(expected)), "unexpected route: "+c.host.tunes.stream().map(v->v.name).toList());
    }
    static void position(int[] found,int group,int row){
        check(Arrays.equals(found,new int[]{group,row}), "position "+Arrays.toString(found)+" expected ["+group+","+row+"]");
    }
    static int[] saved(Channel old,Group owner,Group... current){
        LiveConfig config=new LiveConfig();
        old.group(owner);
        config.home.keep(old);
        return config.findKeepPosition(List.of(current));
    }
    public static void main(String[] args) {
        test("Across next from the last removed favorite reaches first provider",()->{
            Channel old=c("Old","old"), a=c("A","a"), b=c("B","b");
            Group keep=favorites(old), ga=g("News",a), gb=g("Sports",b);
            Controller c=setup(true,keep,0,keep,ga,gb);keep.getChannel().clear();keep.setPosition(-1);
            c.nextChannel();tunes(c,a);check(c.state.group==ga,"group not selected");
            check(c.host.displayed.equals(List.of(ga)),"group UI not selected");
        });
        test("Across previous from empty favorite reaches last eligible provider row",()->{
            Channel old=c("Old","old"), x=c("X","x"), y=c("Y","y");
            Group keep=favorites(old), first=g("First",c("A","a")), empty=g("Empty"), last=g("Last",x,y);
            Controller c=setup(true,keep,0,keep,first,empty,last);keep.getChannel().clear();keep.setPosition(-1);
            c.host.cursor=1; // stale focus from an earlier selection
            c.prevChannel();tunes(c,y);check(c.state.group==last,"wrong previous provider");
        });
        test("Across off after removal never tunes a different group",()->{
            Channel old=c("Old","old");Group keep=favorites(old), p=g("P",c("A","a"));
            Controller c=setup(false,keep,0,keep,p);keep.getChannel().clear();keep.setPosition(-1);
            c.nextChannel();c.prevChannel();tunes(c);check(c.state.group==keep,"Across off changed group");
        });
        test("all visible rows empty: no tuning, state remains selected group",()->{
            Group old=favorites(), none=g("None");Controller c=setup(true,old,-1,old,none);
            c.nextChannel();c.prevChannel();tunes(c);check(c.state.group==old,"changed empty row");
        });
        test("only ordinary group at edge wraps itself even with Across enabled",()->{
            Channel a=c("A","a"),b=c("B","b");Group p=g("P",a,b);
            Controller c=setup(true,p,1,p);c.nextChannel();c.prevChannel();tunes(c,a,b);
        });
        test("only nonempty favorite locally wraps when no provider is playable",()->{
            Channel a=c("A","a"),b=c("B","b");Group p=favorites(a,b);
            Controller c=setup(true,p,1,p,g("Empty"));c.nextChannel();c.prevChannel();tunes(c,a,b);
        });
        test("stale group with same labels after source replacement cannot send request",()->{
            Channel a=c("A","a"),b=c("B","b");Group old=g("News",a,b), replacement=g("News",c("A","newA"),c("B","newB"));
            Controller c=setup(true,old,0,old);c.host.groups.set(0,replacement);
            c.nextChannel();tunes(c);check(old.position==0,"old row changed");
        });
        test("lost position previous picks last row within active group, not another feed",()->{
            Channel a=c("A","a"),b=c("B","b");Group p=g("P",a,b), q=g("Q",c("C","c"));
            Controller c=setup(true,p,-1,p,q);c.prevChannel();tunes(c,b);check(c.state.group==p,"left current group");
        });
        test("normal local edge, cross group and stale focus keep expected order",()->{
            Channel a=c("A","a"),b=c("B","b"),n=c("N","n");
            Group keep=favorites(c("Favorite","f")), p=g("News",a,b),q=g("Other",n);
            Controller c=setup(true,p,0,keep,p,q);c.host.cursor=0;
            c.nextChannel();c.nextChannel();c.prevChannel();tunes(c,b,n,b);
            Controller no=setup(false,p,1,keep,p,q);no.nextChannel();no.prevChannel();tunes(no,a,b);
        });
        test("removed favorite with exact ordinary station and line in later provider resumes that line",()->{
            Group old=favorites(c("Station","chosen"));Channel first=c("Station","first"), right=c("Station","a","chosen");
            int[] found=saved(old.getChannel().get(0),old,favorites(),g("P",first),g("Q",right));
            position(found,2,0);check(right.index==1&&first.index==0,"wrong line");
        });
        test("removed unnamed favorite requires unique exact saved line",()->{
            Channel old=c("","chosen"), row=c("","other","chosen");Group before=favorites(old);
            position(saved(old,before,favorites(),g("P",c("Other","other")),g("Q",row)),2,0);
            check(row.index==1,"line not restored");
        });
        test("multiple same name and line providers must not guess or mutate",()->{
            Channel old=c("Station","chosen"), a=c("Station","a","chosen"),b=c("Station","b","chosen");
            position(saved(old,favorites(old),favorites(),g("P",a),g("Q",b)),1,0);
            check(a.index==0&&b.index==0,"ambiguous line mutated");
        });
        test("missing line or changed station name does not restore unrelated channel",()->{
            Channel old=c("Station","chosen"), other=c("Other","a","chosen"),wrong=c("Station","wrong");
            position(saved(old,favorites(old),favorites(),g("P",wrong),g("Q",other)),1,0);
            check(other.index==0&&wrong.index==0,"changed candidate mutated");
        });
        test("ordinary existing bookmark exact same provider has priority",()->{
            Channel old=c("Station","chosen"), wrong=c("Station","chosen"), row=c("Station","a","chosen");
            position(saved(old,g("P",old),favorites(),g("Q",wrong),g("P",row)),2,0);
            check(row.index==1&&wrong.index==0,"wrong provider");
        });
        test("still-existing favorite keeps its exact matching line",()->{
            Channel old=c("Station","chosen"), row=c("Station","a","chosen"), source=c("Station","b","chosen");
            position(saved(old,favorites(old),favorites(row),g("P",source)),0,0);
            check(row.index==1&&source.index==0,"favorite lost");
        });
        test("matching provider name fallback retains existing semantics",()->{
            Channel old=c("Station","retired"), row=c("Station","new"), other=c("Station","else","retired");
            position(saved(old,g("P",old),favorites(),g("P",row),g("Q",other)),1,0);
            check(other.index==0,"changed source group unexpectedly");
        });
        test("literal Favorites provider name keeps prior matching-row preference",()->{
            Channel old=c("Station","retired"), row=c("Station","new"), other=c("Station","else","retired");
            position(saved(old,g("Favorites",old),favorites(),g("Favorites",row),g("P",other)),1,0);
            check(other.index==0,"ambiguously interpreted provider bookmark as removed favorite");
        });
        test("ordinary unknown bookmark retains existing default",()->{
            Channel old=c("NoMatch","old"), row=c("Station","fresh");
            position(saved(old,g("Gone",old),favorites(),g("P",row)),1,0);
        });
        System.out.println("TV_LIVE_NAVIGATION_RESUME_HOST "+passed+"/"+total);
        if(passed!=total)System.exit(1);
    }
}
