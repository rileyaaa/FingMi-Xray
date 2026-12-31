"""Ordinary TV remote acceptance for the one synthetic V09 family; never runs itself."""
from pathlib import Path
import re
import runpy
import socket
import time
import xml.etree.ElementTree as ET

F=runpy.run_path(str(Path(__file__).resolve().with_name("fixture.py")))
PKG="com.fongmi.android.tv"
WINDOW=re.compile(r"\s*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 "
                  r"com\.fongmi\.android\.tv/(?:com\.fongmi\.android\.tv)?"
                  r"\.ui\.activity\.(HomeActivity|SearchActivity|CollectActivity|VideoActivity)\}\s*")
BOX=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]")
KEYS=frozenset(("DPAD_CENTER","DPAD_UP","DPAD_DOWN","DPAD_LEFT","DPAD_RIGHT","BACK"))
FROZEN=("V09_COLLIDING_CARDS","V09_DELAYED_DETAIL","V09_REOPEN_SAME_SITE","V09_DELAYED_SEARCH","V09_NORMAL_EXIT")
FRAME_REFUSALS=frozenset((
    "V09_SNAPSHOT_ACTIVITY_UNWITNESSED","V09_SNAPSHOT_XML_UNWITNESSED",
    "V09_SNAPSHOT_TREE_UNWITNESSED","V09_SNAPSHOT_OWNER_CHANGED",
    "V09_COLLECT_TITLE_UNWITNESSED","V09_COLLECT_PAGER_UNWITNESSED",
    "V09_COLLECT_BADGE_UNWITNESSED","V09_COLLECT_CARD_UNWITNESSED",
    "V09_COLLECT_CARD_TITLE_UNWITNESSED","V09_COLLECT_CARD_COUNT_UNWITNESSED",
    "V09_COLLECT_FOCUS_UNWITNESSED","V09_FRAME_OWNER_UNWITNESSED",
    "V09_FRAME_CONTENT_UNWITNESSED",
    "V09_DETAIL_TITLE_UNWITNESSED","V09_DETAIL_SITE_UNWITNESSED",
    "V09_DETAIL_ACTOR_UNWITNESSED","V09_DETAIL_DIRECTOR_UNWITNESSED",
    "V09_DETAIL_LIST_UNWITNESSED","V09_DETAIL_EPISODES_UNWITNESSED"))
need=F["need"]


def shown(n):
    return n.get("visible-to-user","true")=="true" and bounds(n) is not None

def ident(n):
    s=n.get("resource-id","")
    return s[len(PKG)+4:] if s.startswith(PKG+":id/") else ""

def bounds(n):
    m=BOX.fullmatch(n.get("bounds",""))
    if not m:return None
    a,b,c,d=map(int,m.groups())
    return (a,b,c,d) if 0<=a<c<=4096 and 0<=b<d<=4096 else None

def one(it):
    seq=tuple(it)
    return seq[0] if len(seq)==1 else None

def resource(nodes,id):
    return one(n for n in nodes if ident(n)==id and shown(n))

def named(n):
    return n.get("text","").strip()

def children(n):
    return tuple(x for x in n.iter("node") if x is not n and shown(x))

def focusable(n):
    return n.get("enabled")=="true" and n.get("focusable")=="true"

def locally_scoped(nodes):
    return len(nodes)<=1400 and all(n.get("package","") in ("",PKG) for n in nodes if shown(n))

def shapes(nodes):
    if not locally_scoped(nodes):return None
    edit=resource(nodes,"keyword")
    keyboard=resource(nodes,"keyboard")
    if edit is None or keyboard is None or not focusable(edit):return None
    row=children(keyboard)
    icons=sorted((n for n in row if ident(n)=="icon" and focusable(n) and n.get("clickable")=="true"),
                 key=lambda n:bounds(n)[0])
    if len(icons)!=7:return None
    bb=[bounds(n) for n in icons]
    if len({(b[1],b[3]) for b in bb})!=1 or any(a[2]>b[0] for a,b in zip(bb,bb[1:])):return None
    keys={name:resource_by_text(row,"text",name) for name in F["QUERIES"]}
    if any(n is None or not focusable(n) or n.get("clickable")!="true" or bounds(n)[1]<bb[0][3]
           for n in keys.values()):return None
    roles=[(n,"ICON"+str(i)) for i,n in enumerate(icons)]
    roles.extend((n,k) for k,n in keys.items())
    # Remaining real letter keys are valid intermediate DPAD stops.
    roles.extend((n,"TEXT_"+named(n)) for n in row if ident(n)=="text" and len(named(n))==1
                  and named(n).isascii() and named(n).isalnum() and named(n) not in keys and focusable(n))
    if len({role for _,role in roles})!=len(roles):return None
    found=one(role for n,role in roles if n.get("focused")=="true")
    if found is None:
        # CustomSearchView overrides isFocused(); trust an exposed concrete keyboard item first.
        if edit.get("focused")!="true" or any(n is not edit and n.get("focused")=="true" for n in nodes):return None
        found="EDIT"
    return named(edit),found,tuple((role,bounds(n)) for n,role in roles)

def resource_by_text(nodes,id,text):
    return one(n for n in nodes if ident(n)==id and named(n)==text and shown(n))


def advance(roles,current,target):
    if current==target:return None
    if current=="EDIT":return "DPAD_DOWN","ICONS"
    here=roles.get(current);there=roles.get(target)
    if not here or not there:return None
    if here[1]==there[1]:
        sign=1 if there[0]>here[0] else -1
        options=sorted(((box[0]-here[0])*sign,name) for name,box in roles.items()
                       if box[1]==here[1] and (box[0]-here[0])*sign>0)
        if not options or len(options)>1 and options[0][0]==options[1][0]:return None
        return ("DPAD_RIGHT" if sign==1 else "DPAD_LEFT"),options[0][1]
    sign=1 if there[1]>here[1] else -1
    options=sorted(((box[1]-here[1])*sign,abs(box[0]-here[0]),name) for name,box in roles.items()
                   if (box[1]-here[1])*sign>0 and min(box[2],here[2])>max(box[0],here[0]))
    if not options or len(options)>1 and options[0][:2]==options[1][:2]:return None
    return ("DPAD_DOWN" if sign==1 else "DPAD_UP"),options[0][2]


class Normal:
    def __init__(self,tv,vod,pid,deadline):
        self.tv,self.vod,self.pid,self.deadline=tv,vod,pid,deadline
        self.frame_refusal=None
    def miss(self,reason):
        if reason in FRAME_REFUSALS:self.frame_refusal=reason
        return None
    def reserve(self,n=0):
        need(time.monotonic()+24+n<self.deadline,"V09_TIME_BUDGET")
    def until(self,fn,label,seconds=8):
        def limited():
            self.reserve()
            return fn()
        return self.tv["wait"](limited,label,min(seconds,max(.1,self.deadline-time.monotonic()-24)))
    def token(self):
        self.reserve(6)
        sh=self.tv["shell"]
        if sh("pidof",PKG,timeout=2)!=str(self.pid):return None
        rows=[line for line in sh("dumpsys","window",timeout=4).splitlines() if line.lstrip().startswith("mCurrentFocus=")]
        m=WINDOW.fullmatch(rows[0]) if len(rows)==1 else None
        return (m[2],m[1]) if m else None
    def snap(self,activity):
        token=self.token()
        if token is None or token[0]!=activity:return self.miss("V09_SNAPSHOT_ACTIVITY_UNWITNESSED")
        self.reserve(17)
        # No retained dump or content in output. A blocked or changing UI means not witnessed.
        path="/data/local/tmp/fm593-v09-"+str(time.monotonic_ns())+".xml"
        cmd=(f"""umask 077; f={path}; trap 'rm -f -- "$f"' EXIT; """+
             """trap 'exit 1' HUP INT TERM; uiautomator dump "$f" >/dev/null && cat -- "$f" """)
        try:ans=self.tv["shell"]("sh","-c",cmd,timeout=11,check=False)
        except self.tv.get("Stop",ValueError) as error:
            if str(error)=="ADB_SHELL_TIMEOUT":
                raise ValueError("V09_SNAPSHOT_ADB_TIMEOUT") from None
            raise
        body=ans.stdout.strip()
        if ans.returncode or len(body)>180000 or not body.endswith("</hierarchy>") or "<!" in body:
            return self.miss("V09_SNAPSHOT_XML_UNWITNESSED")
        try:tree=ET.fromstring(body)
        except ET.ParseError:return self.miss("V09_SNAPSHOT_XML_UNWITNESSED")
        nodes=tuple(tree.iter("node"))
        if tree.tag!="hierarchy" or not locally_scoped(nodes):
            return self.miss("V09_SNAPSHOT_TREE_UNWITNESSED")
        if self.token()!=token:return self.miss("V09_SNAPSHOT_OWNER_CHANGED")
        return token[1],nodes
    def key(self,activity,window,key):
        self.reserve(4)
        need(self.token()==(activity,window) and key in KEYS,"V09_KEY_OWNER")
        ans=self.tv["shell"]("input","dpad","keyevent","KEYCODE_"+key,timeout=4,check=False)
        need(not ans.returncode and not ans.stdout.strip(),"V09_KEY_NOT_ACKNOWLEDGED")
    def editor(self):
        r=self.snap("SearchActivity")
        if r and (s:=shapes(r[1])):return r[0],s
        return None
    def choose_key(self,target,value):
        win,s=self.until(self.editor,"V09_KEYBOARD_NOT_WITNESSED")
        for _ in range(11):
            text,focus,positions=s
            need(text==value or text in ("Keywords…","關鍵字…","关键字…","") and value=="","V09_EDITOR_TEXT_CHANGED")
            if focus==target:
                need(self.editor()==(win,s),"V09_KEY_FOCUS_CHANGED")
                self.key("SearchActivity",win,"DPAD_CENTER")
                return
            path=advance(dict(positions),focus,target)
            need(path is not None,"V09_KEYBOARD_ROUTE")
            key,wanted=path
            self.key("SearchActivity",win,key)
            def moved():
                r=self.editor()
                return (r[1] if r and r[0]==win and
                        (r[1][1]==wanted or wanted=="ICONS" and r[1][1].startswith("ICON")) else None)
            s=self.until(moved,"V09_KEYBOARD_FOCUS_NOT_WITNESSED",3)
        raise ValueError("V09_KEYBOARD_ROUTE")
    def query(self,old,new):
        need(new in F["QUERIES"] and (old=="" or old in F["QUERIES"]) and old!=new,"V09_QUERY_SCOPE")
        if old:self.choose_key("ICON3",old)
        self.choose_key(new,"")
        self.choose_key("ICON4",new)
        return self.until(lambda:(t[1] if (t:=self.token()) and t[0]=="CollectActivity" else None),
                          "V09_COLLECT_NOT_FOCUSED")
    def home_search(self,journal):
        def home():
            r=self.snap("HomeActivity")
            if r and (s:=self.vod["home_state"](r[1],source=F["SITES"][0])):return r[0],s
            return None
        self.until(lambda:journal.sent("home"),"V09_CONFIG_HOME_BODY_MISSING",14)
        win,state=self.until(home,"V09_HOME_SEARCH_NOT_FOUND",14)
        for _ in range(8):
            need(state.focus is not None and "search" in state.roles,"V09_HOME_FOCUS_NOT_WITNESSED")
            if state.focus=="search":
                need(home()==(win,state),"V09_HOME_FOCUS_CHANGED")
                self.key("HomeActivity",win,"DPAD_CENTER")
                return
            if state.focus=="title":key="DPAD_DOWN";wanted=state.roles[0]
            else:
                start=state.roles.index(state.focus);last=state.roles.index("search")
                sign=1 if last>start else -1;wanted=state.roles[start+sign]
                key="DPAD_RIGHT" if sign>0 else "DPAD_LEFT"
            self.key("HomeActivity",win,key)
            state=self.until(lambda:(r[1] if (r:=home()) and r[0]==win and r[1].focus==wanted else None),
                             "V09_HOME_DIRECTION_NOT_WITNESSED",4)
        raise ValueError("V09_HOME_SEARCH_NOT_FOUND")
    def collect(self,q,cards):
        r=self.snap("CollectActivity")
        if r is None:return None
        win,nodes=r
        title=resource(nodes,"result");pager=resource(nodes,"pager")
        if title is None or named(title) not in (
                f"Search results for {q}",f"「{q}」的搜尋結果",f"“{q}”的搜索结果"):
            return self.miss("V09_COLLECT_TITLE_UNWITNESSED")
        if pager is None:return self.miss("V09_COLLECT_PAGER_UNWITNESSED")
        rows=children(pager)
        seen=[];anchors={}
        for site in F["SITES"]:
            badge=resource_by_text(rows,"site",site)
            if badge is None:return self.miss("V09_COLLECT_BADGE_UNWITNESSED")
            card=one(n for n in rows if ident(n)=="" and focusable(n) and n.get("clickable")=="true"
                     and badge in children(n) and len([b for b in children(n) if ident(b)=="site"])==1)
            if card is None:return self.miss("V09_COLLECT_CARD_UNWITNESSED")
            label=resource(children(card),"name")
            if label is None or named(label)!=cards:return self.miss("V09_COLLECT_CARD_TITLE_UNWITNESSED")
            seen.append((site,named(label)))
            anchors[site]=card
        # Reject unexpected or double provider results; this catalogue has exactly two.
        if len([n for n in rows if ident(n)=="site"])!=2:
            return self.miss("V09_COLLECT_CARD_COUNT_UNWITNESSED")
        focus=one(n for n in nodes if n.get("focused")=="true" and focusable(n))
        which=next((k for k,n in anchors.items() if n is focus),None)
        if which is None and all_tab_root(nodes, pager, focus):which="ALL"
        if which is None:return self.miss("V09_COLLECT_FOCUS_UNWITNESSED")
        return win,tuple(seen),which,tuple((k,bounds(n)) for k,n in anchors.items())
    def select_card(self,site):
        start=self.until(lambda:self.collect("A",F["SAME_TITLE"]),"V09_CARD_LIST_NOT_WITNESSED")
        win,cards,focus,boxes=start
        if focus=="ALL":
            self.key("CollectActivity",win,"DPAD_DOWN")
            start=self.until(lambda:(r if (r:=self.collect("A",F["SAME_TITLE"])) and
                            r[:2]==(win,cards) and r[2] in F["SITES"] else None),"V09_CARD_FOCUS",4)
            focus=start[2]
        if focus!=site:
            table=dict(boxes)
            need(table[focus][1]==table[site][1] and table[focus][0]!=table[site][0],"V09_CARD_NEIGHBOR")
            self.key("CollectActivity",win,"DPAD_RIGHT" if table[focus][0]<table[site][0] else "DPAD_LEFT")
            start=self.until(lambda:(r if (r:=self.collect("A",F["SAME_TITLE"])) and
                             r[:2]==(win,cards) and r[2]==site else None),"V09_CARD_FOCUS",4)
        need(self.collect("A",F["SAME_TITLE"])==start,"V09_CARD_CHANGED")
        self.key("CollectActivity",win,"DPAD_CENTER")
        return self.until(lambda:(t[1] if (t:=self.token()) and t[0]=="VideoActivity" else None),"V09_DETAIL_WINDOW")
    def detail(self,kind):
        expected=F["DETAILS"][kind]
        if not (r:=self.snap("VideoActivity")):return None
        win,nodes=r
        a=resource(nodes,"name");src=resource(nodes,"site");ep=resource(nodes,"episode")
        site=F["SITES"][1 if kind=="south" else 0]
        if any(n is None for n in (a,src,ep)) or named(a)!=expected[0] or seen_site(named(src),site) is False:return None
        # The row must expose every authored episode, and no competing text.
        actual=tuple(named(n) for n in sorted(children(ep),key=lambda n:bounds(n)[0])
                     if ident(n) in ("text","name") and named(n))
        return (win,(expected[0],site,actual)) if actual==expected[2] else None
    def synopsis(self,kind,win):
        r=self.snap("VideoActivity")
        need(r is not None and r[0]==win,"V09_SYNOPSIS_OWNER")
        video=resource(r[1],"video");btn=resource(r[1],"content")
        need(video is not None and btn is not None and focusable(btn),"V09_SYNOPSIS_ACTION")
        focus=one(n for n in r[1] if n.get("focused")=="true" and focusable(n))
        if focus is video:
            self.key("VideoActivity",win,"DPAD_RIGHT") # activity_video.xml nextFocusRight=content
        else:need(focus is btn,"V09_SYNOPSIS_FOCUS")
        def owned_action():
            got=self.snap("VideoActivity")
            if got and got[0]==win:
                n=resource(got[1],"content")
                return n is not None and n.get("focused")=="true" and n.get("clickable")=="true"
            return None
        self.until(owned_action,"V09_SYNOPSIS_FOCUS",5)
        self.key("VideoActivity",win,"DPAD_CENTER")
        def read():
            info=self.snap("VideoActivity")
            if info and info[0]!=win:
                container=resource(info[1],"tv_synopsis_scroll")
                note=resource_by_text(children(container),"text",F["DETAILS"][kind][1]) if container is not None else None
                if note is not None:return info[0]
            return None
        dialog=self.until(read,"V09_SYNOPSIS_NOT_WITNESSED",6)
        need(read()==dialog,"V09_SYNOPSIS_CHANGED")
        self.key("VideoActivity",dialog,"BACK")
        return self.until(lambda:self.token()==("VideoActivity",win),"V09_SYNOPSIS_CLOSE",6)
    def pair(self,reader,*,win,stage,data):
        matched=False
        def get():
            nonlocal matched
            matched=False
            self.frame_refusal=None
            r=reader()
            if not r:return None
            if r[0]!=win:return self.miss("V09_FRAME_OWNER_UNWITNESSED")
            if r[1]!=data:return self.miss("V09_FRAME_CONTENT_UNWITNESSED")
            matched=True
            return F["Shot"](self.pid,win,stage,r[1],time.monotonic())
        def observe(label,seconds):
            nonlocal matched
            matched=False
            try:return self.until(get,label,seconds)
            except (self.tv.get("Stop",ValueError),ValueError) as error:
                # Capture an enumerated last rejected normal observation only.
                # Unrelated, device and budget errors keep their original path.
                # capped_tv rejects even a matching snapshot if the observation
                # completes outside its deadline. Never consume it as evidence.
                if str(error)==label and matched:
                    raise ValueError(label+"_MATCH_AFTER_DEADLINE") from None
                if str(error)==label and self.frame_refusal in FRAME_REFUSALS:
                    raise ValueError(self.frame_refusal) from None
                raise
        a=observe("V09_FIRST_FRAME",8)
        time.sleep(.18)
        b=observe("V09_SECOND_FRAME",5)
        need(F["pair"](a,b,self.pid,win,stage,data),"V09_FRAME_PAIR")
        return a,b


def all_tab_root(nodes,pager,focus):
    # CollectAdapter binds the `text` root with setOnClickListener(null).
    # API 30 still exposes clickable=true. It's a tab for DOWN navigation,
    # not an actionable card or evidence of an installed click listener.
    if (focus is None or focus.get("package")!=PKG or ident(focus)!="text"
            or named(focus) not in ("All","全部")):
        return False
    panel=bounds(pager)
    b=bounds(focus)
    if b is None or panel is None or b[3]>panel[1] or focus in children(pager):
        return False
    header=one(n for n in nodes if n.get("package")==PKG and ident(n)=="recycler" and shown(n)
               and n not in children(pager) and focus in children(n)
               and (h:=bounds(n))[0]<=b[0]<b[2]<=h[2] and
               h[1]<=b[1]<b[3]<=h[3]<=panel[1])
    return header is not None


def seen_site(text,value):
    return text in {value,"Site: "+value,"Source: "+value,"站源："+value,"站源: "+value,"來源："+value,"来源："+value}

def start_config(tv,origin,j):
    address=origin+F["CONFIG"]
    tv["settings"]();tv["open_option"]("vod")
    field=tv["playlist_entry"]("V09_CONFIG_BEFORE")
    need(field.get("text","") in ("","Please enter the config…","請輸入配置…","请输入配置…"),"V09_CONFIG_NOT_FRESH")
    tv["tap"](field)
    tv["shell"]("input","text","h");tv["shell"]("input","text",address[7:])
    need(tv["playlist_entry"]("V09_CONFIG_AFTER").get("text")==address,"V09_CONFIG_INVALID")
    tv["open_option"]("positive")
    tv["wait"](lambda:j.sent("config"),"V09_CONFIG_GET",12)
    tv["key"]("BACK")


def trial(d,j,report):
    def seen(which,win,expected):
        return d.pair(lambda:d.collect(which,expected),win=win,stage="COLLECT",
                      data=tuple((s,expected) for s in F["SITES"]))
    d.home_search(j)
    allwin=d.query("","A")
    d.until(lambda:j.sent("north_card") and j.sent("south_card"),"V09_TWO_SEARCH_BODIES")
    seen("A",allwin,F["SAME_TITLE"])
    report(FROZEN[0])
    north,south=F["SITES"]
    old=d.select_card(north)
    d.until(lambda:j.started("north_old") and not j.sent("north_old"),"V09_OLD_DETAIL_NOT_HELD",5)
    d.key("VideoActivity",old,"BACK")
    d.until(lambda:d.token()==("CollectActivity",allwin),"V09_CANCEL_DETAIL",5)
    new=d.select_card(south)
    need(new!=old,"V09_DETAIL_OWNER_REUSED")
    d.until(lambda:j.sent("south_detail"),"V09_DETAIL_NEW_BODY_MISSING",7)
    info=F["DETAILS"]["south"]
    data=(info[0],south,info[2])
    pair=d.pair(lambda:d.detail("south"),win=new,stage="DETAIL",data=data)
    fields=dict(pid=d.pid,window=new,stage="DETAIL",data=data)
    j.release_after("north_old",*pair,**fields,fresh=("south_detail",))
    late=d.until(lambda:(end if (end:=j.ended("north_old")) and time.monotonic()-end[1]>=.70 else None),
                 "V09_DETAIL_LATE_DELIVERY_NOT_WITNESSED",4)
    need(late[0]=="BODY_AFTER_GATE","V09_DETAIL_LATE_DELIVERY_NOT_WITNESSED")
    pair=d.pair(lambda:d.detail("south"),win=new,stage="DETAIL",data=data)
    need(j.still("north_old",*pair,**fields),"V09_DETAIL_STILL_NOT_WITNESSED")
    d.synopsis("south",new)
    report(FROZEN[1])
    d.key("VideoActivity",new,"BACK")
    d.until(lambda:d.token()==("CollectActivity",allwin),"V09_BACK_TO_RESULTS",5)
    reopened=d.select_card(north)
    need(reopened not in (new,old),"V09_REOPEN_OWNER_REUSED")
    info=F["DETAILS"]["reopen"]
    d.until(lambda:j.sent("north_reopen"),"V09_REOPEN_BODY_MISSING",6)
    d.pair(lambda:d.detail("reopen"),win=reopened,stage="DETAIL",data=(info[0],north,info[2]))
    d.synopsis("reopen",reopened)
    report(FROZEN[2])
    d.key("VideoActivity",reopened,"BACK")
    d.until(lambda:d.token()==("CollectActivity",allwin),"V09_RESULTS_NOT_RESTORED",5)
    d.key("CollectActivity",allwin,"BACK")
    late_search(d,j,report,initial="A",previous=allwin)


def late_search(d,j,report,*,initial="",previous=None,select_new=None):
    # A clean result-tail can start from the normal Search UI with an empty
    # editor. The broad trial enters the same sequence after leaving query A.
    def current():
        return d.pair(lambda:d.collect("C",F["NEW_CARD"]),win=newsearch,stage="COLLECT",
                      data=fields["data"])
    oldsearch=d.query(initial,"B")
    d.until(lambda:j.started("query_old") and j.sent("north_old_card"),"V09_SEARCH_NOT_HELD",6)
    j.require_held("query_old")
    d.key("CollectActivity",oldsearch,"BACK")
    newsearch=d.query("B","C") if select_new is None else select_new(d,j)
    need(newsearch not in (oldsearch,previous),"V09_QUERY_OWNER_REUSED")
    j.require_held("query_old")
    fields=dict(pid=d.pid,window=newsearch,stage="COLLECT",
                data=tuple((s,F["NEW_CARD"]) for s in F["SITES"]))
    d.until(lambda:j.sent("north_new") and j.sent("south_new"),"V09_SEARCH_NEW_BODY_MISSING",7)
    j.release_after("query_old",*current(),**fields,fresh=("north_new","south_new"))
    late=d.until(lambda:(end if (end:=j.ended("query_old")) and time.monotonic()-end[1]>=.70 else None),
                 "V09_SEARCH_LATE_DELIVERY_NOT_WITNESSED",4)
    need(late[0]=="BODY_AFTER_GATE","V09_SEARCH_LATE_DELIVERY_NOT_WITNESSED")
    need(j.still("query_old",*current(),**fields),"V09_SEARCH_STILL_NOT_WITNESSED")
    report(FROZEN[3])
    d.key("CollectActivity",newsearch,"BACK")
    _,search=d.until(lambda:(t if (t:=d.token()) and t[0]=="SearchActivity" else None),"V09_SEARCH_BACK")
    d.key("SearchActivity",search,"BACK")
    d.until(lambda:(t if (t:=d.token()) and t[0]=="HomeActivity" else None),"V09_HOME_BACK")


def run(tv,vod,scope,report,*,deadline):
    return _run(tv,vod,scope,report,deadline=deadline,tail=False)


def run_tail(tv,vod,scope,report,*,deadline):
    # Separate milestone: only new, isolated B→C and normal return evidence.
    # An external caller must give it a distinct receipt scope from the full case.
    return _run(tv,vod,scope,report,deadline=deadline,tail=True)


def _run(tv,vod,scope,report,*,deadline,tail,recent=None):
    name="V09_RECENT_TAIL" if tail and recent is not None else ("V09_TAIL" if tail else "V09")
    need((recent is None or tail and callable(recent)) and
         type(scope) is tuple and len(scope)==6 and scope[:4]==(name,"arm64-v8a",30,"1")
         and type(scope[2]) is int and scope[4] is True and scope[5] is True
         and type(deadline) is float and {n for _,n in socket.if_nameindex()}=={"lo"}
         and 380<=deadline-time.monotonic()<=1120,"V09_SCOPE_NOT_RUN")
    sh=tv["shell"];adb=tv["adb"]
    need(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and
         sh("getprop","ro.build.version.sdk",timeout=3)=="30","V09_ENVIRONMENT_NOT_RUN")
    before=adb("reverse","--list",timeout=4)
    try:
        with F["catalog"](vod["synthetic_poster"](),seed_search=recent is not None) as (origin,journal):
            need(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) is not None,"V09_CATALOG_NOT_LOOPBACK")
            port="tcp:"+origin.rsplit(":",1)[1]
            adb("reverse","--no-rebind",port,port,timeout=5)
            try:
                pid=sh("pidof",PKG,timeout=3)
                need(re.fullmatch(r"[1-9][0-9]{0,7}",pid) is not None,"V09_APP_PID")
                start_config(tv,origin,journal)
                driver=Normal(tv,vod,int(pid),deadline)
                if tail:
                    driver.home_search(journal)
                    (recent if recent is not None else late_search)(driver,journal,report)
                else:
                    trial(driver,journal,report)
            finally:
                adb("reverse","--remove",port,timeout=5,check=False)
    finally:
        need(adb("reverse","--list",timeout=4)==before,"V09_REVERSE_RESTORE")
    report(FROZEN[4])
    return True
