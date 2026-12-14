import com.sun.source.util.JavacTask;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.ToolProvider;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

/** Real javac syntax check of the entire generated source root before dependency resolution. */
public final class TvSourcesCheck {
    public static void main(String[] args) throws Exception {
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        DiagnosticCollector<JavaFileObject> errors = new DiagnosticCollector<>();
        try (var manager = compiler.getStandardFileManager(errors, null, StandardCharsets.UTF_8);
             var tree = Files.walk(Path.of(args[0]))) {
            var files = tree.filter(path -> path.toString().endsWith(".java")).toList();
            var units = manager.getJavaFileObjectsFromPaths(files);
            JavacTask task = (JavacTask) compiler.getTask(null, manager, errors,
                    List.of("-proc:none", "--source", "21"), null, units);
            int count = 0;
            for (var ignored : task.parse()) count++;
            for (var error : errors.getDiagnostics())
                if (error.getKind() == Diagnostic.Kind.ERROR) throw new AssertionError(error.toString());
            if (count != files.size() || count == 0) throw new AssertionError("Missing TV sources");
            System.out.println("OPEN_TV_SOURCE_PARSE " + count + " units, syntax only");
        }
    }
}
