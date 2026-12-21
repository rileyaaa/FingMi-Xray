"""Local normal-audio chooser proof builder only; product/CI unchanged."""
from pathlib import Path
import hashlib,runpy

D=Path(__file__).resolve().parent
SCOPE="tv-p06-track-pick"
P05_REVIEWED="f597b674ea0f60ce9d46bee6dc2d943a75b45a2b"
MODES=("P06_FORMAT_PANEL_READ","P06_FORMAT_AAC","P06_FORMAT_AC3","P06_FORMAT_EAC3")
OK=("P06_FORMAT_ENTER_ACK","P06_FORMAT_NAV_UP","P06_FORMAT_NAV_DOWN")
ADD="AudioFormatPanel.java"

def need(ok,why):
    if not ok:raise ValueError(why)

def approved(base):
    f=base/"p05-tv-aspect/project-scale.py"
    need(f.is_file() and not f.is_symlink() and f.stat().st_size<10000,"P06_SELECT_CHECKED_BASE")
    raw=f.read_bytes()
    need(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==P05_REVIEWED,
         "P06_SELECT_CHECKED_BASE")
    return runpy.run_path(str(f))

def project(base,source,destination):
    gate=approved(base)
    need(not destination.exists() and not destination.is_symlink() and source.is_dir() and
         not source.is_symlink() and not destination.parent.is_symlink(),"P06_SELECT_PROJECTION_OWNER")
    leaves={n:gate["get"](source/n,exact_size=gate["STOCK_WHOLE_BYTES"] if n=="WholeProof.java" else None)
            for n in gate["BASE"]}
    need(all(gate["git_blob"](v)==gate["BASE"][n] for n,v in leaves.items()),"P06_SELECT_STOCK_PIN")
    raw=leaves["WholeProof.java"].decode()
    add='Set.of('+','.join('"'+m+'"' for m in MODES)+').contains(mode)'
    markers='Set.of('+','.join('"'+m+'"' for m in OK)+').contains(result)'
    for old,new in (
        ('"ENGINE_SWITCH_MPV",',','.join('"'+m+'"' for m in MODES)+',"ENGINE_SWITCH_MPV",'),
        ('            else if(gridPhase)done=readFrameGrid(ui);',f'''            else if({add}){{
                String result=AudioFormatPanel.android(ui,mode);
                mark(result);
                done=result.startsWith(AudioFormatPanel.WIRE)||{markers};
            }}
            else if(gridPhase)done=readFrameGrid(ui);'''),
        ('            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");',f'''            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");
            if({add})mark(AudioFormatPanel.REFUSED);'''),
    ):
        need(raw.count(old)==1,"P06_SELECT_HELPER_ANCHOR")
        raw=raw.replace(old,new,1)
    leaves["WholeProof.java"]=raw.encode("utf-8")
    leaves[ADD]=gate["get"](D/"java"/ADD)
    destination.mkdir(mode=0o700)
    for name,value in leaves.items():
        with (destination/name).open("xb") as f:f.write(value)
    return gate

def build(gate,sdk,work,*,base,source,builder,scope):
    work=Path(work)
    need(work.is_dir() and not work.is_symlink() and scope==SCOPE,"P06_SELECT_SCOPE")
    dst=work/"specific-audio-format-source"
    p=project(Path(base),Path(source),dst)
    body=p["get"](Path(builder))
    need(p["git_blob"](body)==p["BUILDER"],"P06_SELECT_BUILDER_PIN")
    text=body.decode()
    old='"RepeatAndroid.java","RedrawRows.java"'
    need(text.count(old)==1,"P06_SELECT_BUILDER_ANCHOR")
    text=text.replace(old,old+',"AudioFormatPanel.java"',1)
    ctx={"__name__":"p06_local_audio_select_helper","__file__":str(builder)}
    exec(compile(text,str(builder),"exec"),ctx)
    ctx["SOURCE"]=dst
    need(ctx["MAX_HELPER"]==128*1024,"P06_SELECT_EXISTING_SIZE_GUARD")
    check=ctx["verify_code"]
    def attest(code,gen):
        check(code,gen)
        need(all(x in code for x in (
            b"AudioFormatPanel",b"P06_FORMAT_PANEL_READ",b"P06_FORMAT_PRIVATE;",b"P06_FORMAT_ENTER_ACK"
        )),"P06_SELECT_DEX_MARKERS")
    ctx["verify_code"]=attest
    return ctx["build"](gate,sdk,work)
