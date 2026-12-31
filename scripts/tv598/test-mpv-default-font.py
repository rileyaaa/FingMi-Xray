#!/usr/bin/env python3
"""Actual font-default source with authored sfnt metadata; not native rendering."""
from pathlib import Path
import subprocess,tempfile
R=Path(__file__).resolve().parents[2]
HARNESS=r'''
package androidx.media3.mpvplayer;
import java.io.*; import java.nio.charset.StandardCharsets; import java.nio.file.Files;
import androidx.media3.common.text.SubtitleFontFile;
public final class DefaultFontCheck {
 static int n;
 static void yes(boolean v){n++;if(!v)throw new AssertionError(n);}
 static String value(MpvSubtitleOptions o,int i){return new String(o.options()[i],StandardCharsets.UTF_8);}
 static void font(File p,String family)throws Exception{
  byte[] name=family.getBytes(StandardCharsets.UTF_16BE);
  try(var d=new DataOutputStream(new FileOutputStream(p))){
   d.writeInt(0x00010000);d.writeShort(1);d.writeShort(0);d.writeShort(0);d.writeShort(0);
   d.writeInt(0x6e616d65);d.writeInt(0);d.writeInt(28);d.writeInt(18+name.length);
   d.writeShort(0);d.writeShort(1);d.writeShort(18);
   d.writeShort(3);d.writeShort(1);d.writeShort(0x409);d.writeShort(1);d.writeShort(name.length);d.writeShort(0);d.write(name);
  }
 }
 public static void main(String[] args)throws Exception{
  File root=new File(args[0]),a=new File(root,"system"),b=new File(root,"product");a.mkdir();b.mkdir();
  yes(MpvSubtitleOptions.findSystemFont(a,b)==null);
  File noto=new File(b,"NotoSans-Regular.ttf");font(noto,"Synthetic Noto");
  var second=MpvSubtitleOptions.findSystemFont(a,b);
  yes(second.file().file.equals(noto.getAbsoluteFile())&&second.family().equals("Synthetic Noto"));
  File bad=new File(a,"Roboto-Regular.ttf");Files.writeString(bad.toPath(),"not a font");
  yes(MpvSubtitleOptions.findSystemFont(a,b).equals(second));
  File roboto=new File(a,"NotoSans-Regular.ttf");font(roboto,"Synthetic Roboto");
  var first=MpvSubtitleOptions.findSystemFont(a,b);
  yes(first.family().equals("Synthetic Roboto")&&first.file().file.equals(roboto.getAbsoluteFile()));
  var defaults=new MpvSubtitleOptions(new MpvSubtitleOptions.Builder(),first);
  yes(value(defaults,12).equals("Synthetic Roboto"));
  yes(value(defaults,13).equals(a.getAbsolutePath()));
  yes(defaults.fontFile().faceIndex==0&&defaults.fontFile().file.equals(roboto.getAbsoluteFile()));
  var explicitFile=new SubtitleFontFile(noto,0);
  var explicit=new MpvSubtitleOptions(new MpvSubtitleOptions.Builder().setFontFile(explicitFile).setFontFamily("Chosen family"),first);
  yes(explicit.fontFile().equals(explicitFile)&&value(explicit,12).equals("Chosen family"));
  yes(value(explicit,13).equals(b.getAbsolutePath()));
  var familyOnly=new MpvSubtitleOptions(new MpvSubtitleOptions.Builder().setFontFamily("User family"),first);
  yes(value(familyOnly,12).equals("User family")&&familyOnly.fontFile()==null);
  var absent=new MpvSubtitleOptions(new MpvSubtitleOptions.Builder(),null);
  yes(value(absent,12).equals("sans-serif")&&value(absent,13).isEmpty()&&absent.fontFile()==null);
  yes(value(defaults,0).equals("100.0")&&value(defaults,14).equals(Double.toString(720*.046)));
  byte[][] read=defaults.options();read[12][0]='X';yes(value(defaults,12).equals("Synthetic Roboto"));
  yes(bad.delete());font(bad,"Preferred family");
  yes(MpvSubtitleOptions.findSystemFont(a,b).family().equals("Preferred family"));
  System.out.println("TV598_MPV_DEFAULT_FONT "+n+" PASS REAL_SOURCE_SYNTHETIC_METADATA_NOT_ANDROID");
 }
}
'''
with tempfile.TemporaryDirectory(prefix='tv598-default-font-')as d:
 p=Path(d);h=p/'DefaultFontCheck.java';h.write_text(HARNESS)
 base=R/'tv/overrides/app/src/main/java'
 src=[base/'androidx/media3/mpvplayer/MpvSubtitleOptions.java',base/'androidx/media3/exoplayer/libass/LibassFontFile.java',base/'androidx/media3/common/text/SubtitleFontFile.java',h]
 subprocess.run(['javac','--release','21','-proc:none','-d',str(p/'classes'),*[str(s)for s in src]],check=True)
 subprocess.run(['java','-cp',str(p/'classes'),'androidx.media3.mpvplayer.DefaultFontCheck',str(p)],check=True)
