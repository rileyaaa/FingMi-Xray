"""A distinct TV guide subcase: one owned programme truly spans the device day boundary."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
EXPIRED=("Atlas One Expired at Midnight","Atlas Two Expired at Midnight")
WIRE=(timezone(timedelta(hours=12,minutes=45)),
      timezone(-timedelta(hours=3,minutes=30)),
      timezone(timedelta(hours=5,minutes=30)))


def _fixture(base,origin,now,clips,logos,*,zone_offset_minutes=0):
    chosen=base["fixture"](origin,now,clips,logos,zone_offset_minutes=zone_offset_minutes)
    z=timezone(timedelta(minutes=zone_offset_minutes))
    local=datetime.fromtimestamp(now,z)
    midnight=local.replace(hour=0,minute=0,second=0,microsecond=0)
    tomorrow=midnight+timedelta(days=1)
    fence=local.replace(second=0,microsecond=0)
    upcoming=min(fence+timedelta(minutes=90),tomorrow-timedelta(minutes=10))
    end=min(upcoming+timedelta(minutes=90),tomorrow-timedelta(minutes=1))
    if not midnight<=local<upcoming<end:
        raise ValueError("GUIDE_MIDNIGHT_CLOCK_UNWITNESSED")
    root=ET.fromstring(chosen.bodies[base["GUIDE"]])
    for p in tuple(root.findall("programme")):
        root.remove(p)
    for i,key in enumerate(base["IDS"]):
        slots=((EXPIRED[i],midnight-timedelta(minutes=90),midnight),
               (base["PROGRAMS"][i][0],midnight-timedelta(minutes=30),upcoming),
               (base["PROGRAMS"][i][1],upcoming,end))
        for j,(name,lo,hi) in enumerate(slots):
            # XMLTV wire TZ is not the provider day used by the guide.
            # The adjacent expired row ends *exactly* at midnight.
            left=lo.astimezone(WIRE[j]).strftime("%Y%m%d%H%M%S %z")
            right=hi.astimezone(WIRE[(j+1)%len(WIRE)]).strftime("%Y%m%d%H%M%S %z")
            pr=ET.SubElement(root,"programme",channel=key,start=left,stop=right)
            ET.SubElement(pr,"title").text=name
    bodies=dict(chosen.bodies)
    bodies[base["GUIDE"]]=ET.tostring(root,encoding="utf-8",xml_declaration=True)
    return base["Assets"](bodies,chosen.current,chosen.next)


def _fresh():
    # The existing ordinary, same-Activity guide journey owns the network,
    # player and range guards. This fresh module replaces only its fixtures;
    # none of the older same-day runs receive this variant.
    fresh=runpy.run_path(str(HERE/"tv-ci-live-guide.py"))
    scope=fresh["loopback_guide"].__globals__
    base={"fixture":scope["fixture"],"GUIDE":scope["GUIDE"],"IDS":scope["IDS"],
          "PROGRAMS":scope["PROGRAMS"],"Assets":scope["Assets"]}
    scope["fixture"]=lambda origin,now,clips,logos,**kw:_fixture(base,origin,now,clips,logos,**kw)
    return fresh


def run(tv,vod,sample,controls,report,*,abi,deadline):
    # run_test's known GuideRows requires exactly the current and next rows:
    # the fixture's explicit expired-at-midnight third row must not appear.
    own=_fresh()
    def midnight_control(mode,*,timeout):
        return controls("LG_MIDNIGHT_ROWS" if mode=="LG_ROWS" else mode,timeout=timeout)
    return own["run_test"](tv,vod,own,sample,midnight_control,report,abi=abi,deadline=deadline)
