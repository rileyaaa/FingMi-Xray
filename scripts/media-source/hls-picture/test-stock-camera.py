"""True composed fixture, full stock reader with finite fake ADB and injected clock."""
import runpy
from pathlib import Path
from types import SimpleNamespace as S
D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"stock-camera.py"))
C=runpy.run_path(str(D/"test-composed-proof.py"))
Q="com.fongmi.android.tv/.ui.activity.VideoActivity"
def test(mode):
    t=[101.]; n=[0]; image=[]
    proof=M["H"]["Frame"]
    class Stop(RuntimeError):pass
    def clock():return t[0]
    def advance(s):t[0]+=s
    def state(title="TITLE_MATCH"):
        pos=max(0,int((clock()-100)*1000))
        pos=pos//480*480
        published=90000+pos
        return S(title=title,status="PLAYING",speed=1.,active=True,owner=(626,10041,0),
                 record_tag=("session-alternate" if mode=="REPLACED_BETWEEN_IMAGES" and image else "session-0"),
                 updated=published,position=pos)
    def sh(*args,timeout):
        assert timeout>0
        advance(.013)
        if args==("wm","size"):return "Physical size: 360x640"
        if args==("pidof",M["PKG"]):return "626"
        if args==("dumpsys","window","displays"):
            n[0]+=1
            return "  mCurrentFocus=Window{"+("ab" if mode=="CHANGED_WINDOW" and n[0]>1 else "a1")+f" u0 {Q}"+"}"
        if args==("dumpsys","activity","activities"):
            return "ACTIVITY MANAGER ACTIVITIES\n * Hist #0: ActivityRecord{ae u0 "+Q+" t12}\n mResumedActivity: ActivityRecord{ae u0 "+Q+" t12}"
        raise AssertionError(args)
    def snapshot(*,timeout):
        advance(.015)
        return state("TITLE_OTHER" if mode=="WRONG_TITLE" else "TITLE_MATCH")
    def delivered():
        return {"/index.m3u8",*(f"/s{i:02d}.ts" for i in range(8) if mode!="SEGMENT_INCOMPLETE" or i<3)}
    def frame(_exe,timeout,_clock):
        before=clock()
        assert before<timeout
        late=len(image)>0;advance(.16)
        pixels=C["png"](C["rgb"](362 if late and mode!="REPEATED_EARLY" else 102),4,mode=="BLACK")
        image.append(True)
        return proof(before,clock(),pixels)
    def ifnames():return [(0,"lo"),(1,"ETH")] if mode=="OUTSIDE_NAMESPACE" else [(0,"lo")]
    result=M["observe"]({"shell":sh,"PKG":M["PKG"],"Stop":Stop},snapshot,delivered,pin="7"*64,deadline=181.,
          exe=Path("platform-tools/adb"),clock=clock,sleep=advance,snap=frame,interfaces=ifnames)
    exp={"GOOD":("HLS_PICTURE_TWO_PHASES_VERIFIED",2),"OUTSIDE_NAMESPACE":("HLS_PICTURE_ADMISSION_NOT_WITNESSED",0),
         "WRONG_TITLE":("HLS_PICTURE_SESSION",0),"CHANGED_WINDOW":("HLS_PICTURE_WINDOW",0),
         "BLACK":("HLS_PICTURE_OFF_PATTERN",1),"REPEATED_EARLY":("HLS_PICTURE_WRONG_PHASE",2),
         "SEGMENT_INCOMPLETE":("HLS_PICTURE_SECOND_NOT_WITNESSED",1),
         "REPLACED_BETWEEN_IMAGES":("HLS_PICTURE_OWNER",1)}[mode]
    assert (result,len(image))==exp,(mode,result,len(image),t)
for mode in ("GOOD","OUTSIDE_NAMESPACE","WRONG_TITLE","CHANGED_WINDOW","BLACK","REPEATED_EARLY","SEGMENT_INCOMPLETE","REPLACED_BETWEEN_IMAGES"):
    test(mode)
print("P02_HLS_STOCK_CAMERA 8/8 injected public ADB/WMS/MediaSession boundaries; true decoded transport frames; no Android")
