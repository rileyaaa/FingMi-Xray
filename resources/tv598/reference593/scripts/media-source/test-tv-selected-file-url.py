# SPDX-License-Identifier: GPL-3.0-only
"""TV ordinary selected-file byte path, not a network or Android test."""
from pathlib import Path
import argparse,re,runpy,subprocess,tempfile,sys
parser=argparse.ArgumentParser(description="Ordinary selected local file URL encoding; no Android or network.")
parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
root=parser.parse_args().root.resolve()
def grab(src, name, args=None):
    found=[]
    pat=r"(?m)^    (?:public|protected|private) static [^\n]*\b"+name+r"\(([^\n]*)\) \{"
    for m in re.finditer(pat,src):
        if args is not None and m[1]!=args: continue
        end=src.index("\n    }",m.end())+6
        found.append(src[m.start():end])
    assert len(found)==1,(name,len(found))
    return found[0]
base=(root/"app/src/main/java/com/fongmi/android/tv/utils/UrlUtil.java").read_text()
path=(root/"catvod/src/main/java/com/github/catvod/utils/Path.java").read_text()
uri_util=(root/"catvod/src/main/java/com/github/catvod/utils/UriUtil.java").read_text()
script=runpy.run_path(str(root/"scripts/media-source/tv-source.py"))
after=script["tv_local_picker_urls"](base)
assert base!=after
code=r'''
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;
import java.net.URLDecoder;
public class LocalPickerUrl {
 static class ContentResolver{static final String SCHEME_FILE="file";}
 static class TextUtils{static boolean isEmpty(String s){return s==null||s.isEmpty();}}
 static class Path {
   static File root;static File root(){return root;}
   static String rootPath(){return root.getAbsolutePath();}
   @@LOCAL@@
 }
 static class Uri {
   final String value,path;
   Uri(String value,String path){this.value=value;this.path=path;}
   static Uri fromFile(File f){return new Uri("file://"+encode(f.getAbsolutePath(),"/"),f.getAbsolutePath());}
   static Uri parse(String s){return new Uri(s,null);}
   String getScheme(){int cut=value.indexOf(':');return cut<0?null:value.substring(0,cut);}
   String getPath(){return path;}
   public String toString(){return value;}
   static String encode(String s,String allow){
     StringBuilder out=new StringBuilder();
     for(byte item:s.getBytes(StandardCharsets.UTF_8)){
       int b=Byte.toUnsignedInt(item);
       if(b>='a'&&b<='z'||b>='A'&&b<='Z'||b>='0'&&b<='9'||"_-!.~'()*".indexOf(b)>=0||allow.indexOf(b)>=0)out.append((char)b);
       else out.append(String.format("%%%02X",b));
     }
     return out.toString();
   }
 }
 static class UriUtil {
   @@URI_METHODS@@
 }
 static class Server{static Server get(){return new Server();}String getAddress(String s){return "http://127.0.0.1:12345"+s;}}
 static class UrlUtil{
   @@TOLOCAL@@
   @@CONVERT@@
 }
 static int total,pass;
 static void test(String name,boolean result){
   total++;if(result)pass++;else System.out.println("FAIL "+name);
 }
 // The published NanoHTTPD 2.3.1 decodes the ordinary HTTP path once;
 // no server, connection or entitlement is needed to check serialization.
 static File ordinaryConfigPath(String source){
   String url=UrlUtil.convert(source);String raw=url.substring("http://127.0.0.1:12345".length());
   String decoded=URLDecoder.decode(raw,StandardCharsets.UTF_8);
   return Path.local(decoded.substring("/file".length()));
 }
 static boolean same(File actual,File expected,String body)throws Exception{
   return actual.getCanonicalFile().equals(expected.getCanonicalFile())&&actual.isFile()&&Files.readString(actual.toPath()).equals(body);
 }
 public static void main(String[] args)throws Exception{
   var root=java.nio.file.Path.of(args[0]);Path.root=Files.createDirectory(root.resolve("primary")).toFile();
   var secondary=Files.createDirectory(root.resolve("removable"));
   String[] names={"plain.json","two words.m3u","台灣節目.json","literal%20.m3u","plus+sign.json","title#2.m3u","name?1.json","mixed 空白%+#.json"};
   for (int i=0;i<names.length;i++){
     for (int v=0;v<2;v++){
       String bytes="synthetic source "+i+" "+v;
       var base=v==0?Path.root.toPath():secondary;var f=Files.writeString(base.resolve(names[i]),bytes).toFile();
       String label=(v==0?"primary":"removable")+"-"+i;
       String selected=UrlUtil.toLocalUrl(Uri.fromFile(f));
       test(label+" ordinary source path",same(ordinaryConfigPath(selected),f,bytes));
       test(label+" wallpaper local file path",same(Path.local(selected),f,bytes));
     }
   }
   Uri network=Uri.parse("https://example.invalid/abc%20x");
   test("unrelated URL unchanged",UrlUtil.toLocalUrl(network).equals(network.toString())&&UrlUtil.convert(network.toString()).equals(network.toString()));
   Uri relative=Uri.parse("file://TV/sample.json");
   test("existing non-absolute spelling retained",UrlUtil.toLocalUrl(relative).equals(relative.toString()));
   System.out.println("TV_LOCAL_PICKER_SERIALIZATION "+pass+"/"+total);if(pass!=total)System.exit(1);
 }
}
'''
def run(which, source):
    with tempfile.TemporaryDirectory(prefix="tv-local-picker-serialization-") as td:
        work=Path(td)
        java=code.replace("@@URI_METHODS@@","\n".join((grab(uri_util,"uri","String url"),grab(uri_util,"scheme","String url"),grab(uri_util,"scheme","Uri uri")))).replace("@@LOCAL@@",grab(path,"local","String path")).replace("@@TOLOCAL@@",grab(source,"toLocalUrl")).replace("@@CONVERT@@",grab(source,"convert"))
        f=work/"LocalPickerUrl.java";f.write_text(java)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(f)],check=True,cwd=work)
        r=subprocess.run(["java","-cp",td,"LocalPickerUrl",td],capture_output=True,text=True,cwd=work)
        print(which+"\n"+r.stdout,end="")
        if r.stderr:print(r.stderr,file=sys.stderr)
        return r.returncode
a=run("BASELINE",base);b=run("CANDIDATE",after)
assert a==1 and b==0,(a,b)
