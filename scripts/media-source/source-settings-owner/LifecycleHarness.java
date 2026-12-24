class LifecycleHarness {
 static int pass,total;
 static void check(boolean v,String reason){if(!v)throw new AssertionError(reason);}
 static void test(String name,Runnable r){total++;try{r.run();pass++;System.out.println("PASS "+name);}catch(Throwable e){System.out.println("FAIL "+name+" "+e.getMessage());}}
 public static void main(String[] args){
  test("buffering video retires on built-in refresh",()->{var p=new Playback();p.onResume(null);p.loadTestVideo();check(p.player.count==1&&!p.player.playing,"fixture not buffering");p.reset();check(p.player.count==0&&p.player.stops==1&&p.player.clears==1&&p.video.player==null,"hidden buffered item remains");});
  test("paused video retires after default selection",()->{var p=new Playback();p.onResume(null);p.loadTestVideo();p.onPause(null);p.reset();check(p.player.count==0,"paused hidden item remains");});
  test("refresh while stopped does not start a newly created background player",()->{var p=new Playback();p.loadTestVideo();check(!p.player.intent&&p.video.player==null,"new offscreen player started");p.onResume(null);check(p.player.intent&&p.video.player==p.player,"normal resume failed");});
  test("refresh while paused does not attach surface until resume",()->{var p=new Playback();p.onResume(null);p.loadTestVideo();p.onPause(null);p.reset();p.loadTestVideo();check(!p.player.intent&&p.video.player==null,"offscreen player attached or started");p.onResume(null);check(p.player.intent&&p.video.player==p.player,"normal resume failed");});
  test("new GIF waits for normal foreground",()->{var p=new Playback();p.loadTestGif();check(!p.drawable.active,"GIF animated in background");p.onResume(null);check(p.drawable.active,"normal GIF resume failed");p.onPause(null);check(!p.drawable.active,"GIF not paused");});
  test("running video still attaches and releases normally",()->{var p=new Playback();p.onResume(null);p.loadTestVideo();p.player.playing=true;check(p.player.intent&&p.video.player==p.player,"foreground broken");p.reset();check(p.player.count==0&&p.video.player==null,"playing item not released");});
  System.out.println("WALL_LIFECYCLE "+pass+"/"+total);if(pass!=total)System.exit(1);
 }
}
