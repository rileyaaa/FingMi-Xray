package org.fingmi593.wholeproof;
final class ExitSeedHost {
    static void require(boolean v){if(!v)throw new AssertionError();}
    public static void main(String[] args){
        var a=new ScaleActorHost("",0,false);
        require(ExitSeed.run(a).equals(ExitSeed.SUCCEEDED));
        require(a.menu==1&&a.back==1&&a.center==0&&a.move>0&&a.idx==0&&!a.opened);
        var e=new ScaleActorHost("freeze",0,false);
        require(ExitSeed.run(e).equals("P05_EXIT_SEED_FOCUS_UNWITNESSED"));
        require(e.menu==1&&e.center==0&&e.back==0);
        var f=new ScaleActorHost("bad-back-ack",0,true);
        require(ExitSeed.run(f).equals("P05_EXIT_SEED_RESTORE_UNWITNESSED"));
        require(f.menu==0&&f.center==0&&f.back==1);
        var g=new ScaleActorHost("",2,true);
        require(ExitSeed.run(g).equals("P05_EXIT_SEED_MODE_REFUSED"));
        require(g.idx==2&&g.center==0&&g.back==0);
        var h=new ScaleActorHost("lose-owner",0,true);
        require(ExitSeed.run(h).equals("P05_EXIT_SEED_FOCUS_UNWITNESSED"));
        require(h.center==0&&h.back==0);
        var i=new ScaleActorHost("no-owner",0,false);
        require(ExitSeed.run(i).equals("P05_EXIT_SEED_HIDDEN_OWNER_UNWITNESSED"));
        require(i.menu==0&&i.center==0&&i.back==0);
        System.out.println("P05_EXIT_SEED_PUBLIC_API 12/12; no MODE change or picture; no Android");
    }
}
