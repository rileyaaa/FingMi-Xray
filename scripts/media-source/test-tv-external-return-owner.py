"""Exact ordinary Leanback external chooser/result methods and existing shared typed parser.
No external player, URLs, headers, device, native diagnostic or network.
"""
import hashlib, re, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
V=Path("app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java")
P=Path("app/src/main/java/com/fongmi/android/tv/playback/PlaybackIntent.java")
def digest(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b,usedforsecurity=False).hexdigest()
def method(s,anchor,optional=False):
    i=s.find(anchor)
    if i<0 and optional:return ""
    assert i>=0,anchor
    j=s.index("{",i);depth=1
    while depth:
        j+=1;depth+=(s[j]=="{")-(s[j]=="}")
    return s[i:j+1]
def run(baseline, baseline_root=None):
    raw=(((baseline_root or ROOT/"exact-baseline") if baseline else ROOT)/V).read_bytes()
    if baseline:assert digest(raw)=="bcb29f5747558e3f98ce1d898fb9cb772787da17"
    s=raw.decode()
    p=(ROOT/P).read_bytes();assert digest(p)=="4b982136dbfe545aa842a409e936a098bd1b3482"
    parser=method(p.decode(),"public static void onExternalResult(")
    common=(ROOT/"app/src/main/java/com/fongmi/android/tv/playback/ExternalPlayback.java").read_bytes()
    assert digest(common)=="0103a6e055766bcd44ef672a20cbe205d90d9c29"
    out=common.decode()
    outbound=re.search(r'private static final String RETURN_RESULT = "[^"]+";',out).group()+"\n"+method(out,"public static boolean returnsResult(")+"\n"+method(out,"public static void setResult(")
    if baseline:
        fields=re.search(r"    private String externalDocumentId;",s).group()
        helper="";restore="";retire=""
    else:
        fields=re.search(r'    private static final String STATE_EXTERNAL_DOCUMENT = "[^"]+";\n    private final TvExternalResultOwner externalResult = new TvExternalResultOwner\(\);',s).group()
        restore=re.search(r"        if \(savedInstanceState != null\) externalResult.restoreDocument\([^\n]+;",method(s,"protected void initView(Bundle savedInstanceState)")).group()
        assert "externalResult.retireDelivery();" in method(s,"protected void onPlaybackBindingReplaced()") and "externalResult.retireDelivery();" in method(s,"protected void onNewIntent(Intent intent)") and "externalResult.retireDelivery();" in method(s,"protected void onDestroy()")
        retire="externalResult.retireDelivery();"
        helper=(ROOT/V.parent/"TvExternalResultOwner.java").read_text()
        a="final class TvExternalResultOwner";helper=helper[helper.index(a):].replace(a,"static final class TvExternalResultOwner",1)
    anchors=("public void onChoose()", "private boolean ownsExternalResult(", "protected void onActivityResult(", "protected void onServiceConnected()", "protected void onSaveInstanceState(", "private void queueExternalReturn(", "private void applyExternalReturn()")
    methods="\n".join(method(s,a,optional=a in anchors[4:]) for a in anchors)
    fields+="\n"+re.search(r"private boolean externalPlaybackCompleted;",s).group()
    methods+="\n"+method(s,"protected void onPlaybackEnded()")+"\n"+method(s,"public void finish()")
    # Exercise only the actual added ordinary return hook, never the existing
    # foreground network recovery implementation. It must otherwise be exact.
    actual_resume=method(s,"protected void onResume()")
    assert s.count("protected void onResume()")==1
    hook="\n        applyExternalReturn();"
    if baseline:
        preserved=actual_resume
    else:
        assert actual_resume.count(hook)==1 and actual_resume.endswith(hook+"\n    }")
        preserved=actual_resume.replace(hook,"",1)
        # The separately exercised ordinary catalog ownership check is a no-op
        # for these existing direct external-return journeys. Preserve every
        # other foreground recovery statement and its existing hash.
        closing="\n        closeIfCatalogRetired();"
        retired="\n        if (isFinishing()) return;"
        if closing in preserved:
            assert preserved.count(closing)==1 and preserved.count(retired)==1
            assert preserved.startswith("protected void onResume() {"+closing+"\n        super.onResume();"+retired)
            preserved=preserved.replace(closing,"",1).replace(retired,"",1)
            methods+="\nprotected void onResume(){ closeIfCatalogRetired(); super.onResume(); if (isFinishing()) return; applyExternalReturn(); }"
        else:
            methods+="\nprotected void onResume(){ super.onResume(); applyExternalReturn(); }"
    assert hashlib.sha256(preserved.encode()).hexdigest()=="fd95b6937e5a83aad3e60bea51f5f62fd048d23dad5886ab598945eed3874ccd"
    catalog_checks = ""
    if not baseline and "ownsDetailCatalog()" in method(s,"private boolean ownsExternalResult("):
        catalog_checks = """
    check("retired_catalog_no_new_chooser",()->{Journey j=new Journey();j.video.catalogOwned=false;j.choose();return j.video.launches==0;});
    check("retired_catalog_result_not_applied",()->{Journey j=new Journey();j.choose();j.video.catalogOwned=false;j.result(result("user",6200));App.flush();return j.player.seeks==0;});
    check("retired_catalog_queued_completion_not_applied",()->{Journey j=new Journey();j.choose();j.result(result("playback_completion",null));j.video.catalogOwned=false;App.flush();return j.service.next==0;});
    check("retired_catalog_outbound_omits_time_and_completion",()->{Journey j=new Journey();j.video.intent.putExtra("com.fongmi.android.tv.external.RETURN_RESULT",true);j.video.catalogOwned=false;j.video.onPlaybackEnded();return !j.video.resultData.extras.values.containsKey("position")&&"user".equals(j.video.resultData.extras.get("end_by"));});
"""
    code=(HERE/"external-return-owner/Harness.java.in").read_text().replace("@@PARSER@@",parser).replace("@@OUTBOUND@@",outbound).replace("@@OWNER@@",helper).replace("@@FIELDS@@",fields).replace("@@METHODS@@",methods).replace("@@RESTORE@@",restore).replace("@@RETIRE@@",retire).replace("@@CATALOG_CHECKS@@",catalog_checks)
    assert "@@" not in code
    with TemporaryDirectory(prefix="tv593-ordinary-external-return-") as scratch:
        f=Path(scratch)/"ExternalReturnOwner.java";f.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",scratch,str(f)],check=True,timeout=30)
        assert int.from_bytes((Path(scratch)/"ExternalReturnOwner.class").read_bytes()[6:8],"big")==61
        r=subprocess.run(["java","-cp",scratch,"ExternalReturnOwner"],capture_output=True,text=True,timeout=10)
        print(r.stdout,end="")
        if r.stderr:print(r.stderr);return 5
        if baseline:return 0 if r.returncode==2 and r.stdout.strip()=="TV_EXTERNAL_RETURN_OWNER 24/34 FAILURES prior_completion_retired_after_new_cancel,prior_completion_retired_after_new_seek,same_document_restored_activity,restored_activity_waits_binding,restored_completion_waits_binding,outbound_unknown_time_omitted,outbound_retired_owner_omitted,outbound_unknown_completed_duration,outbound_first_finish_owns_result,unknown_outbound_does_not_rewind_caller" else 3
        expected = "38/38" if catalog_checks else "34/34"
        return 0 if r.returncode==0 and f"TV_EXTERNAL_RETURN_OWNER {expected} FAILURES " in r.stdout else 4
if __name__=="__main__":
    assert len(sys.argv)==1 or len(sys.argv) in (2,3) and sys.argv[1]=="baseline"
    raise SystemExit(run(len(sys.argv)>1,Path(sys.argv[2]) if len(sys.argv)==3 else None))
