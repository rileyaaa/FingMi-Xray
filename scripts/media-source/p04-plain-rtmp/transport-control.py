"""Private normal RTMP cross-transport control using the stock catalogue ledger."""
import re
import os
import subprocess
import time

FLV_PATH="/atlas-control-synthetic.flv"
SHOW="Atlas Series 593"
FIRST="Atlas Episode One"
SECOND="Atlas Episode Two"
THIRD="Atlas Episode Three"
LABELS={FIRST,SECOND,THIRD}
APP="com.fongmi.android.tv"

def need(ok,code):
    if not ok:raise ValueError(code)

def fixture(vod,base,mp4,mkv,flv,rtmp):
    """Add a single HTTP FLV control only to this separate synthetic catalogue."""
    match=re.fullmatch(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})",base)
    local=re.fullmatch(r"rtmp://127[.]0[.]0[.]1:([1-9][0-9]{3,4})/app/atlas-qa",rtmp)
    need(match is not None and local is not None and 1024<=int(match[1])<=65535
         and 1024<=int(local[1])<=65535 and match[1]!=local[1],"P04_TRANSPORT_CONTROL_ISOLATION")
    need(type(flv) is bytes and flv[:3]==b"FLV" and 32_000<=len(flv)<=2_000_000 and
         tuple(vod["EPISODES"])==(FIRST,SECOND,THIRD) and vod["SHOW"]==SHOW,"P04_TRANSPORT_CONTROL_FIXTURE")
    kind=vod["MEDIA"][0]
    class Comparative(vod["Fixture"]):
        def route(self,request):
            if request==FLV_PATH:return kind,"video/x-flv",flv,True
            if request==kind:return None
            return super().route(request)
    product=Comparative(base,mp4,mkv,vod["synthetic_poster"]())
    product.media.pop(kind)
    product.media.pop(vod["MEDIA"][1])
    product.detail["vod_play_url"]="#".join((
        FIRST+"$"+base+FLV_PATH,SECOND+"$"+rtmp,THIRD+"$"+base+vod["MEDIA"][2]))
    return product

def control(tv,vod,proof,owner,journal,gate,deadline,clock=time.monotonic):
    """This preparatory baseline never certifies the second episode or RTMP."""
    need(type(journal) is vod["Journal"] and 22<=deadline-clock()<1120,
         "P04_TRANSPORT_HTTP_BASELINE_BUDGET")
    owner.verify(tv,"P04_TRANSPORT_HTTP_BASELINE_OWNER")
    key=vod["MEDIA"][0]
    def http_first():return journal.full_file_after(key,gate)
    try:
        vod["advance_episode"](tv,proof,FIRST,owner,http_first)
    except tv["Stop"] as exc:
        if str(exc)!="VOD_EPISODE_NOT_ADVANCING":
            raise
        return "HTTP_E01_CLOCK_UNWITNESSED" if http_first() else "HTTP_E01_BODY_UNWITNESSED"
    owner.verify(tv,"P04_TRANSPORT_HTTP_BASELINE_OWNER")
    need(clock()<deadline and http_first(),"P04_TRANSPORT_HTTP_BASELINE_LATE")
    return "HTTP_E01_BODY_AND_STOCK_CLOCK_VERIFIED"

def reason(raw,vod,proof,label,pid):
    """Fixed side observation, deliberately not a replacement for observed_episode."""
    need(type(raw) is str and len(raw)<=65_536 and label in LABELS,"P04_TRANSPORT_RECORD_SCOPE")
    sample=proof["parse"](raw,SHOW)
    if sample.owner is None or sample.owner[0]!=pid:return "OWNER_NOT_WITNESSED"
    if sample.title!="TITLE_MATCH":return "SHOW_NOT_WITNESSED"
    if sample.status!="PLAYING":return "PLAYING_NOT_WITNESSED"
    pkgs=list(re.finditer(r"(?m)^[ \t]*package=([^\r\n]*)\r?$",raw))
    owners=[i for i,o in enumerate(pkgs) if o[1].strip()==APP]
    if len(owners)!=1:return "OWNER_NOT_WITNESSED"
    i,=owners
    block=raw[pkgs[i].end():pkgs[i+1].start() if i+1<len(pkgs) else len(raw)]
    desc=re.findall(r"(?m)^[ \t]*metadata: [^\n]*?\bdescription=([^\r\n]*)\r?$",block)
    if len(desc)!=1:return "SHOW_NOT_WITNESSED"
    n={tag.strip() for tag in desc[0].split(",")[1:]}&LABELS
    if not n:return "EPISODE_LABEL_MISSING"
    if len(n)>1:return "EPISODE_LABEL_AMBIGUOUS"
    if label not in n:return "DIFFERENT_AUTHORED_EPISODE"
    if sample.active is not True:return "SESSION_NOT_ACTIVE"
    if sample.record_tag is None:return "SESSION_TAG_MISSING"
    bad=[a for a,b in (("POSITION",sample.position),("UPDATE",sample.updated),("RATE",sample.speed)) if b is None]
    if len(bad)>1:return "MULTIPLE_PUBLICATION_FIELDS_MISSING"
    if bad:return bad[0]+"_MISSING"
    return "SAME_EPISODE_SAMPLE" if vod["observed_episode"](raw,label,proof) is not None else "COMPOSITION_UNWITNESSED"

def render(j,clip):
    """Same authored audio and encoder as ordinary RTMP; no other URL/output."""
    output=clip.parent/"atlas-http.flv"
    need(clip.name=="atlas.flv" and clip.is_file() and clip.resolve()==clip and not os.path.lexists(output),
         "P04_TRANSPORT_CONTROL_SOURCE")
    argv=j["sender_argv"](clip,15151)
    need(argv[-5:-1]==["-flvflags","no_duration_filesize","-listen","1"] and
         argv.count("-re")==1 and argv[-1]==j["origin"](15151),"P04_TRANSPORT_CONTROL_ENCODER")
    args=[part for part in argv[:-3] if part!="-re"]+["-n",str(output)]
    try:
        status=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,timeout=10,check=False)
        need(status.returncode==0 and output.is_file() and output.resolve()==output and
             32_000<=output.stat().st_size<=2_000_000,"P04_TRANSPORT_CONTROL_ENCODER")
        data=output.read_bytes()
    except (OSError,subprocess.SubprocessError):
        raise ValueError("P04_TRANSPORT_CONTROL_ENCODER") from None
    need(data[:3]==b"FLV" and len(data)<=2_000_000,"P04_TRANSPORT_CONTROL_ENCODER")
    return data
