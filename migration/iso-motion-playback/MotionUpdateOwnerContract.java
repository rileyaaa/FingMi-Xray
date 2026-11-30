package com.fongmi.android.tv.ui.dialog;
final class MotionUpdateOwnerContract {
  static int n;
  static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);n++;}
  public static void main(String[] args){
    MotionUpdateOwner o=new MotionUpdateOwner();Object p=new Object(),q=new Object(),a=new String("same"),b=new String("same");
    check(o.begin(null,a)==null&&o.begin(p,null)==null,"no playback owner");
    MotionUpdateOwner.Ticket first=o.begin(p,a);
    check(first!=null&&o.pending(),"begin current update");
    check(o.begin(p,a)==null,"no parallel request");
    check(!o.finish(first,q,a)&&!o.pending(),"wrong player rejected");
    first=o.begin(p,a);
    check(!o.finish(first,p,b)&&!o.pending(),"same URI different item rejected");
    first=o.begin(p,a);o.invalidate();MotionUpdateOwner.Ticket next=o.begin(p,a);
    check(!o.finish(first,p,a)&&o.pending(),"same item playback event invalidates old receipt");
    check(o.finish(next,p,a)&&!o.pending(),"current receipt delivered");
    check(!o.finish(next,p,a),"duplicate ignored");
    first=o.begin(p,a);o.invalidate();next=o.begin(q,b);
    check(!o.finish(first,p,a)&&o.pending(),"old owner cannot clear successor");
    check(o.finish(next,q,b),"new owner delivered");
    first=o.begin(p,a);o.release();
    check(!o.finish(first,p,a)&&!o.pending(),"release ignores late receipt");
    check(o.begin(p,a)==null,"released panel cannot begin");
    System.out.println("PASS_MOTION_UPDATE_OWNER "+n+" NOT_ANDROID_PLAYBACK");
  }
}
