import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.ToolProvider;
import com.sun.source.tree.BlockTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.tree.IfTree;
import com.sun.source.tree.LambdaExpressionTree;
import com.sun.source.tree.MethodInvocationTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.tree.ReturnTree;
import com.sun.source.tree.Tree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.TreeScanner;

/** Java parser, not complete host compilation: verify actual consumer wiring with no Android/media test stubs. */
public class Fingmi593StrmWiring {
    private static final String main="app/src/main/java/com/fongmi/android/tv/";
    private static final String tv="app/src/leanback/java/";
    private static int assertions;
    private static void check(boolean value,String note) {
        if (!value) throw new AssertionError(note);
        assertions++;
    }
    private static List<String> calls(Tree body) {
        var names=new ArrayList<String>();
        new TreeScanner<Void,Void>() {
            @Override public Void visitMethodInvocation(MethodInvocationTree node,Void unused) {
                names.add(node.getMethodSelect().toString());
                return super.visitMethodInvocation(node,unused);
            }
        }.scan(body,null);
        return names;
    }
    private static String code(Tree tree) { return tree.toString().replaceAll("\\s+",""); }

    public static void main(String[] args) throws Exception {
        List<Path> paths=List.of(main+"api/LiveApi.java",main+"player/extractor/Strm.java",main+"model/LiveViewModel.java",
                main+"bean/Result.java",main+"ui/activity/PlaybackActivity.java",
                tv+"com/fongmi/android/tv/ui/activity/LiveActivity.java",tv+"com/fingmi593/tv/TvPlaybackPipe.java",
                tv+"com/fingmi593/tv/ProtectedStrmLoader.java").stream().map(Path::of).toList();
        var compiler=ToolProvider.getSystemJavaCompiler();
        var diagnostics=new DiagnosticCollector<javax.tools.JavaFileObject>();
        var methods=new HashMap<String,List<MethodTree>>();
        try(var files=compiler.getStandardFileManager(diagnostics, Locale.ROOT,null)) {
            var task=(JavacTask)compiler.getTask(null,files,diagnostics,List.of("-proc:none"),null,files.getJavaFileObjectsFromPaths(paths));
            for(CompilationUnitTree src : task.parse()) {
                String file=Path.of(src.getSourceFile().toUri()).getFileName().toString();
                new TreeScanner<Void,Void>() {
                    @Override public Void visitMethod(MethodTree node,Void unused) {
                        methods.computeIfAbsent(file+":"+node.getName(),key -> new ArrayList<>()).add(node);
                        return super.visitMethod(node,unused);
                    }
                }.scan(src,null);
            }
        }
        check(diagnostics.getDiagnostics().stream().noneMatch(d -> d.getKind()==Diagnostic.Kind.ERROR),
                "actual host source has valid Java syntax, no synthetic Media3 definitions");
        MethodTree api=methods.get("LiveApi.java:resolveUrl").get(0);
        var body=api.getBody().getStatements();
        check(body.size()==3 && body.get(2) instanceof ReturnTree,"resolver enters scope before any extractor statements");
        var call=(MethodInvocationTree)((ReturnTree)body.get(2)).getExpression();
        check(call.getMethodSelect().toString().equals("LiveSourceAdmission.resolve") && call.getArguments().size()==4,
                "actual LiveApi returns the owned admission decision");
        var ordinary=(LambdaExpressionTree)call.getArguments().get(2);
        var held=(LambdaExpressionTree)call.getArguments().get(3);
        check(calls(body.get(0)).equals(List.of("item.result")) && calls(body.get(1)).contains("Strm.isRemotePointer"),
                "only locator construction and real classifier precede the gate");
        check(calls(ordinary).contains("Source.get().fetch") && calls(ordinary).contains("Source.get().stop"),
                "original work belongs only to unheld callback branch");
        check(calls(held).contains("result.setHeldRemoteStrm") && calls(held).stream().noneMatch(n -> n.contains("Source.get")),
                "held callback only marks result; cannot invoke inherited Source");
        var actualStrm=methods.get("Strm.java:isRemotePointer").get(0);
        check(calls(actualStrm).contains("LiveSourceAdmission.isRemoteStrm") &&
              calls(methods.get("Strm.java:match").get(0)).contains("isRemotePointer"),
                "production extractor and admission classify with same Android URI");
        var tvFactory=methods.get("LiveViewModel.java:createPlaybackController").stream().filter(m -> m.getParameters().size()==3)
                .findFirst().orElseThrow();
        var routed=code(tvFactory);
        check(routed.contains("pending=request;ticket=admission.apply(request);LiveViewModel.this.getUrl(request,ticket);"),
                "capture the screen's actual route before enqueue");
        check(routed.contains("returnpending==request&&ticket!=null&&ticket.isCurrent();") &&
                routed.contains("pending=null;ticket=null;retireSource.run();LiveViewModel.this.cancelUrl();"),
                "current request and owner required; cancellation retires both");
        var start=methods.get("LiveActivity.java:startPlayback").get(0).getBody().getStatements();
        check(code(start.get(0)).contains("result.getHeldRemoteStrm()") && start.get(1) instanceof IfTree,
                "held pointer identified before mutating playback keys");
        var stop=(BlockTree)((IfTree)start.get(1)).getThenStatement();
        check(stop.getStatements().get(stop.getStatements().size()-1).getKind()==Tree.Kind.RETURN &&
                calls(stop).contains("startHeldLivePointer") && !calls(stop).contains("startPlayer"),
                "held request cannot fall through to ordinary start");
        var scope=methods.get("TvPlaybackPipe.java:resolveHeldPointer").get(0);
        check(code(scope).contains("bound.media!=readyCalls") && code(scope).contains("pointerGeneration!=generation")
                && calls(scope).contains("ProtectedStrmLoader.start"),"exact installed factory and current generation required");
        var binding=methods.get("LiveActivity.java:onPlaybackBindingReplaced").get(0);
        check(calls(binding).contains("retireLiveSource") && calls(binding).contains("fingmiPipe.stop"),
                "actual playback binding replacement retires held traffic");
        check(calls(methods.get("LiveActivity.java:captureLiveSource").get(0)).contains("retireLiveSource")
                && calls(methods.get("LiveActivity.java:startHeldLivePointer").get(0)).contains("fingmiPipe.discardIfInstalledFactory"),
                "replacement discards pending pointer and late-ready exact same factory");
        System.out.println("PASS_593_STRM_WIRING_AST "+assertions+" ACTUAL CONSUMER SOURCE, NOT HOST COMPILE");
    }
}
