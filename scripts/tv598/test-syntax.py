"""Parse staged Java with the real JDK parser, without symbol/type resolution."""
from pathlib import Path
import subprocess, tempfile
ROOT=Path(__file__).resolve().parents[2]
SOURCE=r'''
import com.sun.source.util.JavacTask;
import java.nio.file.*;
import java.util.*;
import javax.tools.*;
public class ParseSources {
 public static void main(String[] args)throws Exception{
  JavaCompiler compiler=ToolProvider.getSystemJavaCompiler();
  DiagnosticCollector<JavaFileObject> diagnostics=new DiagnosticCollector<>();
  try(StandardJavaFileManager files=compiler.getStandardFileManager(diagnostics,null,null)){
   List<Path> paths;
   try(var stream=Files.walk(Path.of(args[0]))){paths=stream.filter(p->p.toString().endsWith(".java")).sorted().toList();}
   var task=(JavacTask)compiler.getTask(null,files,diagnostics,List.of("--release","21","-proc:none"),null,files.getJavaFileObjectsFromPaths(paths));
   for(var unit:task.parse()){}
   boolean failed=false;
   for(var diagnostic:diagnostics.getDiagnostics()){
    if(diagnostic.getKind()==Diagnostic.Kind.ERROR){System.out.println(diagnostic);failed=true;}
   }
   if(failed)throw new AssertionError("Java syntax failed");
   System.out.println("TV598_JAVA_SYNTAX "+paths.size()+" FILES PASS NOT_TYPECHECKED");
  }
 }
}
'''
with tempfile.TemporaryDirectory(prefix="tv598-syntax-") as d:
    d=Path(d);(d/"ParseSources.java").write_text(SOURCE)
    subprocess.run(["javac","-d",str(d),str(d/"ParseSources.java")],check=True,timeout=30)
    subprocess.run(["java","-cp",str(d),"ParseSources",str(ROOT/"tv/overrides")],check=True,timeout=30)
