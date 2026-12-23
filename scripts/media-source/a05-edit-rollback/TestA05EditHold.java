package org.fingmi593.wholeproof;
import java.util.*;
public final class TestA05EditHold {
    static int checks;
    static final String GOOD="http://127.0.0.1:19341/a05/known-a.json";
    static final A05EditHold.Frame VIEW=new A05EditHold.Frame(false,101,"owned root",GOOD),
        EDIT=new A05EditHold.Frame(true,102,"edit root",GOOD);
    static final class D implements A05EditHold.Device {
        long at=10,first=0,trigger=520,delay=500;
        String policy="valid";
        final ArrayList<String> key=new ArrayList<>();
        int reads,postReads;
        boolean sent=true,release=true;
        boolean pendingWindowRead,emptyPublication;
        public boolean unsettledWindowRead(){return pendingWindowRead;}
        public boolean emptyWindowPublication(){return emptyPublication;}
        public long now(){return at;}
        public long threshold(){return delay;}
        public A05EditHold.Frame read(){
            reads++;
            if(first==0&&policy.equals("before"))return null;
            if(first==0&&policy.equals("wrong-precheck")&&reads==2)return new A05EditHold.Frame(false,101,"replacement",GOOD);
            if(first==0&&policy.equals("too-late-before")&&reads==2){at+=236;return VIEW;}
            if(first==0||at-first<trigger)return VIEW;
            pendingWindowRead=false;emptyPublication=false;
            if(policy.startsWith("post-release-safe-")){
                if(key.size()==1){pendingWindowRead=true;emptyPublication=true;return null;}
                if(policy.equals("post-release-safe-original"))return VIEW;
                if(policy.equals("post-release-safe-missing")){pendingWindowRead=true;emptyPublication=true;return null;}
                if(policy.equals("post-release-safe-foreign"))return new A05EditHold.Frame(false,101,"other settings root",GOOD);
                if(policy.equals("post-release-safe-ambiguous")){pendingWindowRead=true;return null;}
                if(policy.equals("post-release-safe-edit"))return EDIT;
                throw new AssertionError();
            }
            if(policy.startsWith("post-release-")){
                if(key.size()==1){pendingWindowRead=true;return null;}
                if(policy.equals("post-release-original-then-edit"))return ++postReads==1?VIEW:EDIT;
                if(policy.equals("post-release-original-only"))return VIEW;
                if(policy.equals("post-release-foreign"))return ++postReads==1?
                    new A05EditHold.Frame(false,101,"other settings root",GOOD):EDIT;
                if(policy.equals("post-release-modal-replaced")){
                    postReads++;
                    return postReads==1?VIEW:postReads>=4?new A05EditHold.Frame(true,103,"other editor",GOOD):EDIT;
                }
            }
            return switch(policy){
                case "missing"->null;
                case "different-url"->new A05EditHold.Frame(true,102,"edit root",GOOD.replace("19341","19342"));
                case "unchanged-window"->new A05EditHold.Frame(true,101,"edit root",GOOD);
                case "root-changed"->new A05EditHold.Frame(false,101,"changed root",GOOD);
                case "move-after-release"->key.size()==2?null:EDIT;
                case "move-second-read"->key.size()==2&&++postReads>=2?null:EDIT;
                default->EDIT;
            };
        }
        public boolean down(long t){if(t!=at||!key.isEmpty())throw new AssertionError();first=t;key.add("D");return sent;}
        public boolean release(long t,boolean cancel){if(t!=first||!key.equals(List.of("D")))throw new AssertionError();key.add(cancel?"U_CANCEL":"U");return release;}
        public void pause(long m) throws InterruptedException {
            if(policy.equals("interrupted"))throw new InterruptedException();
            at+=m;
        }
    }
    static void test(D model,String code,String... sends){
        if(!A05EditHold.run(model).equals(code)||!model.key.equals(List.of(sends)))
            throw new AssertionError("state "+model.policy+" "+model.key+" expected "+code);
        checks++;
    }
    public static void main(String[] args){
        test(new D(),"EDIT_AND_HELD_RELEASE","D","U_CANCEL");
        for(String bad:List.of("missing","different-url","unchanged-window","root-changed","interrupted")){
            var d=new D();d.policy=bad;
            test(d,"EDIT_WINDOW_UNWITNESSED","D","U_CANCEL");
            Thread.interrupted();
        }
        for(String bad:List.of("wrong-precheck","too-late-before")){
            var d=new D();d.policy=bad;test(d,"PRECHECK_UNSTABLE");
        }
        var d=new D();d.trigger=210;test(d,"EDIT_WINDOW_UNWITNESSED","D","U_CANCEL");
        d=new D();d.trigger=2000;test(d,"EDIT_WINDOW_UNWITNESSED","D","U_CANCEL");
        d=new D();d.sent=false;test(d,"DOWN_UNWITNESSED","D","U_CANCEL");
        d=new D();d.release=false;test(d,"RELEASE_UNWITNESSED","D","U_CANCEL");
        d=new D();d.policy="move-after-release";test(d,"EDIT_WINDOW_CHANGED_AFTER_RELEASE","D","U_CANCEL");
        d=new D();d.policy="move-second-read";test(d,"EDIT_WINDOW_CHANGED_AFTER_RELEASE","D","U_CANCEL");
        d=new D();d.delay=1300;test(d,"PRECHECK_UNWITNESSED");
        d=new D();d.policy="before";test(d,"PRECHECK_UNWITNESSED");
        d=new D();d.policy="post-release-original-then-edit";test(d,"EDIT_AND_HELD_RELEASE","D","U_CANCEL");
        d=new D();d.policy="post-release-original-only";test(d,"EDIT_POST_RELEASE_WINDOW_UNWITNESSED","D","U_CANCEL");
        d=new D();d.policy="post-release-foreign";test(d,"EDIT_POST_RELEASE_WINDOW_UNWITNESSED","D","U_CANCEL");
        d=new D();d.policy="post-release-modal-replaced";test(d,"EDIT_WINDOW_CHANGED_AFTER_RELEASE","D","U_CANCEL");
        for(String safe:List.of("post-release-safe-original","post-release-safe-missing")){
            d=new D();d.policy=safe;test(d,"EDIT_RELEASED_SAFE_UI_PENDING","D","U_CANCEL");
        }
        for(String bad:List.of("post-release-safe-foreign","post-release-safe-ambiguous")){
            d=new D();d.policy=bad;test(d,"EDIT_POST_RELEASE_WINDOW_UNWITNESSED","D","U_CANCEL");
        }
        d=new D();d.policy="post-release-safe-edit";test(d,"EDIT_AND_HELD_RELEASE","D","U_CANCEL");
        d=new D();d.policy="post-release-safe-original";d.release=false;test(d,"RELEASE_UNWITNESSED","D","U_CANCEL");
        for(String candidate:List.of("http://127.0.0.1:00193/a05/known-a.json","http://127.0.0.1:1000/a05/known-a.json",
                 "http://127.0.0.1:65536/a05/known-a.json",GOOD+"?a=1",GOOD.replace("127.0.0.1","localhost"),
                 GOOD.replace("known-a","known-b"))){
            if(A05EditHold.local(candidate))throw new AssertionError("accepted out-of-scope fixture");
            checks++;
        }
        System.out.printf("A05_OWNED_REMOTE_HOLD_STATE %d/%d JVM; no real key sent to an Android device%n",checks,checks);
    }
}
