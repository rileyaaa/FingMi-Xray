"""Exact TV backup generation owner for local ordinary source UI tests."""
import runpy

def history_class(root, package=""):
    generator=runpy.run_path(str(root/"scripts/media-source/tv-source.py"))
    original=(root/"app/src/main/java/com/fongmi/android/tv/bean/History.java").read_text()
    generated=generator["tv_history_store_owner"](original)
    begin=generated.index("    private static final java.util.concurrent.locks.ReentrantReadWriteLock historyStore =")
    end=generated.index("    public void clearOwnedStore()",begin)
    return ("package "+package+";\n" if package else "")+"public class History {\n"+generated[begin:end]+"\n}\n"
