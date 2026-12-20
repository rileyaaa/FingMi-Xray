"""Pinned private A04 helper projection; no shared helper or change to the app."""
from pathlib import Path
from hashlib import sha1,sha256
import json
import stat

HERE=Path(__file__).resolve().parent
SCOPE="tv-home-history-view"
BUILDER="7a03f8211a63cfff26ed95b9afef4d86c3e35ddc"
WHOLE="070502d4030200f7f6add02f8f051cb281542d4a"
LEAVES=['A04VodFixture.java','AndroidManifest.xml','Av1Advertised.java','BgClock.java','ChipStrip.java','CommentTint.java','CuePixels.java','EngineRemote.java','ForegroundWindow.java','FrameGrid.java','GridDiagnostic.java','GuideRows.java','LiveLineFacts.java','LiveLineNav.java','ManualV10Mode.java','MpvDecoderPanel.java','NumericRemote.java','OffsetUi.java','PagerSurface.java','RedrawRows.java','RepeatAction.java','RepeatAndroid.java','ReplayGuide.java','SkipControlAction.java','SkipControlsRead.java','SkipRemoteAndroid.java','StorageHint.java','VisiblePalette.java','WholeProof.java']
TREE='9fa91e67b0d3bc96ea954a4c8996524fa38917fbd3d3fbe442e6555ee79dc2bd'
ADDED=("A04HeldGesture.java","A04OwnedHistoryHold.java")

def need(ok,code):
    if not ok:raise ValueError(code)

def known(path):
    st=path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<180000,"A04_HELD_SOURCE_LEAF")
    raw=path.read_bytes()
    need(len(raw)==st.st_size,"A04_HELD_SOURCE_LEAF")
    return raw

def git(raw):
    return sha1(f"blob {len(raw)}".encode("ascii")+bytes((0,))+raw).hexdigest()

def edit(raw):
    need(git(raw)==WHOLE,"A04_HELD_WHOLE_PIN")
    s=raw.decode("utf-8")
    a='"A04_DETAIL_NORTH","A04_DETAIL_SOUTH"'
    b='            else if(engineSettingMode)done=readEngineSetting(ui);'
    need(s.count(a)==s.count(b)==1,"A04_HELD_PROJECTION_ANCHOR")
    s=s.replace(a,a+',A04OwnedHistoryHold.MODE',1)
    return s.replace(b,'''            else if(A04OwnedHistoryHold.MODE.equals(mode)){
                String result=A04OwnedHistoryHold.run(ui);
                mark("A04_HELD_"+result);
                done="EDITING_AND_RELEASE".equals(result)||"EDITING_AFTER_CANCELED_RELEASE".equals(result);
            }
'''+b,1).encode("utf-8")

def stage(source,dest):
    source,dest=Path(source),Path(dest)
    need(source.is_dir() and not source.is_symlink() and not dest.exists() and
         not dest.is_symlink() and dest.parent.is_dir() and not dest.parent.is_symlink(),
         "A04_HELD_PROJECTION_SCOPE")
    need(not any((source/n).exists() or (source/n).is_symlink() for n in ADDED),"A04_HELD_OUTSIDE_PROJECTION")
    data={n:known(source/n) for n in LEAVES}
    hashes=json.dumps({n:git(b) for n,b in data.items()},sort_keys=True,separators=(",",":")).encode()
    need(sha256(hashes).hexdigest()==TREE,"A04_HELD_SOURCE_TREE")
    data["WholeProof.java"]=edit(data["WholeProof.java"])
    for n in ADDED:data[n]=known(HERE/n)
    dest.mkdir(mode=0o700)
    for n,b in data.items():
        with (dest/n).open("xb") as f:f.write(b)
    return tuple(sorted(data))

def build(gate,sdk,work,*,builder,source,scope):
    work=Path(work)
    need(scope==SCOPE and work.is_dir() and not work.is_symlink(),"A04_HELD_BUILD_SCOPE")
    builder=Path(builder)
    raw=known(builder)
    need(git(raw)==BUILDER,"A04_HELD_BUILDER_PIN")
    raw=raw.decode("utf-8")
    hit='"RepeatAndroid.java","RedrawRows.java"'
    need(raw.count(hit)==1,"A04_HELD_BUILDER_ANCHOR")
    raw=raw.replace(hit,hit+',"A04HeldGesture.java","A04OwnedHistoryHold.java"',1)
    local={"__name__":"a04_private_media_helper","__file__":str(builder)}
    stage(source,work/"a04-held-copy")
    exec(compile(raw,str(builder),"exec"),local)
    local["SOURCE"]=work/"a04-held-copy"
    need(local["MAX_HELPER"]==128*1024,"A04_HELD_SIZE_CAP")
    verify=local["verify_code"]
    def exact(code,generated):
        verify(code,generated)
        need(b"A04_HISTORY_HELD_OK" in code and b"A04_HELD_" in code and b"EDITING_AND_RELEASE" in code,
             "A04_HELD_DEX_UNWITNESSED")
    local["verify_code"]=exact
    return local["build"](gate,sdk,work)

MODE="A04_HISTORY_HELD_OK"
ACK="EDITING_AND_RELEASE"
ACKS=frozenset((ACK,"EDITING_AFTER_CANCELED_RELEASE"))
REFUSALS=frozenset(("PRECHECK_UNWITNESSED","PRECHECK_NOT_STABLE","PRECHECK_LATE",
    "HOLD_UNWITNESSED","HOLD_OWNER_NOT_WITNESSED","DOWN_UNWITNESSED","RELEASE_UNWITNESSED",
    "HOLD_FOREGROUND_NOT_WITNESSED","HOLD_TOOLBAR_RETURNED","HOLD_GRID_NOT_WITNESSED",
    "HOLD_CARD_ROLES_NOT_WITNESSED","HOLD_BADGES_NOT_WITNESSED",
    "HOLD_INPUT_FOCUS_NOT_WITNESSED","HOLD_ROOT_CHANGED","HOLD_WINDOW_CHANGED",
    "HOLD_ROW_CHANGED","HOLD_CARD_INSTANCES_CHANGED","HOLD_CARD_FOCUS_CHANGED"))

def outcome(out):
    raw=getattr(out,"stdout",None)
    if getattr(out,"returncode",None)!=0:
        return "INSTRUMENT_UNSUCCESSFUL"
    if type(raw) is not str or not 0<len(raw)<=300:
        return "INSTRUMENT_PACKET_REFUSED"
    lines=raw.splitlines()
    tag="INSTRUMENTATION_STATUS: probe=A04_HELD_"
    if len(lines)!=4 or not lines[0].startswith(tag) or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return "INSTRUMENT_PACKET_REFUSED"
    code=lines[0][len(tag):]
    if code in ACKS and lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        return code
    if code in REFUSALS and lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return code
    return "INSTRUMENT_PACKET_REFUSED"

def packet(out):
    return outcome(out) in ACKS
