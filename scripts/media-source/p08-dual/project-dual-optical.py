"""Private optical-only staged extension for the existing synthetic TV helper."""
import hashlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
HELPER_TREE={
    "A04VodFixture.java":"3f24367456b7d7705493a42895c60b99bb228016",
    "AndroidManifest.xml":"ddf7645424238da73e77062bbd67a8f6f11121c3",
    "Av1Advertised.java":"d72308003b12d9630e0255b44e9e535c48e11047",
    "BgClock.java":"3d41a1eacec86a95986e2c3da902b7a1809b4454",
    "ChipStrip.java":"2cb9053bdf20e470b90280e36463e97096b1b85c",
    "CommentTint.java":"2c8c71c00cfa67e9b904d3b66ac2f31ad7c31996",
    "CuePixels.java":"3f6f11bade9ccbd20a9937ede897a4ae3fe578d2",
    "EngineRemote.java":"c3e0ba04955b2a49d34fc020a19dfe83456e9ee1",
    "ForegroundWindow.java":"6214972cab7f65bd8c0637a1aa2478ae7841249e",
    "FrameGrid.java":"5b4a3388d1182b728cc03d6b467640d50f6117a8",
    "GridDiagnostic.java":"b22ded5e08a03c22b4bf8badcbeaa7c3f75e8eb7",
    "GuideRows.java":"b10783f8244ddafbc3c42bf6982829549e9c7545",
    "LiveLineFacts.java":"1250b2d7c3bc7769363996a3750629c12d1a5a31",
    "LiveLineNav.java":"a047eaf058b3cce94ac9f4db1de7c6a3419f652e",
    "ManualV10Mode.java":"665cdaf3573a1c503b4010388c5351dfb707d51d",
    "MpvDecoderPanel.java":"8e15c62b3dec165b10582ba1956fde34f42e1306",
    "NumericRemote.java":"91a76625a778340c6a6a352102dcb70e0fd6c6c3",
    "OffsetUi.java":"b608722250ef87fce7e299c5cf2c40b9e7a8aa5a",
    "PagerSurface.java":"84abfa0964af8b0b127157290ea7f0962828ab37",
    "RedrawRows.java":"1c54bd4ff9e05f7f3793682099ed8b9ba1752125",
    "RepeatAction.java":"c60c1a60b13e114d862c554ca930e223594e491b",
    "RepeatAndroid.java":"9c5722636fafbacaad47edaed71f1742948b00c3",
    "ReplayGuide.java":"588661f54c736bea899e16e75e91e448f8873b61",
    "SkipControlAction.java":"9b156df18394b679a4622e37e9c82e857d26eec1",
    "SkipControlsRead.java":"978167d6b2cd8f441b58bde4dbad84304ebb3cd1",
    "SkipRemoteAndroid.java":"efe8788a5a8166aea659e14013fb2863331da0d1",
    "StorageHint.java":"36596e3bc30cdcc1db6d4eabe7743d0b9591de19",
    "VisiblePalette.java":"f78bbccf6ec0bdbe8271f4669c45ad93ed981923",
    "WholeProof.java":"070502d4030200f7f6add02f8f051cb281542d4a",
}
EXTRA=("DualPicture.java","DualGlyphSeparation.java","DualFrameProof.java","DualOptical.java","DualModes.java","DualTabs.java","DualFocus.java","DualNavigator.java","DualAndroidRemote.java")
WHOLE="070502d4030200f7f6add02f8f051cb281542d4a"
FIRST="P08_DUAL_FRAME_PRIMARY"
BOTH="P08_DUAL_FRAME_BOTH"
DEFAULT="P08_DUAL_READ_DEFAULT"
SELECT="P08_DUAL_SELECT_TRACK"
OFF="P08_DUAL_SECONDARY_OFF"
PACKAGE="package org.fingmi593.wholeproof;\n"
STOCK_SCOPE="tv-dual-subtitles"

def need(ok,label):
    if not ok:raise ValueError(label)
def sha(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def pin(path,expected):
    x=Path(path)
    need(x.is_file() and not x.is_symlink() and 0<x.stat().st_size<=180_000,"DUAL_PIN_LEAF")
    raw=x.read_bytes();need(sha(raw)==expected,"DUAL_PIN_CHANGED");return raw
def amend(raw):
    need(sha(raw)==WHOLE,"DUAL_WHOLE_CHANGED")
    source=raw.decode("utf-8")
    repl=(
        ('"ENGINE_SWITCH_MPV",',f'"{FIRST}","{BOTH}","{DEFAULT}","{SELECT}","{OFF}","ENGINE_SWITCH_MPV",'),
        ('    private void mark(String label) {','''
    private record DualOwned(AccessibilityNodeInfo root, OwnedFullscreen fullscreen) {}

    private static DualFrameProof.Anchor dualOwned(UiAutomation ui) {
        var active=ui.getRootInActiveWindow();
        var owned=ownedVod(ui);
        if(owned==null||active==null||!own(active)||active.getWindowId()!=owned.window()
            ||!active.equals(ui.getRootInActiveWindow()))return null;
        var r=owned.player();
        return new DualFrameProof.Anchor(new DualOwned(active,owned),r.left,r.top,r.right,r.bottom);
    }

    private void mark(String label) {'''),
        ('            if(closing)done=closeTrack(ui);',f'''            if("{FIRST}".equals(mode)||"{BOTH}".equals(mode)) {{
                var cues=DualOptical.sample(ui,()->dualOwned(ui),
                          "{BOTH}".equals(mode)?DualPicture.Result.BOTH:DualPicture.Result.LOWER_ONLY);
                if(cues.error()!=null)mark("P08_DUAL_OPTICAL_"+cues.error().name()+"_UNWITNESSED");
                else {{
                    String sealed=cues.wire();
                    if(!sealed.isEmpty()){{mark(sealed);done=true;}}
                }}
            }}
            else if("{DEFAULT}".equals(mode)||"{SELECT}".equals(mode)||"{OFF}".equals(mode)) {{
                var action="{DEFAULT}".equals(mode)?DualNavigator.Action.READ_DEFAULT:
                           "{SELECT}".equals(mode)?DualNavigator.Action.SELECT_SECOND:DualNavigator.Action.TURN_OFF;
                var verified=DualAndroidRemote.run(ui,action);
                done=switch(action) {{
                    case READ_DEFAULT -> verified==DualNavigator.State.DEFAULT_WITNESSED;
                    case SELECT_SECOND -> verified==DualNavigator.State.SECOND_WITNESSED;
                    case TURN_OFF -> verified==DualNavigator.State.OFF_WITNESSED;
                }};
                mark("P08_DUAL_REMOTE_"+verified.name());
            }}
            else if(closing)done=closeTrack(ui);'''),
    )
    for old,new in repl:
        need(source.count(old)==1,"DUAL_PROJECTION_CONTEXT")
        source=source.replace(old,new,1)
    return source.encode()
def leaf(src,name):
    p=src/name
    need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<17_000,"DUAL_EXTRA_CHANGED")
    text=p.read_text(encoding="utf-8")
    if name=="DualPicture.java":
        marker="    // Standalone host gate."
        need(text.count(marker)==1,"DUAL_HOST_STRIP")
        text=text.split(marker)[0]+"}\n"
        text=text.replace("import java.io.BufferedInputStream;\nimport java.io.IOException;\n","")
    elif name=="DualGlyphSeparation.java":
        marker="    public static void main("
        need(text.count(marker)==1,"DUAL_HOST_STRIP")
        text=text.split(marker)[0]+"}\n"
        text=text.replace("import java.util.Arrays;\n","")
    if not text.startswith(PACKAGE):text=PACKAGE+text
    need("public static void main(" not in text and "FileOutputStream" not in text,"DUAL_HOST_ENTRY")
    return text.encode()
def stage(source,dest,scope,*,extras=HERE):
    source,dest,extras=map(Path,(source,dest,extras))
    need(scope==STOCK_SCOPE and source.is_dir() and not source.is_symlink() and
         dest.parent.is_dir() and not dest.parent.is_symlink() and not dest.exists() and
         not dest.is_symlink() and extras.is_dir() and not extras.is_symlink(),"DUAL_SCOPE_NOT_RUN")
    old={name:pin(source/name,pinval) for name,pinval in HELPER_TREE.items()}
    ext={name:leaf(extras,name) for name in EXTRA}
    need(set(old).isdisjoint(ext),"DUAL_HELPER_DUPLICATED")
    old["WholeProof.java"]=amend(old["WholeProof.java"])
    dest.mkdir(mode=0o700)
    for name,data in sorted((old|ext).items()):
        with (dest/name).open("xb") as f:f.write(data)
    return tuple(sorted(set(old)|set(ext)))

BUILDER="7a03f8211a63cfff26ed95b9afef4d86c3e35ddc"
STOCK_END='"RepeatAndroid.java","RedrawRows.java"'
DEX_MARKS=(b"P08_DUAL_FRAME_PRIMARY",b"P08_DUAL_FRAME_BOTH",b"P08_DUAL_SELECT_TRACK",
           b"P08_DUAL_SECONDARY_OFF",b"DUAL_SYNTHETIC_PAIR;")

def build_recipe(raw):
    need(sha(raw)==BUILDER,"DUAL_UNSIGNED_BUILDER_PIN")
    text=raw.decode("utf-8")
    need(text.count(STOCK_END)==1,"DUAL_BUILDER_SCOPE")
    return text.replace(STOCK_END,STOCK_END+","+",".join('"'+n+'"' for n in EXTRA),1)

def build(gate,sdk,work,*,builder,source,scope):
    work,builder=Path(work),Path(builder)
    need(scope==STOCK_SCOPE and work.is_dir() and not work.is_symlink(),"DUAL_UNSIGNED_BUILD_SCOPE")
    recipe=build_recipe(pin(builder,BUILDER))
    override=work/"dual-owned-synthetic-helper"
    stage(source,override,scope)
    runtime={"__name__":"dual_private_unsigned_builder","__file__":str(builder)}
    exec(compile(recipe,str(builder),"exec"),runtime)
    runtime["SOURCE"]=override
    need(runtime["MAX_HELPER"]==128*1024,"DUAL_EXISTING_HELPER_SIZE_CAP")
    before_verify=runtime["verify_code"]
    def verified_dex(code,generated):
        before_verify(code,generated)
        need(all(mark in code for mark in DEX_MARKS),"DUAL_MISSING_EXACT_PROJECTED_DEX")
    runtime["verify_code"]=verified_dex
    return runtime["build"](gate,sdk,work)
