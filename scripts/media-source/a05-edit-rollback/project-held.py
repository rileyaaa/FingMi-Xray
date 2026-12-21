"""Private, exact projection of the approved test helper for a normal A05 setting only."""
from pathlib import Path
import hashlib,runpy,sys

HERE=Path(__file__).resolve().parent
SCOPE="tv-a05-edit-rollback"
MODE="A05_STAGE_VOD_EDIT"
SOURCE="A05EditHold.java"
MODE_PIN="f597b674ea0f60ce9d46bee6dc2d943a75b45a2b" # existing public source/size guards
def blob(raw):
 return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
def need(ok,m):
 if not ok:raise ValueError(m)
def checked(base):
 g=base/"p05-tv-aspect/project-scale.py"
 need(g.is_file() and not g.is_symlink() and 0<g.stat().st_size<=10000 and blob(g.read_bytes())==MODE_PIN,
      "A05_EDIT_HELPER_PROJECTION_PINS")
 return runpy.run_path(str(g))
def project(base,src,dst):
 t=checked(base)
 need(src.is_dir() and not src.is_symlink() and not dst.exists() and not dst.is_symlink() and
      dst.parent.is_dir() and not dst.parent.is_symlink(),"A05_EDIT_HELPER_PROJECTION_OWNER")
 files={k:t["get"](src/k,exact_size=t["STOCK_WHOLE_BYTES"] if k=="WholeProof.java" else None)
        for k in t["BASE"]}
 need(all(blob(raw)==t["BASE"][k] for k,raw in files.items()),"A05_EDIT_ORIGINAL_HELPER_SOURCE")
 text=files["WholeProof.java"].decode()
 for old,new in (
    ('"ENGINE_SWITCH_MPV",','"'+MODE+'","ENGINE_SWITCH_MPV",'),
    ('            else if(gridPhase)done=readFrameGrid(ui);',
     '''            else if("A05_STAGE_VOD_EDIT".equals(mode)){
                String reply=A05EditHold.android(ui,mode);
                mark(reply);
                done=reply.equals("EDIT_AND_HELD_RELEASE");
            }
            else if(gridPhase)done=readFrameGrid(ui);'''),
    ('            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");',
     '''            if(gridPhase)mark("GRID_CAPTURE_UNAVAILABLE");
            if("A05_STAGE_VOD_EDIT".equals(mode))mark("A05_EDIT_HOLD_UNAVAILABLE");'''),
 ):
  need(text.count(old)==1,"A05_EDIT_TEST_HELPER_ANCHOR")
  text=text.replace(old,new,1)
 files["WholeProof.java"]=text.encode()
 files[SOURCE]=t["get"](HERE/SOURCE)
 dst.mkdir(mode=0o700)
 for name,data in files.items():
  with (dst/name).open("xb") as p:p.write(data)
 return t
def build(gate,sdk,work,*,base,source,builder,scope):
 need(scope==SCOPE and work.is_dir() and not work.is_symlink(),"A05_EDIT_HELPER_SIGN_SCOPE")
 dest=work/"private-a05-vod-held-source"
 t=project(base,source,dest)
 raw=t["get"](builder)
 need(blob(raw)==t["BUILDER"],"A05_EDIT_HELPER_APPROVED_BUILDER")
 text=raw.decode()
 a='"RepeatAndroid.java","RedrawRows.java"'
 need(text.count(a)==1,"A05_EDIT_HELPER_COMPILE_SCOPE")
 code=text.replace(a,a+',"A05EditHold.java"',1)
 handle={"__name__":"approved_private_a05_edit_helper" ,"__file__":str(builder)}
 exec(compile(code,str(builder),"exec"),handle)
 need(handle["MAX_HELPER"]==128*1024,"A05_EDIT_HELPER_EXISTING_CAP")
 handle["SOURCE"]=dest
 original=handle["verify_code"]
 def check_code(code,generated):
  original(code,generated)
  need(all(token in code for token in (b"A05_STAGE_VOD_EDIT",b"EDIT_AND_HELD_RELEASE",b"A05EditHold")),
       "A05_EDIT_HELPER_PACKAGED_MODE")
 handle["verify_code"]=check_code
 return handle["build"](gate,sdk,work)
if __name__=="__main__":
 base,dst=map(Path,sys.argv[1:])
 result=project(base,base/"media-proof-helper",dst)
 print("A05_TEST_ONLY_NATIVE_UI_PROJECTION",len(result["BASE"])+1,"files, original manifest and one self-target unchanged")
