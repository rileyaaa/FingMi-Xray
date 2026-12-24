"""Ordinary synthetic ContentResolver import and cache-clear Java regression.

Uses the actual generated FileChooser/FileUtil, Path.writeAtomically and
Download's exact synchronized retain/clear functions. Standard filesystem
rename stands in for Android Os.rename. No real provider URI/user files.
"""
from pathlib import Path
import argparse, shutil, subprocess, tempfile

D=Path(__file__).resolve().parent

def method(src, signature):
    i=src.index(signature); opening=src.index("{",i); level=0
    for j in range(opening,len(src)):
        if src[j]=="{":level+=1
        elif src[j]=="}":
            level-=1
            if level==0:return src[i:j+1]
    raise AssertionError(signature)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path);p.add_argument("generated",type=Path)
    p.add_argument("--expect-baseline-defect",action="store_true")
    a=p.parse_args()
    path=(a.root/"catvod/src/main/java/com/github/catvod/utils/Path.java").read_text()
    download=(a.root/"catvod/src/main/java/com/github/catvod/net/Download.java").read_text()
    chooser=(a.generated/"com/fongmi/android/tv/utils/FileChooser.java").read_text()
    cache=(a.generated/"com/fongmi/android/tv/utils/FileUtil.java").read_text()
    plan={
        "ATOMIC":method(path,"public static void writeAtomically(File file, InputStream is)"),
        "DOWNLOAD":"\n".join(method(download,x) for x in ("public static synchronized Closeable retain(","public static synchronized void clearCache(")),
        "CACHE":"\n".join(method(cache,x) for x in ("public static void clearCache(","public static void getCacheSize("))}
    methods=["public static File getCacheDir(","private static void resolveFileUri(Uri uri, BooleanSupplier"]
    methods+=["private static Uri resolveFileUri(Uri uri)","private static File getCacheFile(","private static Uri materialize("] if a.expect_baseline_defect else ["private static void tvImportFailure("]
    plan["CHOOSER"]="\n".join(method(chooser,x) for x in methods)
    source=(D/"Harness.java.in").read_text()
    for k,v in plan.items():
        needle="@@"+k+"@@";assert source.count(needle)==1
        source=source.replace(needle,v)
    assert "@@" not in source
    # Baseline and candidate use the same actual new helper jar on the host;
    # the original tree cannot call it. No substitute product source.
    m=D.parent.parent.parent/"app/src/leanback/java/com/fingmi593/tv/TvImportedFile.java"
    old="slow_retired_copy_cannot_replace_new,cancelled_reimport_keeps_saved_bytes,new_version_does_not_mutate_previous_config,cache_clear_preserves_legacy_and_new_sources,cache_meter_excludes_legacy_selected_files,rejected_staging_never_publishes"
    with tempfile.TemporaryDirectory(prefix="tv-file-owner-") as d:
        d=Path(d);(d/"Imports.java").write_text(source)
        javac=shutil.which("javac")
        compiler=[javac] if javac else ["java","-m","jdk.compiler/com.sun.tools.javac.Main"]
        subprocess.run(compiler+["-source","17","-target","17","-Xlint:-options","-d",str(d),str(d/"Imports.java"),str(m)],check=True)
        subprocess.run(["java","-cp",str(d),"Imports",old if a.expect_baseline_defect else ""],check=True)
if __name__=="__main__":main()
