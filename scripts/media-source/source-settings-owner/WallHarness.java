import test.WallSettings;
import java.nio.file.Files;
import java.awt.image.BufferedImage;
import javax.imageio.ImageIO;
import com.fongmi.android.tv.*;
import com.fongmi.android.tv.api.config.*;
import com.fongmi.android.tv.bean.Config;
import com.fongmi.android.tv.setting.Setting;
import com.fongmi.android.tv.utils.PermissionUtil;
import com.github.catvod.utils.*;
class WallHarness {
 static Config gif,png,bad,old;static int pass,total;
 static void check(boolean condition,String reason){if(!condition)throw new AssertionError(reason);}
 static void drain(){Task.drain();App.drain();}
 static void accept(WallSettings s,Config c){s.setConfig(c);if(PermissionUtil.pending!=null){var action=PermissionUtil.pending;PermissionUtil.pending=null;action.run();}}
 static byte[] file()throws Exception{return Files.readAllBytes(Path.wall(0).toPath());}
 static byte[] cache()throws Exception{return Files.readAllBytes(Path.wallCache().toPath());}
 static boolean unchanged(byte[] old,byte[] current){return java.util.Arrays.equals(old,current);}
 interface Test{void run()throws Exception;}
 static void test(String n,Test t)throws Exception{
   total++;WallConfig.get().cancel();drain();PermissionUtil.pending=null;PermissionUtil.grant=true;Path.failNextSourceMove=false;Config.reset();Config.seed(old.key,7);WallConfig.get().init();
   Setting.mode=2;Setting.type=0;Files.write(Path.wall(0).toPath(),new byte[]{1,2,3});Files.write(Path.wallCache().toPath(),new byte[]{4,5,6});
   try{t.run();pass++;System.out.println("PASS "+n);}catch(Throwable e){System.out.println("FAIL "+n+" "+e.getMessage());}
 }
 public static void main(String[] args)throws Exception{
  Path.root=Files.createTempDirectory(java.nio.file.Path.of("."),"wall-test-").toFile();
  var image=new BufferedImage(32,32,BufferedImage.TYPE_INT_RGB);
  image.setRGB(4,4,0x009921);
  var pg=new java.io.File(Path.root,"sample.png");var gf=new java.io.File(Path.root,"sample.gif");var bd=new java.io.File(Path.root,"bad.png");
  check(ImageIO.write(image,"png",pg),"png fixture");check(ImageIO.write(image,"gif",gf),"gif fixture");Files.write(bd.toPath(),new byte[]{42,20,9});
  var original=new java.io.File(Path.root,"old.png");image.setRGB(5,5,0x991122);check(ImageIO.write(image,"png",original),"old fixture");
  png=new Config(pg.toURI().toString());gif=new Config(gf.toURI().toString());bad=new Config(bd.toURI().toString());old=new Config(original.toURI().toString());
  test("failed custom image preserves selected built-in and old files",()->{var s=new WallSettings();byte[] old=file(),prev=cache();accept(s,bad);check(Setting.mode==2,"mode flipped before validation");drain();check(s.errors==1&&Setting.mode==2&&Setting.type==0&&unchanged(old,file())&&unchanged(prev,cache()),"failed file changed displayed wallpaper");});
  test("manual successful GIF changes mode only after acceptance",()->{var s=new WallSettings();accept(s,gif);check(Setting.mode==2,"mode flipped before acceptance");drain();check(s.ok==1&&Setting.mode==0&&Setting.type==1&&unchanged(Files.readAllBytes(gf.toPath()),file()),"valid selection not committed");});
  test("ordinary background GIF update cannot switch built-in mode",()->{WallConfig.load(gif,new com.fongmi.android.tv.impl.Callback());drain();check(Setting.mode==2&&Setting.type==0&&new WallSettings().builtIn(Setting.mode,Setting.type),"background load displaced built-in");});
  test("automatic custom GIF refresh still updates custom type",()->{Setting.mode=0;WallConfig.load(gif,new com.fongmi.android.tv.impl.Callback());drain();check(Setting.mode==0&&Setting.type==1,"custom automatic refresh failed");});
  test("normal default supersedes old queued manual custom",()->{var s=new WallSettings();byte[] old=file();accept(s,gif);s.normalDefault();drain();check(Setting.mode==3&&Setting.type==0&&unchanged(old,file())&&s.ok==0,"retired custom load won");});
  test("normal default supersedes old queued file permission",()->{var s=new WallSettings();s.setConfig(gif);s.normalDefault();var old=PermissionUtil.pending;old.run();drain();check(Setting.mode==3&&Setting.type==0&&s.ok==0,"old permission selected late");});
  test("denied file read does not activate custom",()->{PermissionUtil.grant=false;var s=new WallSettings();accept(s,png);drain();check(Setting.mode==2&&s.ok==0,"denial mutated settings");});
  test("failed final move restores old source, preview and mode",()->{var s=new WallSettings();var old=file();var prev=cache();Path.failNextSourceMove=true;accept(s,gif);drain();check(Setting.mode==2&&Setting.type==0&&s.errors==1&&unchanged(old,file())&&unchanged(prev,cache()),"failed publish changed prior data");});
  test("manual refresh from built-in keeps it until validated",()->{var s=new WallSettings();WallConfig.load(png,new com.fongmi.android.tv.impl.Callback());drain();s.refresh();check(Setting.mode==2,"refresh activated early");drain();check(Setting.mode==0&&Setting.type==0&&s.ok==1,"refresh did not activate");});
  test("legacy mode with stale custom type still chooses built-in resource",()->{check(new WallSettings().builtIn(3,2),"nonzero built-in mode selected custom video");});
  test("default cycles 4 to 1 with no loading",()->{Setting.mode=4;Setting.type=0;var s=new WallSettings();s.normalDefault();drain();check(Setting.mode==1&&Setting.type==0,"default cycle changed");});
  test("new manual selection supersedes earlier custom load",()->{var s=new WallSettings();accept(s,gif);accept(s,png);drain();check(Setting.mode==0&&Setting.type==0&&s.ok==1&&unchanged(Files.readAllBytes(pg.toPath()),file()),"old source won");});
  test("invalid new wallpaper never changes accepted URL or saved history",()->{
   var s=new WallSettings();accept(s,bad);check(old.key.equals(WallConfig.getUrl()),"unaccepted URL became visible");
   drain();check(s.errors==1&&old.key.equals(WallConfig.getUrl())&&Config.has(old.key)&&!Config.has(bad.key)&&Config.totalWrites==0,"invalid selection persisted");
  });
  test("edited wallpaper keeps accepted source until validated and commits old row once",()->{
   var s=new WallSettings();Config edited=Config.wall().url(gif.key).name("changed");accept(s,edited);
   check(old.key.equals(WallConfig.getUrl())&&Config.has(old.key)&&!Config.has(gif.key),"edit prematurely selected");
   drain();check(s.ok==1&&gif.key.equals(WallConfig.getUrl())&&!Config.has(old.key)&&Config.idOf(gif.key)==7&&Config.totalWrites==1,"valid edit not durable once");
   WallConfig.get().init();check(gif.key.equals(WallConfig.getUrl()),"cold edit readback lost");
  });
  test("invalid detached edit keeps original row and ID and refreshes it",()->{
   var s=new WallSettings();Config edited=Config.wall().url(bad.key);accept(s,edited);drain();
   check(s.errors==1&&Config.idOf(old.key)==7&&!Config.has(bad.key)&&old.key.equals(WallConfig.getUrl()),"bad edit displaced prior source");
   s.refresh();drain();check(s.ok==1&&old.key.equals(WallConfig.getUrl()),"refresh used rejected source");
  });
  test("durable save refusal restores both media files mode and original preference",()->{
   var s=new WallSettings();byte[] media=file(),preview=cache();Setting.mode=0;Setting.type=2;
   Prefers.put("config_2",old.key);Config.failWrite=true;accept(s,gif);drain();
   check(s.errors==1&&s.ok==0&&old.key.equals(WallConfig.getUrl())&&Config.idOf(old.key)==7&&!Config.has(gif.key)&&
         unchanged(media,file())&&unchanged(preview,cache())&&Setting.mode==0&&Setting.type==2&&old.key.equals(Prefers.getString("config_2")),"save failure poisoned existing wallpaper");
  });
  test("ordinary first new source persists only after decode",()->{
   Config.reset();WallConfig.get().init();var s=new WallSettings();accept(s,png);
   check(!Config.has(png.key)&&Config.totalWrites==0&&WallConfig.getUrl().isEmpty(),"first source published early");
   drain();check(s.ok==1&&Config.has(png.key)&&Config.totalWrites==1&&png.key.equals(WallConfig.getUrl())&&WallConfig.get().getConfig().getId()>0&&WallConfig.get().getConfig().getId()==Config.idOf(png.key),"accepted first source missing or unowned");
  });
  test("failed first durable insert/update leaves no provisional history row",()->{
   Config.reset();WallConfig.get().init();Config.failWrite=true;var s=new WallSettings();
   byte[] prior=file(),preview=cache();accept(s,png);drain();
   check(s.errors==1&&!Config.has(png.key)&&Config.totalWrites==0&&WallConfig.getUrl().isEmpty()&&
         unchanged(prior,file())&&unchanged(preview,cache())&&!Prefers.getPrefers().contains("config_2"),"failed new row leaked");
  });
  test("explicit clear removes only accepted custom row and survives cold readback",()->{
   Config.seed(gif.key,8);Config.seed(old.key,7);WallConfig.get().init();Setting.mode=0;Setting.type=1;
   var s=new WallSettings();s.setConfig(new Config(""));drain();
   check(s.ok==1&&!Config.has(old.key)&&Config.has(gif.key)&&Setting.mode==1&&Setting.type==0&&WallConfig.getUrl().isEmpty(),"clear did not retain other history and select built-in");
   WallConfig.get().init();check(WallConfig.getUrl().isEmpty()&&Setting.mode==1,"clear lost on cold init");
  });
  test("terminal clear refusal preserves prior selected appearance",()->{
   Setting.mode=0;Setting.type=1;Config.failDelete=true;var s=new WallSettings();s.setConfig(new Config(""));drain();
   check(s.errors==1&&s.ok==0&&Config.has(old.key)&&old.key.equals(WallConfig.getUrl())&&Setting.mode==0&&Setting.type==1,"failed clear changed appearance");
  });
  test("built-in replacement invalidates an unaccepted custom history request",()->{
   var s=new WallSettings();accept(s,gif);s.normalDefault();drain();
   check(Config.totalWrites==0&&!Config.has(gif.key)&&old.key.equals(WallConfig.getUrl())&&Setting.mode==3,"stale custom selection persisted after built-in");
  });
  System.out.println("WALL_SELECTION "+pass+"/"+total);if(pass!=total)System.exit(1);
 }
}
