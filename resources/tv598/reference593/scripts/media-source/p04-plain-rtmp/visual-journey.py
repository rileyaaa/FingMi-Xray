"""Ordinary remote fullscreen opening and first Back; both owner/focus bound."""
import time

def need(ok,code):
    if not ok:raise ValueError(code)

def open_once(tv,vod,proof,transport,vision,owner,controls,inspect,key,writer,ready,issued,
              *,clock=time.monotonic):
    def selected():
        owner.verify(tv,"P04_RTMP_VISUAL_PREOPEN_OWNER")
        if not ready():return False
        state=vision["active_record"](tv["shell"]("dumpsys","media_session",timeout=4),vod,proof,
                                      transport,int(owner.pid))
        owner.verify(tv,"P04_RTMP_VISUAL_PREOPEN_OWNER")
        return state
    identity=tv["wait"](selected,"P04_RTMP_VISUAL_EPISODE_NOT_READY",10)
    target=vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{vision["EXPECTED"]})
    sample=writer.sample()
    need(clock()<issued+11.4 and target[0]==target[1] and selected()==identity and
         sample.connections==("01",) and sample.phase=="STREAMING" and
         2_000_000<=sample.micros<10_000_000,"P04_RTMP_VISUAL_FOCUS_BEFORE_FULLSCREEN")
    key("DPAD_CENTER") # selected exact normally-playing row: one ordinary fullscreen action
    owner.verify(tv,"P04_RTMP_VISUAL_FULLSCREEN_OWNER")
    result=controls("OWNED_FULLSCREEN",timeout=3)
    owner.verify(tv,"P04_RTMP_VISUAL_FULLSCREEN_OWNER")
    need(result is not None and getattr(result,"verified",False) is True and
         getattr(result,"reason",None)=="VERIFIED" and selected()==identity and
         clock()<issued+13.0,"P04_RTMP_VISUAL_FULLSCREEN_NOT_WITNESSED")
    return identity

def first_back(tv,vod,proof,transport,vision,owner,controls,inspect,key,writer,identity,
               issued,deadline,*,clock=time.monotonic):
    owner.verify(tv,"P04_RTMP_VISUAL_BEFORE_FIRST_BACK")
    result=controls("OWNED_FULLSCREEN",timeout=3)
    owner.verify(tv,"P04_RTMP_VISUAL_BEFORE_FIRST_BACK")
    current=vision["active_record"](tv["shell"]("dumpsys","media_session",timeout=4),vod,proof,
                                    transport,int(owner.pid))
    owner.verify(tv,"P04_RTMP_VISUAL_BEFORE_FIRST_BACK")
    source=writer.sample()
    need(getattr(result,"verified",False) is True and getattr(result,"reason",None)=="VERIFIED" and
         current==identity and source.phase=="STREAMING" and source.connections==("01",) and
         15_400_000<=source.micros<=27_000_000 and clock()<min(issued+28,deadline-12),
         "P04_RTMP_VISUAL_FIRST_BACK_UNWITNESSED")
    key("BACK")
    detail=tv["wait"](inspect,"P04_RTMP_VISUAL_NORMAL_DETAIL_NOT_REOPENED",4)
    owner.verify(tv,"P04_RTMP_VISUAL_NORMAL_DETAIL_OWNER")
    # The first Back is fullscreen→detail. Send no second key unless this is the
    # same Video Activity's stable normal detail and the expected row returned.
    need(detail is not None and vision["EXPECTED"] in detail.order and
         hasattr(detail,"focus") and detail.focus is not None and detail.focus[:2]==("episode",vision["EXPECTED"]) and
         inspect()==detail and clock()<min(issued+30.,deadline-9),
         "P04_RTMP_VISUAL_NORMAL_DETAIL_UNWITNESSED")
    return detail
