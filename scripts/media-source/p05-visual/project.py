"""Private build projection of the existing single self-target helper, not the app."""
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent
SCOPE="tv-p05-mpv-visual"
WHOLE="070502d4030200f7f6add02f8f051cb281542d4a"
GRID="5b4a3388d1182b728cc03d6b467640d50f6117a8"
BUILDER="7a03f8211a63cfff26ed95b9afef4d86c3e35ddc"
INFO_MODE="P05_ORDINARY_PLAYER_INFO"
EXTRA=("P05Pair.java","P05Optical.java","PublicInfoJourney.java","VisiblePlayerInfo.java")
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


def must(ok,reason):
    if not ok:raise ValueError(reason)


def pinned(raw,expected):
    return hashlib.sha1(f"blob {len(raw)}\0".encode("ascii")+raw).hexdigest()==expected


def take(path):
    must(path.is_file() and not path.is_symlink() and path.stat().st_size<=180000,"P05_SOURCE_LEAF_REFUSED")
    return path.read_bytes()


def amend(raw):
    must(pinned(raw,WHOLE),"P05_WHOLEPROOF_PIN")
    src=raw.decode("utf-8")
    substitutions=(
        ('"ENGINE_SWITCH_MPV",', '"P05_OWNED_FRAME_PAIR","P05_ORDINARY_PLAYER_INFO","ENGINE_SWITCH_MPV",'),
        ('    private void mark(String label) {', '''
    private record P05Owner(AccessibilityNodeInfo root, OwnedFullscreen surface) {}

    private static P05Optical.Region p05Owner(UiAutomation ui) {
        var root=ui.getRootInActiveWindow();
        if(!own(root))return null;
        var playback=ownedVod(ui);
        var last=ui.getRootInActiveWindow();
        if(playback==null||!root.equals(last)||root.getWindowId()!=playback.window()||
              !under(playback.layout(),root,playback.window()))return null;
        var windows=ui.getWindows();
        AccessibilityWindowInfo window=null;
        for(var w:windows)if(w.getId()==playback.window()){
            if(window!=null||!w.isActive()||!w.isFocused())return null;
            window=w;
        }
        if(window==null||!root.equals(window.getRoot()))return null;
        for(var w:windows)if(w.getId()!=window.getId()&&w.getLayer()>=window.getLayer()){
            // Never inspect the other window's contents.
            Rect other=new Rect();w.getBoundsInScreen(other);
            if(other.isEmpty()||Rect.intersects(playback.player(),other))return null;
        }
        return new P05Optical.Region(new P05Owner(root,playback),new Rect(playback.player()));
    }

    private void mark(String label) {'''.lstrip("\n")),
        ('            else if(gridPhase)done=readFrameGrid(ui);',
         '''            else if(P05Pair.MODE.equals(mode)){
                String packet=P05Optical.sample(ui,()->p05Owner(ui));
                mark(packet);
                done=packet.startsWith(P05Pair.PREFIX);
            }
            else if("P05_ORDINARY_PLAYER_INFO".equals(mode)){
                String value=PublicInfoJourney.android(ui,()->p05Owner(ui));
                mark(value);
                done=PublicInfoJourney.TOKEN.equals(value)||PublicInfoJourney.FALLBACK.equals(value);
            }
            else if(gridPhase)done=readFrameGrid(ui);'''),
        ('            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");',
         '''            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");
            if(P05Pair.MODE.equals(mode))mark(P05Pair.CAPTURE);
            if("P05_ORDINARY_PLAYER_INFO".equals(mode))mark(PublicInfoJourney.UNSEEN);''')
    )
    for a,b in substitutions:
        must(src.count(a)==1,"P05_JAVA_PROJECTION_ANCHOR")
        src=src.replace(a,b,1)
    return src.encode("utf-8")


def stage(source,dest,*,scope):
    """Run only against a new empty P05 work directory, never edit the shared files."""
    src,dest=Path(source),Path(dest)
    must(scope==SCOPE and src.is_dir() and not src.is_symlink() and not dest.exists()
         and not dest.is_symlink() and dest.parent.is_dir() and not dest.parent.is_symlink(),
         "P05_BUILD_SCOPE")
    names={p.name for p in src.iterdir()}
    # The stock builder explicitly compiles these leaves; other legacy
    # helpers in the directory are never read or copied into this build.
    must(set(HELPER_TREE)<=names and not names&set(EXTRA),"P05_BUILD_LEAF_SET")
    data={n:take(src/n) for n in HELPER_TREE}
    must(all(pinned(data[n],pin) for n,pin in HELPER_TREE.items()),"P05_BUILD_TREE_PIN")
    data["WholeProof.java"]=amend(data["WholeProof.java"])
    for n in EXTRA:data[n]=take(HERE/n)
    # Preserve the original manifest and its one self-target instrumentation.
    dest.mkdir(mode=0o700)
    for n,raw in sorted(data.items()):
        with (dest/n).open("xb") as f:f.write(raw)
    return tuple(sorted(data))


def builder_source(raw):
    must(pinned(raw,BUILDER),"P05_HELPER_BUILDER_PIN")
    text=raw.decode("utf-8")
    old='"RepeatAndroid.java","RedrawRows.java"'
    must(text.count(old)==1,"P05_STOCK_BUILDER_PROJECTION")
    return text.replace(old,old+","+",".join('"'+n+'"' for n in EXTRA),1)


def build(gate,sdk,work,*,builder,source,scope):
    """Use the existing unsigned builder/alignment/128 KiB checks in isolated stock staging."""
    work=Path(work)
    must(scope==SCOPE and work.is_dir() and not work.is_symlink(),"P05_BUILD_SCOPE")
    builder=Path(builder)
    recipe=builder_source(take(builder))
    src=work/"p05-owned-helper-source"
    stage(source,src,scope=scope)
    private={"__name__":"p05_private_media_helper","__file__":str(builder)}
    exec(compile(recipe,str(builder),"exec"),private)
    private["SOURCE"]=src
    must(private["MAX_HELPER"]==128*1024,"P05_BUILDER_SIZE_CAP")
    original_verify=private["verify_code"]
    def verify(code,generated):
        original_verify(code,generated)
        must(all(v in code for v in (b"P05_OWNED_FRAME_PAIR",b"P05_PAIR_PRIVATE;",INFO_MODE.encode("ascii"))),
             "P05_PROJECTED_DEX_UNWITNESSED")
    private["verify_code"]=verify
    return private["build"](gate,sdk,work)
