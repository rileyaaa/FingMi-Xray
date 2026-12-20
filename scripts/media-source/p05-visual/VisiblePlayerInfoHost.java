package org.fingmi593.wholeproof;

final class VisiblePlayerInfoHost {
    static final Object OWNER=new Object();
    static VisiblePlayerInfo.Read sample(Object id,boolean play,boolean texture,int pos,long start,long end){
        return new VisiblePlayerInfo.Read(id,play,texture,pos,start,end);
    }
    static void need(boolean v){if(!v)throw new AssertionError();}
    public static void main(String[] args){
        var a=sample(OWNER,true,true,7200,3010,3040);
        var b=sample(OWNER,true,true,8270,4120,4180);
        var judge="P05_PUBLIC_INFO_TEXTURE_REPORTED_AND_CLOCK_ADVANCING";
        need(VisiblePlayerInfo.judge(a,b).equals(judge));
        need(VisiblePlayerInfo.judge(sample(OWNER,true,false,7200,3010,3040),
             sample(OWNER,true,false,8270,4120,4180)).equals("P05_PUBLIC_INFO_NON_TEXTURE_OR_PENDING_AND_CLOCK_ADVANCING"));
        var bad=new VisiblePlayerInfo.Read[]{
            null,sample(new Object(),true,true,8270,4120,4180),sample(OWNER,false,true,8270,4120,4180),
            sample(OWNER,true,false,8270,4120,4180),sample(OWNER,true,true,-1,4120,4180),
            sample(OWNER,true,true,106001,4120,4180),sample(OWNER,true,true,8270,3350,3360),
            sample(OWNER,true,true,8270,6040,6060),sample(OWNER,true,true,26100,4120,4180),
            sample(OWNER,true,true,7200,4120,4180),sample(OWNER,true,true,8200,4120,4119)
        };
        for(var x:bad)need(!VisiblePlayerInfo.judge(a,x).equals(judge));
        need(VisiblePlayerInfo.potential("Ready  ·  320 × 180  ·  TextureView"));
        need(VisiblePlayerInfo.potential("Buffering  ·  0 × 0  ·  SurfaceView"));
        need(!VisiblePlayerInfo.potential("video title"));
        System.out.println("P05_PUBLIC_INFO_DEVICE_DECISION 16/16; Android reference only, no device or raw text output");
    }
}
