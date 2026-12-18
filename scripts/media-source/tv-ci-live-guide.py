"""One end-to-end TV guide case, scoped to the disposable isolated synthetic runner."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import socket
import time
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
STATIONS=("Fixture0","Fixture1")
IDS=("atlas-593-one","atlas-593-two")
PROGRAMS=(("Atlas One Current","Atlas One Next"),("Atlas Two Current","Atlas Two Next"))
GUIDE="/atlas-guide.xml"
LOGOS=("/atlas-one.png","/atlas-two.png")
CLIPS=("/clip0.mp4","/clip1.mp4")
LOOPBACK=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})\Z")
PNG=b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class Assets:
    bodies: dict
    current: tuple
    next: tuple


def fixture(origin, now, clips, logos, *, zone_offset_minutes=0):
    port=LOOPBACK.fullmatch(origin)
    if port is None or int(port[1])>65535:
        raise ValueError("GUIDE_LOOPBACK_REQUIRED")
    if type(now) is not int or not 1_577_836_800<=now<2_524_608_000:
        raise ValueError("GUIDE_CLOCK_UNWITNESSED")
    if (type(clips) is not tuple or type(logos) is not tuple or len(clips)!=2 or len(logos)!=2 or
        any(type(c) is not bytes or c[4:8]!=b"ftyp" or len(c)>6*1024*1024 for c in clips) or
        any(type(p) is not bytes or not p.startswith(PNG) or not len(PNG)<len(p)<=64*1024 for p in logos) or
        logos[0]==logos[1]):
        raise ValueError("GUIDE_FIXED_ASSETS_REQUIRED")
    # The never-used external URL must not occur in this fixture. XMLTV and
    # M3U explicitly identify the same two channels, each with its own PNG.
    xml=ET.Element("tv")
    lines=[f'#EXTM3U x-tvg-url="{origin}{GUIDE}"']
    for i, station in enumerate(STATIONS):
        lines.extend((f'#EXTINF:-1 tvg-id="{IDS[i]}" tvg-name="{station}" tvg-logo="{origin}{LOGOS[i]}" group-title="Atlas",{station}',
                      origin+CLIPS[i]))
        attrs=ET.SubElement(xml,"channel",id=IDS[i])
        ET.SubElement(attrs,"display-name").text=station
        ET.SubElement(attrs,"icon",src=origin+LOGOS[i])
    # Programme grouping uses the TV provider's local day. Keep both
    # current and upcoming legible in today's guide, including a current
    # programme that began on the previous day. Avoid a late start that
    # could roll the date (or the current programme) during the run.
    if type(zone_offset_minutes) is not int or not -720 <= zone_offset_minutes <= 840:
        raise ValueError("GUIDE_PROVIDER_ZONE_UNWITNESSED")
    delta=zone_offset_minutes*60
    tomorrow=((now+delta)//86400+1)*86400-delta
    if tomorrow-now<1200:
        raise ValueError("GUIDE_PROVIDER_DAY_TRANSITION_NOT_RUN")
    fence=now//60*60
    upcoming=min(fence+5400,tomorrow-600)
    times=(fence-5400,upcoming,min(upcoming+5400,tomorrow-60))
    stamp=lambda seconds:datetime.fromtimestamp(seconds,timezone.utc).strftime("%Y%m%d%H%M%S +0000")
    for i,_ in enumerate(STATIONS):
        for j, title in enumerate(PROGRAMS[i]):
            p=ET.SubElement(xml,"programme",channel=IDS[i],start=stamp(times[j]),stop=stamp(times[j+1]))
            ET.SubElement(p,"title").text=title
    return Assets({"/live.m3u":("\n".join(lines)+"\n").encode(),
                   GUIDE:ET.tostring(xml,encoding="utf-8",xml_declaration=True),
                   **dict(zip(CLIPS,clips)),**dict(zip(LOGOS,logos))},
                  tuple(i[0] for i in PROGRAMS),tuple(i[1] for i in PROGRAMS))


def live_owner(tv):
    pattern=r"^[ \t]*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 "+re.escape(PKG)+r"/(?:(?:"+re.escape(PKG)+r")?\.ui\.activity\.)LiveActivity\}[ \t]*$"
    windows=[line for line in tv["shell"]("dumpsys","window").splitlines() if line.lstrip().startswith("mCurrentFocus=")]
    hit=re.fullmatch(pattern,windows[0]) if len(windows)==1 else None
    if hit is None:return None
    pid=tv["shell"]("pidof",PKG)
    return (int(pid),hit[1]) if re.fullmatch(r"[1-9][0-9]{0,9}",pid) is not None else None


def synthetic_logo(number):
    # Valid tiny unshared PNGs, derived only from fixed in-process colors.
    import struct
    import zlib
    if number not in (0,1):
        raise ValueError("GUIDE_LOGO_NOT_OWNED")
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    color=((32,128,230),(221,79,40))[number]
    return PNG + chunk(b"IHDR",struct.pack(">IIBBBBB",16,12,8,2,0,0,0)) + \
        chunk(b"IDAT",zlib.compress((b"\0"+bytes(color)*16)*12)) + chunk(b"IEND",b"")


def loopback_guide(tv, *, epoch, offset_minutes, sample):
    from contextlib import contextmanager
    import http.server
    import threading
    import time

    class Clip(tv["Clip"]):
        def send_header(self,key,value):
            if key.lower()=="content-type":
                value={GUIDE:"application/xml",**dict.fromkeys(LOGOS,"image/png")}.get(self.path,value)
            super().send_header(key,value)

    @contextmanager
    def serve():
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),Clip) as server:
            origin="http://127.0.0.1:"+str(server.server_port)
            files=fixture(origin,epoch,(sample,sample),tuple(synthetic_logo(i) for i in range(2)),
                          zone_offset_minutes=offset_minutes)
            server.files=files.bodies
            server.hits=set()
            server.d07_requests=tv["D07Requests"]()
            full={}
            lock=threading.Lock()

            def accept(path,start,end):
                if path in (GUIDE,*LOGOS) and start==0 and end==len(server.files[path])-1:
                    with lock:full.setdefault(path,time.monotonic())
            server.on_body_sent=accept
            def completed(path):
                with lock:return path in full
            port="tcp:"+str(server.server_port)
            tv["adb"]("reverse","--no-rebind",port,port)
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                yield origin,server,completed
            finally:
                try:
                    server.shutdown()
                    worker.join(timeout=2)
                finally:
                    tv["adb"]("reverse","--remove",port,check=False)
    return serve()


KNOWN=("LG_PLAYER","LG_LIST","LG_ROWS")
LIST_REFUSALS=frozenset(("DRAWER_ABSENT","SHAPE_UNAVAILABLE","STATION_UNWITNESSED","FOCUS_UNWITNESSED"))

def run_test(tv,vod,guide,sample,controls,report,*,abi,deadline):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    req(abi=="arm64-v8a" and controls is not None,"GUIDE_WRONG_JOB_SCOPE")
    req({name for _,name in socket.if_nameindex()}=={"lo"},"GUIDE_LOOPBACK_NAMESPACE_REQUIRED")
    if deadline-time.monotonic()<110:
        return False
    epoch,zone=sh("date","+%s"),sh("date","+%z")
    req(re.fullmatch(r"[0-9]{10}",epoch) is not None and
        re.fullmatch(r"[+-](?:0[0-9]|1[0-4])[0-5][0-9]",zone) is not None,
        "GUIDE_ANDROID_CLOCK_NOT_WITNESSED")
    offset=(int(zone[1:3])*60+int(zone[3:]))*(-1 if zone.startswith("-") else 1)
    with guide["loopback_guide"](tv,epoch=int(epoch),offset_minutes=offset,sample=sample) as (origin,server,completed):
        tv["select_playlist"](origin,server)
        tv["d07_initial"](abi,server)
        owner=guide["live_owner"](tv)
        req(owner is not None and deadline-time.monotonic()>=50,"GUIDE_OWNED_WINDOW_OR_TIME_NOT_WITNESSED")
        def owned():
            req(guide["live_owner"](tv)==owner,"GUIDE_WINDOW_CHANGED")
        def media_owned():
            owned()
            reading=tv["d07_session"]()
            owned()
            return reading is not None and reading[:2]==("0",3) and reading[2]>=0
        def gate(mode):
            owned()
            req(media_owned() and mode in KNOWN,"GUIDE_SAME_PLAYBACK_REQUIRED")
            req(deadline-time.monotonic()>=14,"GUIDE_TIME_NOT_WITNESSED")
            reply=controls(mode,timeout=8)
            owned()
            reason = "GUIDE_"+mode+"_NOT_WITNESSED"
            detail = getattr(reply,"reason","")
            if mode=="LG_LIST" and isinstance(detail,str) and detail.startswith("LIVE_GUIDE_LIST_"):
                detail = detail.removeprefix("LIVE_GUIDE_LIST_")
                if detail in LIST_REFUSALS:
                    reason += "_"+detail
            req(bool(reply),reason)
            req(media_owned(),"GUIDE_SAME_PLAYBACK_LOST")
        def key(name):
            req(deadline-time.monotonic()>=14,"GUIDE_TIME_NOT_WITNESSED")
            req(media_owned(),"GUIDE_SAME_PLAYBACK_LOST")
            vod["dpad_key"](tv,name,"GUIDE_DPAD_ACK_REQUIRED")
        wait(lambda:completed(guide["GUIDE"]),"GUIDE_XML_BODY_NOT_WITNESSED",12)
        gate("LG_PLAYER")
        # Real D-pad CENTER may only leave touch mode. Reuse the read-verified
        # TAB navigation transition already used for D07; never repeat CENTER.
        req(deadline-time.monotonic()>=21,"GUIDE_TIME_NOT_WITNESSED")
        navigation=controls("LNAV",timeout=7)
        owned()
        req(bool(navigation),"GUIDE_NAVIGATION_NOT_READY")
        key("DPAD_CENTER")
        gate("LG_LIST")
        # The actual focused ChannelAdapter row handles RIGHT as showEpg.
        # No default-channel activation or fallback click is sent.
        key("DPAD_RIGHT")
        gate("LG_ROWS")
        report("COMPLETE_XML_AND_EXACT_CURRENT_PLUS_NEXT_ROWS")
        wait(lambda:completed(guide["LOGOS"][0]),"GUIDE_LOGO_BODY_NOT_WITNESSED",8)
        report("MATCHING_LOGO_BODY_NOT_PIXEL_PROOF")
        key("BACK")
        gate("LG_PLAYER")
        report("NORMAL_GUIDE_BACK_RETAINS_STATION")
        key("BACK")
        req(wait(lambda: vod["current_window"](tv,"HomeActivity"),"GUIDE_HOME_NOT_WITNESSED",10)
            and sh("pidof","com.fongmi.android.tv")==str(owner[0]),"GUIDE_HOME_OWNER_CHANGED")
        wait(lambda:tv["media_state"]()[0] in (0,1),"GUIDE_STOP_NOT_WITNESSED",8)
        req(time.monotonic()<deadline,"GUIDE_DEADLINE_EXPIRED")
    report("CLEAN_EXIT_NO_PLAYBACK")
    return True


def run(tv,vod,sample,controls,report,*,abi,deadline):
    return run_test(tv,vod,globals(),sample,controls,report,abi=abi,deadline=deadline)
