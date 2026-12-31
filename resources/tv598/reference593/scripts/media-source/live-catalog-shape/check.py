#!/usr/bin/env python3
"""Ordinary direct catalog parsing/publication with exact TV generation and locked
Gson. Real localhost HTTP; Android DTO boundaries and load/save callback are doubles.
No stream requests, plugins, native components, protected routes or device tests.
"""
from pathlib import Path
from hashlib import sha256
import ast, runpy, subprocess, tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
MAIN=ROOT/"app/src/main/java/com/fongmi/android/tv"

def method(src, sig, optional=False):
    if sig not in src:
        if optional:return ""
        raise AssertionError(sig)
    start=src.index(sig);pos=src.index("{",start)+1;depth=1
    quote=None
    while depth:
        ch=src[pos]
        if quote:
            if ch=="\\":pos+=1
            elif ch==quote:quote=None
        elif src.startswith("//",pos):
            pos=src.index("\n",pos);continue
        elif src.startswith("/*",pos):
            pos=src.index("*/",pos)+2;continue
        elif ch in ('"',"'"):quote=ch
        else:depth+=(ch=="{")-(ch=="}")
        pos+=1
    return src[start:pos]

def emit(rel):
    generator=ROOT/"scripts/media-source/tv-source.py"
    g=runpy.run_path(str(generator))
    stage=next(n for n in ast.parse(generator.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=="stage")
    changed=next(n.value for n in stage.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="changed" for t in n.targets))
    key=f"app / {rel!r}"
    transforms=[v for k,v in zip(changed.keys,changed.values) if ast.unparse(k)==key]
    assert len(transforms)==1
    return eval(ast.unparse(transforms[0]),g)((MAIN/rel).read_text())

def main():
    parser=emit("api/parser/LiveParser.java")
    config=emit("api/config/LiveConfig.java")
    group=(MAIN/"bean/Group.java").read_text()
    json=(ROOT/"catvod/src/main/java/com/github/catvod/utils/Json.java").read_text()
    flags="\n".join(l for l in parser.splitlines() if l.startswith("    private static final Pattern "))
    parse_methods="\n".join(method(parser,n) for n in (
        "private static String extract(", "private static String attributeName(", "private static int skipSpaces(",
        "private static boolean endsQuotedValue(", "private static String extractName(", "private static Catchup parseCatchup(",
        "private static void requireActive(", "private static Live pendingRows(", "public static void text(",
        "private static void json(", "private static void apply(", "private static void m3u(", "private static Channel m3uStation(",
        "private static void txt(")) + "\n" + "\n".join(method(parser,n, optional=True) for n in
        ("private static boolean plainHttpLine(", "private static boolean plainHttpTxt(", "private static String[] plainHttpAlternatives("))
    json_methods="\n".join(method(json,n) for n in ("public static JsonElement parse(","public static boolean isObj(",
        "public static boolean isArray(","public static String safeString(","public static List<JsonElement> safeListElement(",
        "public static List<String> safeListString("))
    group_methods="\n".join(method(group,n) for n in ("public static List<Group> arrayFrom(","public List<Channel> getChannel(",
        "public String getName(","public boolean isEmpty(","public Channel find("))
    config_methods="\n".join(method(config,n, optional=n in (
        "private static String withoutCatalogBom(", "private static boolean isHtmlCatalogResponse(", "private static boolean htmlTag(",
        "private static boolean isExplicitEmptyCatalog(")) for n in (
        "private Live parseText(", "private Live checkJson(", "private static boolean isInlineCatalog(", "private static boolean emptyOption(",
        "private Live publishInlineCatalog(", "private boolean newerCatalogPublished(", "private static String withoutCatalogBom(",
        "private static boolean isHtmlCatalogResponse(", "private static boolean htmlTag(", "private static boolean isExplicitEmptyCatalog("))
    begin=config.index("        String json = ")
    end=config.index("        return parseText(config, content, request);",begin)+len("        return parseText(config, content, request);")
    read_body=config[begin:end]
    model=(HERE/"CatalogShape.java.in").read_text()
    for key,value in (("/*JSON*/",json_methods),("/*GROUP*/",group_methods),("/*PARSER*/",flags+"\n"+parse_methods),
                      ("/*CONFIG*/",config_methods),("/*READ*/",read_body)):
        assert model.count(key)==1
        model=model.replace(key,value)
    gson=ROOT/"m2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar"
    assert gson.stat().st_size==316396 and sha256(gson.read_bytes()).hexdigest()=="96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d"
    with tempfile.TemporaryDirectory(prefix="593-catalog-shape-") as work:
        source=Path(work)/"CatalogShape.java";source.write_text(model)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver","-cp",str(gson),"-d",work,str(source)],check=True,timeout=20)
        subprocess.run(["java","--add-modules","jdk.httpserver","-cp",work+":"+str(gson),"CatalogShape"],check=True,timeout=20)
if __name__=="__main__":main()
