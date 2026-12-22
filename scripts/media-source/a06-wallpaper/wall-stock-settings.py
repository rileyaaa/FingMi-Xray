"""Stock TV Settings wallpaper input adapter; receives already approved observer and capture."""
from pathlib import Path
from runpy import run_path
import re,time
D=Path(__file__).resolve().parent
S=run_path(str(D/"wall-journey.py"))
PKG="com.fongmi.android.tv"
PAT=r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})(/a[.]gif|/b-invalid|/c[.]png)"
HINTS={"","Please enter the config…","請輸入配置…","请输入配置…"}
FAILS=("Configuration get failed","配置取得失敗","配置取得失败")
PREFIX=PKG+":id/"

def need(ok,why):
    if not ok:raise ValueError(why)

def synthetic_port(url,path):
    m=re.fullmatch(PAT,url) if type(url) is str else None
    need(m is not None and m[2]==path and 1024<=int(m[1])<=65535,"A06_WALL_SETTINGS_SOURCE_SCOPE")
    return int(m[1])

def notified(raw,pid):
    # Exact Android11 active toast section. Standard queued notice, not a
    # statement that text was visible. Never emit exceptional source strings.
    if type(raw) is not str or not 0<len(raw)<=512000 or type(pid) is not str or not re.fullmatch(r"[1-9][0-9]{0,9}",pid):
        return False
    lines=raw.splitlines()
    hits=[i for i,x in enumerate(lines) if x=="  Toast Queue:"]
    if len(hits)!=1 or hits[0]==0 or lines[hits[0]-1]!="Current Notification Manager state:":return False
    start=end=hits[0]+1
    while end<len(lines) and lines[end].strip():end+=1
    if end==len(lines):return False
    payload="\n".join(lines[start:end]); possible="|".join(map(re.escape,FAILS))
    m=re.findall(r"(?m)^ {4}TextToastRecord\{[a-f0-9]+ "+pid+":"+re.escape(PKG)+
        r"/u0a[0-9]+ token=[^\r\n]{1,160}? text=(?:"+possible+
        r")(?:(?:\\n|\n)[^\r\n]{1,250})? duration=1\}[ \t]*$",payload)
    return len(m)==1

class Ordinary:
    def __init__(self,driver,*,pid,home_token,photo,clean,route_clear,ms,contract=None,sleep=time.sleep):
        # The hosted launcher passes its own pinned journey module instance;
        # exact dataclass identity must not be mixed across two runpy loads.
        self.contract=S if contract is None else contract
        need(self.contract["STEPS"]==S["STEPS"] and self.contract["E"]==S["E"],"A06_WALL_CONTRACT_SCOPE")
        self.d,self.pid,self.home_token=driver,pid,home_token
        self.photo,self.clean,self.route_clear=photo,clean,route_clear
        self.ms,self.sleep=ms,sleep
        self.previous=[];self.port=None;self.last_home=None

    def wait(self,predicate,cut):
        while self.ms()<cut:
            got=predicate()
            if got and self.ms()<cut:return got
            self.sleep(.16)
        return None

    def settings(self):
        self.d.home_settings()
        return self.d.screen("SettingActivity")

    def normal_settings_save(self,source,path):
        port=synthetic_port(source,path)
        need(self.port is None or self.port==port,"A06_WALL_SETTINGS_ORIGIN_CHANGED")
        need(len(self.previous)<3 and path==S["E"][len(self.previous)][0],
             "A06_WALL_SETTINGS_STAGE_ORDER")
        self.port=port
        outer=self.settings()
        if path=="/b-invalid":
            need(not notified(self.d.sh("dumpsys","notification",timeout=4),self.pid),
                 "A06_WALL_ERROR_ALREADY_QUEUED")
        self.d.choose(lambda n:n.get("resource-id")==PREFIX+"wall","SettingActivity",anchor=outer)
        opened=self.d.wait(self.d.editor_view,"A06_WALL_EDITOR_UNWITNESSED",18)
        need(opened[0]!=outer,"A06_WALL_EDITOR_OWNER")
        field=self.d.editor_focus(opened)
        token,node=field
        need(token==opened[0] and node.get("resource-id")==PREFIX+"text" and
             node.get("class")=="android.widget.EditText" and node.get("focused")=="true","A06_WALL_EDITOR_OWNER")
        old=node.get("text","")
        need(old in HINTS or old in self.previous,"A06_WALL_EDITOR_UNAUTHORED_VALUE")
        def same(expected):
            hit=self.d.editor_view()
            return bool(hit and hit[0]==token and hit[1].get("focused")=="true" and
                        (hit[1].get("text","") in HINTS if expected=="" else hit[1].get("text","")==expected))
        if old not in HINTS:
            need(self.d.owns(PKG,"SettingActivity")==token,"A06_WALL_EDITOR_OWNER")
            self.d.sh("input","keyboard","keyevent","KEYCODE_MOVE_END",*(["KEYCODE_DEL"]*len(old)),timeout=8)
        need(same(""),"A06_WALL_EDITOR_EMPTY")
        self.d.sh("input","text","h",timeout=5)
        need(same("http://"),"A06_WALL_EDITOR_SCHEME")
        self.d.sh("input","text",source[7:],timeout=8)
        need(same(source),"A06_WALL_EDITOR_URL_NOT_WITNESSED")
        sent=[]
        self.d.confirm_source(token,source,lambda:sent.append(self.ms()))
        need(len(sent)==1 and sent[0]<=self.ms(),"A06_WALL_SETTINGS_SAVE_NOT_ACKED")
        self.previous.append(source)
        return self.contract["Ack"](path,sent[0],self.ms(),True)

    def normal_error_notification(self,ack,complete,cut):
        if ack.path!="/b-invalid":return None
        def owned_error():
            if self.d.sh("pidof",PKG,timeout=3)!=self.pid:return None
            value=notified(self.d.sh("dumpsys","notification",timeout=4),self.pid)
            t=self.ms()
            return t if (value and complete<=t<cut and
                         self.d.sh("pidof",PKG,timeout=3)==self.pid) else None
        return self.wait(owned_error,cut)

    def normal_wall_home_frames(self,cut,gate):
        # Config dialog disappeared before this point; wait for the regular
        # Settings surface (not a progress Dialog) before the single Back.
        def settings_done():
            sample=self.d.snapshot(PKG,"SettingActivity")
            if sample is None:return None
            tile=tuple(n for n in sample.nodes if n.get("resource-id")==PREFIX+"wall" and n.get("enabled")=="true")
            editor=tuple(n for n in sample.nodes if n.get("resource-id")==PREFIX+"positive")
            return sample.owner if len(tile)==1 and not editor and sample.owner==self.d.owns(PKG,"SettingActivity") else None
        a=self.wait(settings_done,min(cut-1000,self.ms()+6500))
        need(a is not None,"A06_WALL_SETTINGS_NORMAL_RETURN_UNWITNESSED")
        self.d.key(a,"BACK")
        initial=self.wait(self.home_token,min(cut-500,self.ms()+6500))
        need(type(initial) is tuple and len(initial)==2 and type(initial[1]) is tuple,
             "A06_WALL_HOME_FRAME_OWNER")
        owner,shape=initial
        frames=[]
        start=self.ms()
        while len(frames)<4 and self.ms()+400<cut and self.ms()-start<=3600:
            need(self.home_token()==initial,"A06_WALL_HOME_FRAME_OWNER")
            shot=self.photo(min(cut,self.ms()+2000))
            at=self.ms()
            need(gate<=at<cut and self.home_token()==initial,"A06_WALL_HOME_FRAME_OWNER")
            frames.append((at,owner,shot))
            kind="alternate_static" if len(self.previous)==3 else "original_motion"
            if S["P"]["ordered"](tuple(frames),owner=owner,gate=gate,geometry=shape,kind=kind):
                self.last_home=owner
                return owner,shape,tuple(frames)
            self.sleep(.31)
        self.last_home=owner
        return owner,shape,tuple(frames)

    def normal_cleanup(self,owner,cut):
        return owner==self.last_home and self.clean(owner,cut) is True

    def own_route_is_clear(self):return self.route_clear() is True
