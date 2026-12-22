"""Exact API30 command shape and owned, bounded display-readback controls (host)."""
from pathlib import Path
from runpy import run_path
P=Path(__file__).resolve().parent
G=run_path(str(P/"default-window-metrics.py"))
OLD=run_path(str(P/"display-readback.py"))
PKG="com.fongmi.android.tv"
OWN=("4223aa",PKG,".ui.activity.HomeActivity")
def metric(pair):return str(pair[0])+"x"+str(pair[1])
def packet(*,physical=(720,1280),current=(1280,720),app=(1280,720),base=None,dpi=320,
           base_dpi=None,focus=OWN,ready=True,display_id=0):
    size="Physical size: "+metric(physical)+"\n"
    if base is not None and base!=physical:size+="Override size: "+metric(base)+"\n"
    den=f"Physical density: {dpi}\n"
    if base_dpi is not None and base_dpi!=dpi:den+=f"Override density: {base_dpi}\n"
    token,package,comp=focus
    block="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\n"
    block+=f"  Display: mDisplayId={display_id} stacks=2\n"
    geometry="    init="+metric(physical)+f" {dpi}dpi"
    if base is not None and base!=physical or base_dpi is not None and base_dpi!=dpi:
        geometry+=" base="+metric(base or physical)+f" {base_dpi or dpi}dpi"
    geometry+=" cur="+metric(current)+" app="+metric(app)+" rng=640x612-1280x1252\n"
    block+=geometry+"    deferred=false mLayoutNeeded="+("false" if ready else "true")
    block+=" mTouchExcludeRegion=SkRegion((0,0,1280,640))\n\n  mLayoutSeq=57\n"
    block+=f"    mCurrentFocus=Window{{{token} u0 {package}/{comp}}}\n"
    block+="    mFocusedApp=ActivityRecord{124abcd u0 "+package+"/"+comp+" t36}\n"
    return size+G["DENSITY_MARK"]+den+G["DISPLAY_MARK"]+block
def refuse(raw,code):
    try:G["decode"](raw,OWN)
    except ValueError as e:assert str(e)=="A06_LAYOUT_WMS_"+code,(code,e)
    else:raise AssertionError(code)
def suite():
    a=packet()
    result=G["decode"](a,OWN)
    assert result.screen==(1280,720) and result.application==(1280,720) and result.density==320
    assert OLD["read"](a) is None
    b=G["decode"](packet(physical=(640,1280),current=(1280,640),app=(1280,612)),OWN)
    assert (b.screen,b.application)==((1280,640),(1280,612))
    c=G["decode"](packet(physical=(320,480),base=(640,960),base_dpi=320,dpi=160,
                                current=(960,640),app=(960,612)),OWN)
    assert (c.physical,c.base,c.screen,c.density,c.initial_density)==((320,480),(640,960),(960,640),320,160)
    assert G["decode"](packet(base_dpi=240),OWN).density==240
    for d,tag in (
        (None,"PACKET"),(a.replace(G["DENSITY_MARK"],""),"PACKET"),
        (a.replace("Physical density: 320","Default density: 320"),"PHYSICAL_READBACK"),
        ("unknown prelude\n"+a,"PHYSICAL_READBACK"),(packet(display_id=1),"PRIMARY"),
        (a+"\n  Display: mDisplayId=1 stacks=3\n","PRIMARY"),
        (a.replace("init=720x1280","init=oops"),"GEOMETRY_FORMAT"),
        (packet(ready=False),"LAYOUT_NOT_SETTLED"),(a.replace("deferred=false","deferred=true"),"LAYOUT_NOT_SETTLED"),
        (a.replace("  mLayoutSeq=57","  mCurrentFocus=Window{11 u0 "+PKG+"/.ui.activity.HomeActivity}"),"FOCUS_CHANGED"),
        (packet(focus=("abcdef",PKG,".ui.activity.HomeActivity")),"FOCUS_CHANGED"),
        (packet(focus=(OWN[0],PKG,".ui.activity.SettingActivity")),"FOCUS_CHANGED"),
        (a.replace("Physical size: 720x1280","Physical size: 810x1440"),"SHELL_WINDOW_CONFLICT"),
        (a.replace("init=720x1280 320dpi","init=720x1280 319dpi"),"SHELL_WINDOW_CONFLICT"),
        (packet(current=(720,1280),app=(720,1280)),"INCOMPATIBLE_COORDINATES"),
        (packet(current=(1280,632),app=(1280,622)),"INCOMPATIBLE_COORDINATES"),
        (packet(app=(1279,720)),"INCOMPATIBLE_APP_VIEWPORT"),(packet(app=(1280,590)),"INCOMPATIBLE_APP_VIEWPORT"),
    ):refuse(d,tag)
    sent=[];now=[1.]
    def sh(*args,timeout):
        sent.append((args,timeout));return a
    assert G["read"](sh,OWN,4.,clock=lambda:now[0])==result
    assert len(sent)==1 and sent[0][0]==("sh","-c",G["COMMAND"]) and 2.8<sent[0][1]<3.
    assert "set -e; wm size;" in G["COMMAND"] and "; wm density;" in G["COMMAND"]
    for first,advance,expected_sends in ((3.9,False,0),(1.,True,1)):
        sent.clear();now[0]=first
        def late(*args,timeout):
            if advance:now[0]=4.
            return sh(*args,timeout=timeout)
        try:G["read"](late,OWN,4.,clock=lambda:now[0])
        except ValueError as e:assert str(e)=="A06_LAYOUT_WMS_DEADLINE"
        else:raise AssertionError
        assert len(sent)==expected_sends
    print("A06_TRUE_WINDOW_READBACK_HOST 25/25; old DMS reader rejects approved WMS wire; no Android")
if __name__=="__main__":suite()
