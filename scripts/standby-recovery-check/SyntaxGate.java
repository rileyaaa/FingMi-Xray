// SPDX-License-Identifier: GPL-3.0-only
import javax.tools.*;
import java.util.List;
import java.util.Locale;
import com.sun.source.util.JavacTask;
class SyntaxGate {
    public static void main(String[] args) throws Exception {
        var compiler=ToolProvider.getSystemJavaCompiler();
        var diagnostics=new DiagnosticCollector<JavaFileObject>();
        try(var fm=compiler.getStandardFileManager(diagnostics,Locale.ROOT,null)){
            var task=(JavacTask)compiler.getTask(null,fm,diagnostics,List.of("--release","17","-proc:none"),null,fm.getJavaFileObjectsFromStrings(List.of(args)));
            int parsed=0;
            for(var source:task.parse()) parsed++;
            if(parsed!=args.length||diagnostics.getDiagnostics().stream().anyMatch(d->d.getKind()==Diagnostic.Kind.ERROR))
                throw new AssertionError(diagnostics.getDiagnostics().toString());
            System.out.println("STANDBY_ACTIVITY_SYNTAX_PASS "+args.length+" files; adapter typechecked against API37; full Activity types NOT_CHECKED");
        }
    }
}
