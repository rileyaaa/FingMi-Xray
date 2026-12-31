"""Exact common TranslationServiceAdapter, transformed only by the TV generator, using synthetic UI and provider options."""
import hashlib,runpy,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PATH=Path("app/src/main/java/com/fongmi/android/tv/ui/adapter/TranslationServiceAdapter.java")
def run(baseline):
  raw=(ROOT/PATH).read_bytes()
  assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw,usedforsecurity=False).hexdigest()=="ecb5c4c4d1dc5ef75dd2b6dfa4ee291a49d7067c"
  s=raw.decode()
  if not baseline:
    g=runpy.run_path(str(HERE/"tv-source.py"))
    s=g["tv_translation_row_owner"](s)
    assert s!=raw.decode()
    assert (ROOT/PATH).read_bytes()==raw
  anchor="public final class TranslationServiceAdapter"
  product=s[s.index(anchor):].replace(anchor,"static final class TranslationServiceAdapter",1)
  # Java's normal imported subtitle enum is nested in this single-file fixture.
  product=product.replace("TranslationServiceAdapter<Service> subtitles", "TranslationServiceAdapter<SubtitleTranslationSetting.Service> subtitles").replace("Consumer<Service> open", "Consumer<SubtitleTranslationSetting.Service> open").replace("new TranslationServiceAdapter<>(Service.class,", "new TranslationServiceAdapter<>(SubtitleTranslationSetting.Service.class,")
  code=(HERE/"preference-lifetime/TranslationRow.java.in").read_text().replace("@@ADAPTER@@",product)
  assert "@@" not in code
  with TemporaryDirectory(prefix="tv593-translation-row-") as scratch:
    p=Path(scratch)/"TranslationRow.java";p.write_text(code)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",scratch,str(p)],check=True,timeout=30)
    assert int.from_bytes((Path(scratch)/"TranslationRow.class").read_bytes()[6:8],"big")==61
    r=subprocess.run(["java","-cp",scratch,"TranslationRow"],capture_output=True,text=True,timeout=10)
    print(r.stdout,end="")
    if r.stderr:print(r.stderr);return 5
    if baseline:return 0 if r.returncode==2 and r.stdout.strip()=="TV_TRANSLATION_ROW_OWNER 7/18 FAILURES old_queued_click_rebind,old_queued_hold_rebind,old_direct_listener_after_rebind,removed_service_hold,removed_service_click,status_payload_correct_service,moved_wrong_row_refused,recycle_retires_old_listener,detach_cancels_pending,hidden_disabled_row,foreign_adapter_refused" else 3
    return 0 if r.returncode==0 and "TV_TRANSLATION_ROW_OWNER 18/18 FAILURES " in r.stdout else 4
if __name__=="__main__":
  assert len(sys.argv)==1 or sys.argv==[sys.argv[0],"baseline"]
  raise SystemExit(run(len(sys.argv)==2))
