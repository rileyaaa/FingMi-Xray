"""Compile actual normal TV external-font chooser methods with local callback doubles."""
from pathlib import Path
import hashlib,runpy,subprocess,sys,tempfile
HERE=Path(__file__).resolve().parent
def oid(p):
    data=p.read_bytes();return hashlib.sha1(f"blob {len(data)}\0".encode()+data,usedforsecurity=False).hexdigest()
def extract(text,sig):
    start=text.index(sig);assert text.count(sig)==1
    brace=text.index("{",start);depth=0
    for end in range(brace,len(text)):
        if text[end]=="{":depth+=1
        if text[end]=="}":depth-=1
        if depth==0:return text[start:end+1]
    raise AssertionError(sig)
def run(mode):
    base=HERE.parents[2]/"app/src/main/java/com/fongmi/android/tv"
    files=[base/x for x in ("ui/dialog/ExternalFontSelector.java","utils/FileChooser.java","utils/PermissionUtil.java")]
    assert tuple(oid(p) for p in files)==("01ca11409d65039e046179762253c605b80cc9b1","340e69905a4de277018a9b31af4025f4b38577d5","186d44571d48dc068c1e1759828f30dfef7ef19f")
    src,chooser,permission=[p.read_text() for p in files]
    # The actual URI extraction/persistence happens before its synchronous callback;
    # the real permission callback can legally arrive after the request returns.
    assert "isFileSource(uri) && persistReadPermission(data, uri)" in chooser
    assert "else post(fragment, () -> requestFile(PermissionX.init(fragment), requestAllFiles, callback));" in permission
    if mode=="candidate":src=runpy.run_path(str(HERE.parent/"tv-source.py"))["tv_external_font_picker_owner"](src)
    fields=src[src.index("    private static final String[] MIME_TYPES"):src.index("    static ExternalFontSelector forSubtitles")]
    constructor=extract(src,"private ExternalFontSelector(Fragment fragment, Listener listener, boolean subtitles) {").replace("ExternalFontSelector(","Selector(",1)
    methods=["void bind(ChipGroup group, @Nullable ExternalFont.Item selected) {","void release() {","private void onImport(View view) {","private void openFont(Uri uri) {","private void postResult(int generation, Runnable callback) {"]
    if mode=="candidate":methods+=["private void onPickerResult(androidx.activity.result.ActivityResult result) {","private boolean ownsPicker(int generation, ChipGroup owner) {"]
    code=(HERE/"Harness.java.in").read_text().replace("@@FIELDS@@",fields).replace("@@CONSTRUCTOR@@",constructor)        .replace("@@METHODS@@","\n".join(extract(src,x) for x in methods))        .replace("@@GETURI@@","\n".join(extract(chooser,x) for x in ("public static void getUri(ActivityResult result, Consumer<Uri> callback) {","public static void getUri(@Nullable Intent data, Consumer<Uri> callback) {")))
    code=code.replace("@Nullable ","").replace("androidx.activity.result.ActivityResult","ActivityResult").replace("android.content.ActivityNotFoundException","ActivityNotFoundException")
    assert "@@" not in code
    with tempfile.TemporaryDirectory() as temp:
        p=Path(temp)/"FontOwnerCase.java";p.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",temp,str(p)],check=True)
        r=subprocess.run(["java","-cp",temp,"FontOwnerCase"],capture_output=True,text=True)
        print(r.stdout,end="")
        if mode=="baseline":return 0 if r.returncode==2 and "EXTERNAL_FONT_PICKER_OWNER 5/13 FAILURES " in r.stdout else 4
        return 0 if r.returncode==0 and "EXTERNAL_FONT_PICKER_OWNER 13/13 FAILURES " in r.stdout else 5
if __name__=="__main__":
    mode=sys.argv[1] if len(sys.argv)>1 else "candidate"
    assert mode in ("baseline","candidate")
    raise SystemExit(run(mode))
