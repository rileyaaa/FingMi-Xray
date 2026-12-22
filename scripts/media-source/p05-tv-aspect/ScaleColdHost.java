package org.fingmi593.wholeproof;

import android.graphics.Rect;

final class ScaleColdHost implements ScaleActor.Device {
    final ScaleActorHost fake;
    final boolean changed;
    int reads;
    ScaleColdHost(String fail,int which,boolean vary){
        fake=new ScaleActorHost(fail,which,false);
        changed=vary;
    }
    ScaleReader.Scope decorate(ScaleReader.Scope s,int delta){
        if(s==null)return null;
        return new ScaleReader.Scope(s.window()+delta,null,null,null,new Rect(0,0,1280,640),new Rect(1,1,1279,639));
    }
    public long now(){return fake.now();}
    public void sleep(long ms){fake.sleep(ms);}
    public ScaleReader.Scope scope(){return decorate(fake.scope(),0);}
    public ScaleReader.Hidden hidden(){
        var source=fake.hidden();
        return source==null?null:new ScaleReader.Hidden(decorate(source.scope(),changed?reads++:0),null);
    }
    public ScaleReader.Strip read(){
        var source=fake.read();
        return source==null?null:new ScaleReader.Strip(decorate(source.scope(),0),source.row(),source.label());
    }
    public boolean open(ScaleReader.Hidden a,ScaleReader.Hidden b){return fake.open(a,b);}
    public boolean nav(ScaleReader.Strip a,ScaleReader.Strip b,boolean next){return fake.nav(a,b,next);}
    public boolean hide(ScaleReader.Strip a,ScaleReader.Strip b){return fake.hide(a,b);}
    static void need(boolean pass){if(!pass)throw new AssertionError();}
    static ScaleColdHost run(String fail,int index,String mode,String prefix){
        var next=new ScaleColdHost(fail,index,false);
        var packet=ScaleWhole.cold(next,mode);
        if(!packet.startsWith(prefix))throw new AssertionError(packet);
        return next;
    }
    public static void main(String[] args){
        String pass=ScaleWhole.COLD_PREFIX, bad=ScaleWhole.COLD_BAD;
        var f=run("",0,"PV_COLD_VIEW",pass+"VIEW;0,0,1280,640;1,1,1279,639");
        need(f.fake.menu==0&&f.fake.move==0&&f.fake.back==0&&f.fake.center==0);
        f=run("",0,"PV_COLD_READ_ORIGINAL",pass+"Original;Original;0;0;");
        need(f.fake.center==0&&f.fake.back==1&&f.fake.menu==1);
        f=run("",0,"PV_COLD_SET_FILL",pass+"Original;Fill;1;");
        need(f.fake.center==1&&f.fake.back==1&&f.fake.menu==1);
        f=run("",1,"PV_COLD_READ_FILL",pass+"Fill;Fill;0;0;");
        need(f.fake.center==0&&f.fake.back==1);
        f=run("",0,"PV_COLD_READ_FILL",bad+"_MODE_REFUSED");
        need(f.fake.center==0&&f.fake.back==0);
        f=run("no-owner",0,"PV_COLD_SET_FILL",bad+"_HIDDEN_OWNER_UNWITNESSED");
        need(f.fake.menu==0&&f.fake.center==0);
        f=run("bad-center-ack",0,"PV_COLD_SET_FILL",bad+"_KEY_UNACKNOWLEDGED");
        need(f.fake.center==1&&f.fake.back==0);
        f=run("bad-exit-owner",0,"PV_COLD_SET_FILL",bad+"_RESTORE_UNWITNESSED");
        need(f.fake.center==1&&f.fake.back==1);
        f=run("lose-owner",0,"PV_COLD_SET_FILL",bad+"_FOCUS_UNWITNESSED");
        need(f.fake.center==0&&f.fake.back==0);
        f=new ScaleColdHost("",0,true);
        need(ScaleWhole.cold(f,"PV_COLD_VIEW").equals(bad)&&f.fake.menu==0&&f.fake.center==0);
        need(ScaleWhole.cold(f,"PV_MODE_FULL").equals(bad));
        System.out.println("P05_COLD_EXISTING_SCALEACTOR 11/11; viewport zero keys, one stock write, cold no write, no retry on refusal");
    }
}
