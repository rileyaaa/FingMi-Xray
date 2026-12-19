"""Decode the finite in-app P08 activity shape (never a UI XML or screenshot)."""
from dataclasses import dataclass
import re
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
MODE="OFFSET_READ_ONLY"
IDS=frozenset(("progressLayout","control","action","recycler","channel","scroll",
    "episode","error","next","prev","parse","player","fingmiXray","decoder","reset","replay","repeat",
    "speed","scale","text","audio","video","danmaku","edition","chapter","disc_menu","opening","ending",
    "title","setting","content","translate","search","choose","tabGroup","tabAppearance","tabAdjust","tabOffset","tabAdvanced","offset",
    "secondaryOffset","linkOffsetsRow","linkOffsets","subtitleResetAdjust","subtitleResetAdvanced",
    "timeOffset","slider","value","subtitleResetOffset","_"))
TERMS=("Select subtitle track","選擇字幕","选择字幕","Subtitle settings",
       "字幕設定","字幕设置","Subtitle offset","字幕偏移")
VALUE=re.compile(r"[+-][0-9]{1,3}[.][0-9]{3}s")
NUMBER=re.compile(r"(?:0|[1-9][0-9]{0,3})")

@dataclass(frozen=True)
class Snapshot:
    nodes: tuple
    reason: str
    def __bool__(self):return bool(self.nodes)

def label(code,*,numeric=False):
    if code=="_":return ""
    if len(code)==1 and "0"<=code<="7":return TERMS[int(code)]
    if numeric and VALUE.fullmatch(code):return code
    raise ValueError("OFFSET_PACKET_LABEL")

def decode(packet):
    if not isinstance(packet,str) or len(packet)>5200 or not 1<=packet.count(";")+1<=96:
        raise ValueError("OFFSET_PACKET_SIZE")
    root=ET.Element("projection")
    nodes=[root]
    for line in packet.split(";"):
        row=line.split(",")
        if len(row)!=9:raise ValueError("OFFSET_PACKET_ROW")
        parent,role,l,t,r,b,flags,caption,desc=row
        if role not in IDS or any(not NUMBER.fullmatch(n) for n in (parent,l,t,r,b,flags)):
            raise ValueError("OFFSET_PACKET_ID")
        parent,l,t,r,b,flags=map(int,(parent,l,t,r,b,flags))
        if not (0<=parent<len(nodes) and 0<=l<r<=4096 and 0<=t<b<=4096 and 0<=flags<=15):
            raise ValueError("OFFSET_PACKET_GEOMETRY")
        attrs={"package":PKG,"bounds":f"[{l},{t}][{r},{b}]","visible-to-user":"true",
               "text":label(caption,numeric=role=="value"),"content-desc":label(desc)}
        if role!="_":attrs["resource-id"]=PKG+":id/"+role
        for i,key in enumerate(("enabled","focusable","clickable","focused")):
            attrs[key]="true" if flags&(1<<i) else "false"
        node=ET.SubElement(nodes[parent],"node",attrs);nodes.append(node)
    return tuple(nodes[1:])

def parse(result):
    if result.returncode!=0 or not isinstance(result.stdout,str) or len(result.stdout)>6500:
        return Snapshot((),"OFFSET_PACKET_COMMAND")
    lines=result.stdout.splitlines()
    if len(lines)!=4 or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return Snapshot((),"OFFSET_PACKET_PROTOCOL")
    head="INSTRUMENTATION_STATUS: probe="+MODE+";"
    if lines[0].startswith(head) and lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        try:return Snapshot(decode(lines[0][len(head):]),"OFFSET_PACKET_VERIFIED")
        except ValueError:return Snapshot((),"OFFSET_PACKET_PROTOCOL")
    if lines==["INSTRUMENTATION_STATUS: probe=OFFSET_READ_ONLY_UNWITNESSED","INSTRUMENTATION_STATUS_CODE: 1",
               "INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return Snapshot((),"OFFSET_PACKET_UNWITNESSED")
    return Snapshot((),"OFFSET_PACKET_PROTOCOL")
