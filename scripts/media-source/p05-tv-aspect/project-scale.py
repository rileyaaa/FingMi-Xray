"""Pure source projection for a standard scoped TV helper (no packaging/signing)."""
import argparse, hashlib
from pathlib import Path

BASE = {"A04VodFixture.java":"3f24367456b7d7705493a42895c60b99bb228016","AndroidManifest.xml":"ddf7645424238da73e77062bbd67a8f6f11121c3","Av1Advertised.java":"d72308003b12d9630e0255b44e9e535c48e11047","BgClock.java":"3d41a1eacec86a95986e2c3da902b7a1809b4454","ChipStrip.java":"2cb9053bdf20e470b90280e36463e97096b1b85c","CommentTint.java":"2c8c71c00cfa67e9b904d3b66ac2f31ad7c31996","CuePixels.java":"3f6f11bade9ccbd20a9937ede897a4ae3fe578d2","EngineRemote.java":"c3e0ba04955b2a49d34fc020a19dfe83456e9ee1","ForegroundWindow.java":"6214972cab7f65bd8c0637a1aa2478ae7841249e","FrameGrid.java":"5b4a3388d1182b728cc03d6b467640d50f6117a8","GridDiagnostic.java":"b22ded5e08a03c22b4bf8badcbeaa7c3f75e8eb7","GuideRows.java":"b10783f8244ddafbc3c42bf6982829549e9c7545","LiveLineFacts.java":"1250b2d7c3bc7769363996a3750629c12d1a5a31","LiveLineNav.java":"a047eaf058b3cce94ac9f4db1de7c6a3419f652e","ManualV10Mode.java":"665cdaf3573a1c503b4010388c5351dfb707d51d","MpvDecoderPanel.java":"8e15c62b3dec165b10582ba1956fde34f42e1306","NumericRemote.java":"91a76625a778340c6a6a352102dcb70e0fd6c6c3","OffsetUi.java":"b608722250ef87fce7e299c5cf2c40b9e7a8aa5a","PagerSurface.java":"84abfa0964af8b0b127157290ea7f0962828ab37","RedrawRows.java":"1c54bd4ff9e05f7f3793682099ed8b9ba1752125","RepeatAction.java":"c60c1a60b13e114d862c554ca930e223594e491b","RepeatAndroid.java":"9c5722636fafbacaad47edaed71f1742948b00c3","ReplayGuide.java":"588661f54c736bea899e16e75e91e448f8873b61","SkipControlAction.java":"9b156df18394b679a4622e37e9c82e857d26eec1","SkipControlsRead.java":"978167d6b2cd8f441b58bde4dbad84304ebb3cd1","SkipRemoteAndroid.java":"efe8788a5a8166aea659e14013fb2863331da0d1","StorageHint.java":"36596e3bc30cdcc1db6d4eabe7743d0b9591de19","VisiblePalette.java":"f78bbccf6ec0bdbe8271f4669c45ad93ed981923","WholeProof.java":"75c349b61671e24aba6992d76bf086bda12d12dc"}
SOURCES=("ScaleDpad.java","ScalePixels.java","ScaleReader.java","ScaleActor.java","ScaleWhole.java")
CASES=("PV_MODE_FULL","PV_COLD_VIEW","PV_COLD_READ_ORIGINAL","PV_COLD_SET_FILL","PV_COLD_READ_FILL")
STOCK_WHOLE_BYTES=99_600

def get(path,*,exact_size=None):
    # Only the pinned shared WholeProof leaf has grown; other files retain the old limit.
    if not path.is_file() or path.is_symlink():
        raise ValueError("P05_PROJECTION_SCOPE")
    size=path.stat().st_size
    if (size!=exact_size if exact_size is not None else size>96000):
        raise ValueError("P05_PROJECTION_SCOPE")
    raw=path.read_bytes()
    if len(raw)!=size:
        raise ValueError("P05_PROJECTION_SCOPE")
    return raw

def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()

def cook(source,dest):
    if dest.exists() or not source.is_dir() or source.is_symlink():raise ValueError("P05_PROJECTION_WORK")
    files={n:get(source/n,exact_size=STOCK_WHOLE_BYTES if n=="WholeProof.java" else None) for n in BASE}
    if any(git_blob(files[n])!=BASE[n] for n in BASE):
        raise ValueError("P05_PROJECTION_PIN")
    whole=files["WholeProof.java"].decode()
    rep=(
        ('"ENGINE_SWITCH_MPV",',','.join(map(lambda x:'"'+x+'"',CASES))+',"ENGINE_SWITCH_MPV",'),
        ('            else if(gridPhase)done=readFrameGrid(ui);',
         '''            else if(ScaleWhole.MODE.equals(mode)){
                String reply=ScaleWhole.android(ui);
                mark(reply);
                done=reply.startsWith(ScaleWhole.PREFIX);
            }
            else if(ScaleWhole.COLD.contains(mode)){
                String reply=ScaleWhole.cold(ui,mode);
                mark(reply);
                done=reply.startsWith(ScaleWhole.COLD_PREFIX);
            }
            else if(gridPhase)done=readFrameGrid(ui);'''),
        ('            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");',
         '''            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");
            if(ScaleWhole.MODE.equals(mode))mark(ScaleWhole.REJECTED);
            if(ScaleWhole.COLD.contains(mode))mark(ScaleWhole.COLD_BAD);''')
    )
    for old,new in rep:
        if whole.count(old)!=1:raise ValueError("P05_PROJECTION_ANCHOR")
        whole=whole.replace(old,new)
    files["WholeProof.java"]=whole.encode()
    files.update((n,get(Path(__file__).with_name(n))) for n in SOURCES)
    dest.mkdir(mode=0o700)
    for n,raw in files.items():(dest/n).write_bytes(raw)
    return len(files)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path);p.add_argument("dest",type=Path)
    c=p.parse_args()
    print("P05_SCALE_EXACT_PROJECTION",cook(c.source,c.dest),"source files, no manifest changes")

SCOPE="tv-p05-aspect-present"
BUILDER="7a03f8211a63cfff26ed95b9afef4d86c3e35ddc"

def builder_source(raw):
    if git_blob(raw)!=BUILDER:raise ValueError("P05_SCALE_BUILDER_PIN")
    text=raw.decode()
    at='"RepeatAndroid.java","RedrawRows.java"'
    if text.count(at)!=1:raise ValueError("P05_SCALE_BUILDER_ANCHOR")
    return text.replace(at,at+","+",".join('"'+n+'"' for n in SOURCES),1)

def verify_code(code,original,generated):
    original(code,generated)
    if any(token not in code for token in (b"PV_MODE_FULL",b"P05_MODE_BATCH_PRIVATE;",b"ScaleWhole",b"PV_COLD_VIEW",b"P05_COLD_COMPACT_PRIVATE;")):
        raise ValueError("P05_SCALE_DEX_UNWITNESSED")

def build(gate,sdk,work,*,builder,source,scope):
    work=Path(work)
    if scope!=SCOPE or not work.is_dir() or work.is_symlink():raise ValueError("P05_SCALE_BUILD_SCOPE")
    builder=Path(builder)
    recipe=builder_source(get(builder))
    src=work/"p05-scale-helper-source"
    cook(Path(source),src)
    isolated={"__name__":"p05_scale_private_builder","__file__":str(builder)}
    exec(compile(recipe,str(builder),"exec"),isolated)
    if isolated["MAX_HELPER"]!=128*1024:raise ValueError("P05_SCALE_HELPER_SIZE_CAP")
    isolated["SOURCE"]=src
    previous=isolated["verify_code"]
    isolated["verify_code"]=lambda code,gen:verify_code(code,previous,gen)
    return isolated["build"](gate,sdk,work)
