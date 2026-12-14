import android.databinding.tool.processing.Scope;
import android.databinding.tool.store.LayoutFileParser;
import android.databinding.tool.store.ResourceBundle;
import android.databinding.tool.util.RelativizableFile;
import android.databinding.tool.writer.BaseLayoutModel;
import android.databinding.tool.writer.ViewBinderGenerateJavaKt;
import android.databinding.tool.writer.ViewBinderKt;
import com.android.ide.common.symbols.IdProvider;
import com.android.ide.common.symbols.ResourceDirectoryParser;
import com.android.ide.common.symbols.SymbolIo;
import com.android.ide.common.symbols.SymbolTable;
import com.android.resources.ResourceType;
import com.android.utils.StdLogger;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;

// Drive the shipped Android build tools directly on the actual Leanback resources.
// Non-final compile-time resource symbols only, not a linked product resource table.
public final class TvBindings {
    private static final String APP = "com.fongmi.android.tv";

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]).toRealPath();
        Path src = root.resolve("app/src");
        Path generated = Files.createDirectory(Path.of(args[1], "generated"));
        Path stripped = Files.createDirectories(Path.of(args[1], "processed", "layout"));
        var log = new StdLogger(StdLogger.Level.WARNING);
        var ids = IdProvider.Companion.sequential();
        var symbols = new ArrayList<SymbolTable>();
        var bundle = new ResourceBundle(APP, true);
        var names = new HashSet<String>();
        for (String layer : List.of("main", "leanback")) {
            Path res = src.resolve(layer + "/res");
            symbols.add(ResourceDirectoryParser.parseResourceSourceSetDirectory(
                    res.toFile(), ids, null, APP, true, log));
            try (var files = Files.list(res.resolve("layout"))) {
                for (Path path : files.sorted().toList()) {
                    String name = path.getFileName().toString();
                    if (!names.add(name) || !name.endsWith(".xml")) {
                        throw new IllegalStateException("Review new layout overlay: " + name);
                    }
                    var file = LayoutFileParser.parseXml(
                            RelativizableFile.fromAbsoluteFile(path.toFile(), src.toFile()),
                            stripped.resolve(name).toFile(), APP, f -> f, true, false);
                    if (file == null) throw new IllegalStateException("Layout not bound: " + name);
                    bundle.addLayoutBundle(file, true);
                }
            }
        }
        SymbolTable app = SymbolTable.merge(symbols);
        var libraries = new ArrayList<SymbolTable>();
        for (String name : List.of("androidx.media3.ui", "androidx.appcompat", "com.google.android.material")) {
            var table = SymbolIo.readFromAaptNoValues(Path.of(args[1], name + ".txt").toFile(), name);
            if (table.getSymbols().isEmpty()) throw new IllegalStateException("Empty R.txt: " + name);
            SymbolIo.exportToJava(table, generated.toFile(), false);
            libraries.add(table);
        }
        SymbolTable cat = ResourceDirectoryParser.parseResourceSourceSetDirectory(
                root.resolve("catvod/src/main/res").toFile(),
                ids, null, "com.github.catvod.crawler", true, log);
        SymbolIo.exportToJava(cat, generated.toFile(), false);
        SymbolIo.exportToJava(app, generated.toFile(), false);
        System.out.printf("TV_COMPILE_SYMBOLS %d app, %d libraries, %d CatVod%n",
                app.getSymbols().size(), libraries.stream().mapToInt(t -> t.getSymbols().size()).sum(),
                cat.getSymbols().size());
        bundle.validateAndRegisterErrors();
        Scope.assertNoError();
        var written = new HashSet<String>();
        for (var layout : bundle.getAllLayoutBundles().values()) {
            var model = new BaseLayoutModel(layout, (type, name) -> {
                ResourceType kind = ResourceType.fromClassName(type);
                if (app.containsSymbol(kind, name)) return APP;
                var owners = libraries.stream().filter(t -> t.containsSymbol(kind, name)).toList();
                if (owners.size() != 1) throw new IllegalStateException("Ambiguous or absent R: " + type + "/" + name);
                return owners.getFirst().getTablePackage();
            });
            var binding = ViewBinderKt.toViewBinder(model);
            var code = ViewBinderGenerateJavaKt.toJavaFile(binding, false);
            if (!written.add(code.typeSpec.name)) throw new IllegalStateException("Duplicate generated class");
            code.writeTo(generated);
        }
        Scope.assertNoError();
        if (written.isEmpty() || written.size() != names.size()) throw new IllegalStateException("Missing generated class");
        System.out.printf("TV_COMPILE_BINDINGS %d/%d%n", written.size(), names.size());
    }
}
