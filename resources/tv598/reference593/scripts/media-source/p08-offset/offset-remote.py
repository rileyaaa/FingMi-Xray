"""Fixed normal TV D-pad routes for one active single-track Offset sheet."""
from dataclasses import dataclass
import re
import time
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
TITLES=frozenset(("Select subtitle track","選擇字幕","选择字幕"))
SETTINGS=frozenset(("Subtitle settings","字幕設定","字幕设置"))
OFFSET=frozenset(("Subtitle offset","字幕偏移"))
RAIL=("next","prev","parse","player","fingmiXray","decoder","reset","replay","repeat","speed","scale","text",
      "audio","video","danmaku","edition","chapter","disc_menu","opening","ending")
TABS=("tabAppearance","tabAdjust","tabOffset","tabAdvanced")
RESET_TAB=dict(zip(("reset","subtitleResetAdjust","subtitleResetOffset","subtitleResetAdvanced"),TABS,strict=True))
# Stock Leanback PlaybackDialogTab has 1.5 dp strokes. MaterialButtonGroup
# offsets adjacent strokes, so their accessibility rectangles legitimately
# intersect. Bound the exception to this single known row and <= 6 px
# (1.5 dp at up to 4x density); do not infer taps from these rectangles.
TAB_STROKE_MAX=6
TRACK_HEADER=frozenset(("content","translate","search","choose","setting"))
NO_DRAWERS=frozenset(("recycler","channel","scroll","episode","error"))
NO_HIDDEN_OVERLAY=NO_DRAWERS|{"control","action"}
FOCUS=re.compile(r"^\s*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 "+re.escape(PKG)+
                 r"/(?:(?:"+re.escape(PKG)+r")?\.ui\.activity\.)VideoActivity\}\s*$")
BOX=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]")
NUMBER=re.compile(r"([+-])(\d{1,3})[.](\d{3})s")

@dataclass(frozen=True)
class Shape:
    owner: str
    kind: str
    focus: str
    options: tuple
    value: int|None=None

def need(value,code):
    if not value:raise ValueError(code)

def rect(n):
    m=BOX.fullmatch(n.get("bounds",""))
    if m is None:return None
    x,y,x1,y1=map(int,m.groups())
    return (x,y,x1,y1) if 0<=x<x1<=4096 and 0<=y<y1<=4096 else None

def inside(a,b):
    return a is not None and b is not None and a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]

def ident(n):
    q=n.get("resource-id","")
    return q[len(PKG)+4:] if q.startswith(PKG+":id/") else ""

def one(xs):
    v=tuple(xs)
    return v[0] if len(v)==1 else None

def tab_order(options):
    seen=tuple(k for k in TABS if k in options)
    if len(seen) not in (3,4) or seen[:3]!=TABS[:3]:return ()
    boxes=tuple(options[k] for k in seen)
    if any(b[2]-b[0]<24 or b[3]-b[1]<20 or (b[1],b[3])!=(boxes[0][1],boxes[0][3]) for b in boxes):
        return ()
    if any(not (a[0]<b[0] and a[2]<b[2] and a[2]-b[0]<=TAB_STROKE_MAX and
                max(0,a[2]-b[0])*4<min(a[2]-a[0],b[2]-b[0]))
           for a,b in zip(boxes,boxes[1:])):
        return ()
    if any(a[2]>b[0] for a,b in zip(boxes,boxes[2:])):return ()
    return seen

def read(nodes,owner,kind,*,refuse=lambda _:None):
    if not 0<len(nodes)<=1200:return None
    visible=lambda n:n.get("package")==PKG and n.get("visible-to-user","true")=="true" and rect(n) is not None
    allowed=tuple(n for n in nodes if visible(n))
    def named(name,sub=None):
        return one(n for n in allowed if ident(n)==name and
                   (sub is None or n in sub.iter("node")) and n.get("enabled")=="true")
    focus=one(n for n in allowed if n.get("focused")=="true" and n.get("enabled")=="true" and n.get("focusable")=="true")
    if focus is None:
        refuse("INPUT_FOCUS")
        return None
    def entry(n,role):
        if n is None or n.get("enabled")!="true" or n.get("focusable")!="true":return None
        return role,rect(n)
    if kind=="STRIP":
        panel=named("control")
        row=named("action",panel) if panel is not None else None
        if row is None or not inside(rect(panel),rect(row)):return None
        rows=[]
        for id in RAIL:
            actor=named(id,row)
            if actor is not None and actor.get("clickable")=="true" and inside(rect(row),rect(actor)):
                rows.append((actor,id))
        entries=tuple(entry(n,k) for n,k in rows)
        who=one(k for n,k in rows if n is focus)
        if any(q is None for q in entries) or who is None:return None
        ordered=tuple(q[0] for q in sorted(entries,key=lambda x:x[1][0]))
        if ordered!=tuple(i for i in RAIL if i in ordered):return None
        return Shape(owner,kind,who,entries)
    if kind=="TRACK":
        title=named("title");gear=named("setting");stack=named("recycler")
        if title is None or title.get("text") not in TITLES or gear is None or stack is None or not (
                gear.get("content-desc") in SETTINGS and gear.get("clickable")=="true"):return None
        # These are spatial focus neighbours, never activation targets.
        # An unrelated or hidden action cannot stand in for the gear.
        gb,sb=rect(gear),rect(stack)
        if gb[3]>sb[1]:return None
        header=[(gear,"setting")]
        for peer in TRACK_HEADER-{"setting"}:
            found=[n for n in allowed if ident(n)==peer and n.get("enabled")=="true"]
            if not found:continue
            n=one(found)
            if n is None or n.get("clickable")!="true" or n.get("focusable")!="true":return None
            lp,tp,rp,bp=rect(n)
            if bp>sb[1] or min(bp,gb[3])<=max(tp,gb[1]) or not (rp<=gb[0] or gb[2]<=lp):return None
            header.append((n,peer))
        rows=sorted(header,key=lambda x:rect(x[0])[0])
        if any(rect(a[0])[2]>rect(b[0])[0] for a,b in zip(rows,rows[1:])):return None
        for n in allowed:
            if n is not stack and n in stack.iter("node") and n.get("clickable")=="true" and n.get("focusable")=="true" and inside(rect(stack),rect(n)):
                b=rect(n)
                rows.append((n,"ROW_"+str(b[1])+"_"+str(b[0])))
        return shape(owner,kind,focus,rows,entry)
    if kind=="SETTINGS":
        tabs=named("tabGroup")
        if tabs is None or len([n for n in allowed if n.get("text") in SETTINGS])!=1:
            refuse("TITLE_OR_TABS");return None
        # Stock hides Advanced after selecting the only subtitle track.
        # The three primary tabs must still be uniquely observable. A
        # visible, ambiguous optional tab must not lend keyboard ownership.
        rows=[(named(k,tabs),k) for k in TABS[:3]]
        if any(n is None for n,_ in rows):refuse("PRIMARY_TABS");return None
        advanced=[n for n in allowed if ident(n)==TABS[3]]
        if advanced:
            if len(advanced)!=1 or named(TABS[3],tabs) is not advanced[0]:refuse("OPTIONAL_TAB");return None
            rows.append((advanced[0],TABS[3]))
        # Only the exact visible clickable tabs can authorize adjacent keys.
        # Hide/show of the optional Advanced tab is permitted; a rearranged,
        # staggered or overly overlapping primary row is ambiguous.
        if not all(n.get("focusable")=="true" and n.get("clickable")=="true" and
                   inside(rect(tabs),rect(n)) for n,_ in rows) or not tab_order({k:rect(n) for n,k in rows}):
            refuse("TAB_GEOMETRY")
            return None
        active=named("offset")
        value=None
        role=ident(focus)
        if active is None and role in RESET_TAB:
            # Fixed reset views are shown only for the current pane. Stock
            # can hand focus to the next pane's own header reset. Its exact
            # nextFocusDown is the checked tab: recognize it, never click it.
            definite=[n for n in allowed if ident(n) in RESET_TAB]
            reset=named(role)
            if (role=="subtitleResetOffset" or reset is not focus or definite!=[focus]
                    or RESET_TAB[role] not in {k for _,k in rows} or reset.get("clickable")!="true"
                    or rect(reset)[3]>rect(tabs)[1]):refuse("NONOFFSET_HEADER");return None
            rows.append((reset,role))
        if active is not None:
            # No accessible second-track/link or reset from the wrong tab.
            if any(ident(n) in ("secondaryOffset","linkOffsetsRow","linkOffsets","reset",
                                "subtitleResetAdjust","subtitleResetAdvanced") for n in allowed):
                refuse("OFFSET_EXTRA_CONTROL");return None
            primary=named("timeOffset",active)
            slider=named("slider",primary) if primary is not None else None
            amount=named("value",primary) if primary is not None else None
            reset=named("subtitleResetOffset")
            if slider is None or amount is None or reset is None or slider.get("content-desc") not in OFFSET or not (
                    reset.get("clickable")=="true" and inside(rect(primary),rect(slider)) and inside(rect(primary),rect(amount))):
                refuse("OFFSET_CONTROL");return None
            m=NUMBER.fullmatch(amount.get("text",""))
            if m is None:refuse("OFFSET_VALUE");return None
            value=(int(m[2])*1000+int(m[3]))*(1 if m[1]=="+" else -1)
            upper=[n for n in allowed if n.get("enabled")=="true" and n.get("focusable")=="true" and
                   rect(n)[3]<=rect(tabs)[1]]
            if len(upper)!=1 or upper[0] is not reset:refuse("OFFSET_HEADER");return None
            rows.extend(((slider,"slider"),(reset,"subtitleResetOffset")))
        result=shape(owner,kind,focus,rows,entry,value)
        if result is None:refuse("FOCUS_ROLE")
        return result
    return None

def shape(owner,kind,focus,rows,entry,value=None):
    choices=tuple(entry(n,k) for n,k in rows)
    who=one(k for n,k in rows if n is focus)
    if any(q is None for q in choices) or who is None:return None
    if len({q[0] for q in choices})!=len(choices) or len({q[1] for q in choices})!=len(choices):return None
    return Shape(owner,kind,who,choices,value)

def route(current,want):
    options=dict(current.options)
    h=options.get(current.focus)
    g=options.get(want)
    if h is None:return None
    if current.kind=="STRIP":
        if want not in ("text","replay") or current.focus not in RAIL:return None
        a,b=RAIL.index(current.focus),RAIL.index(want)
        if a==b:return None
        towards=1 if a<b else -1
        choices=[(abs(RAIL.index(k)-a),k) for k in options if (RAIL.index(k)-a)*towards>0 and
                 (RAIL.index(k)-b)*towards<=0]
        if not choices:return None # no unknown offscreen destination key
        return ("DPAD_RIGHT" if towards>0 else "DPAD_LEFT"),min(choices)[1]
    if g is None:return None
    if current.kind=="TRACK":
        if want!="setting":return None
        header=sorted((b[0],k) for k,b in options.items() if k in TRACK_HEADER)
        ordered=[k for _,k in header]
        if current.focus in ordered:
            a,b=ordered.index(current.focus),ordered.index(want)
            if a==b:return None
            return ("DPAD_RIGHT",ordered[a+1]) if a<b else ("DPAD_LEFT",ordered[a-1])
        if not current.focus.startswith("ROW_"):return None
        up=sorted(((b[3],k) for k,b in options.items() if k.startswith("ROW_") and b[3]<=h[1]
                   and min(b[2],h[2])>max(b[0],h[0])),reverse=True)
        if up:
            return None if len(up)>1 and up[0][0]==up[1][0] else ("DPAD_UP",up[0][1])
        # The first visible track row can legitimately land on any named
        # header tool. Read the actual stable focus before deciding a peer.
        return "DPAD_UP",frozenset(ordered)
    if current.kind=="SETTINGS" and want=="tabOffset":
        order=tab_order(options)
        if not order:return None
        if current.focus in RESET_TAB and RESET_TAB[current.focus] in order:
            return "DPAD_DOWN",RESET_TAB[current.focus]
        if current.focus in order:
            i,j=order.index(current.focus),order.index(want)
            if i==j:return None
            side=1 if i<j else -1
            return ("DPAD_RIGHT" if side>0 else "DPAD_LEFT"),order[i+side]
        return None
    if current.kind=="SETTINGS" and current.value is not None and want=="slider":
        if current.focus=="subtitleResetOffset" and "tabOffset" in options:return "DPAD_DOWN","tabOffset"
        if current.focus=="tabOffset" and h[3]<=g[1]:return "DPAD_DOWN","slider"
    if current.kind=="SETTINGS" and current.value is not None and want=="subtitleResetOffset":
        # The verified one-track reset is the only enabled header action.
        # CustomTabLayout redirects vertical arrival to the checked tab.
        if current.focus=="slider" and "tabOffset" in options:return "DPAD_UP","tabOffset"
        if current.focus=="tabOffset" and g[3]<=h[1]:return "DPAD_UP","subtitleResetOffset"
    axes=[]
    for axis in range(2):
        ext=1-axis
        if g[axis]>=h[axis+2]:sign=1
        elif g[axis+2]<=h[axis]:sign=-1
        else:continue
        gap=lambda b: b[axis]-h[axis+2] if sign>0 else h[axis]-b[axis+2]
        def overlap(a,b,k):return min(a[k+2],b[k+2])>max(a[k],b[k])
        cells=[(gap(box),k) for k,box in options.items() if k!=current.focus and gap(box)>=0 and overlap(h,box,ext)]
        cells.sort()
        if cells and (len(cells)==1 or cells[0][0]!=cells[1][0]):
            key=(("DPAD_RIGHT","DPAD_LEFT"),("DPAD_DOWN","DPAD_UP"))[axis][sign<0]
            axes.append((int(overlap(h,g,ext)),key,cells[0][1]))
    axes.sort(reverse=True)
    if not axes or (len(axes)>1 and axes[0][0]==axes[1][0]):return None
    return axes[0][1:]

@dataclass(frozen=True)
class Player:
    owner: str
    layout: tuple
    video: tuple
    strip: Shape|None


def player_surface(nodes,owner):
    # A failed visible-strip lookup cannot authorize MENU. Both branches
    # require the actual full-size VideoActivity children in this one tree.
    if not 0<len(nodes)<=1200:return None
    shown=tuple(n for n in nodes if n.get("visible-to-user","true")=="true" and rect(n) is not None)
    layout=one(n for n in shown if ident(n)=="progressLayout" and n.get("package")==PKG)
    if layout is None:return None
    top=rect(layout)
    if top[2]-top[0]<320 or top[3]-top[1]<180:return None
    def overlap(a,b):
        return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])
    if any(n.get("package") not in ("",PKG) and overlap(top,rect(n)) for n in shown):return None
    videos=(n for n in shown if ident(n)=="video" and n.get("package")==PKG and
            n.get("enabled")=="true" and n in layout.iter("node"))
    video=one(n for n in videos if inside(top,rect(n)) and
              (rect(n)[2]-rect(n)[0])*100>=(top[2]-top[0])*96 and
              (rect(n)[3]-rect(n)[1])*100>=(top[3]-top[1])*96)
    if video is None or any(ident(n) in NO_DRAWERS for n in shown):return None
    overlays=[n for n in shown if ident(n) in NO_HIDDEN_OVERLAY]
    if overlays:
        panel=one(n for n in overlays if ident(n)=="control")
        row=one(n for n in overlays if ident(n)=="action")
        strip=read(nodes,owner,"STRIP")
        if (panel is None or row is None or strip is None or panel not in video.iter("node") or row not in panel.iter("node")
                or not inside(rect(video),rect(panel))):return None
        return Player(owner,top,rect(video),strip)
    focus=one(n for n in shown if n.get("focused")=="true")
    if (focus is None or focus.get("package")!=PKG or focus.get("enabled")!="true" or
            focus.get("focusable")!="true" or focus not in video.iter("node")):return None
    return Player(owner,top,rect(video),None)


def snapshot(view):
    # No shell UiAutomator idle wait, raw tree, screenshot or device XML.
    side=view("OFFSET_READ_ONLY",8)
    nodes=getattr(side,"nodes",())
    return nodes if bool(side) and isinstance(nodes,tuple) and len(nodes)<=96 else ()


class OffsetRemote:
    def __init__(self,tv,controls,owner,sample,codec,wait,budget,*,popup_playing):
        self.tv,self.controls,self.owner,self.sample,self.codec,self.wait,self.budget=tv,controls,owner,sample,codec,wait,budget
        self.popup_playing=popup_playing
        self.pid=int(owner.pid)
    def tick(self):return self.codec["guest_tick"](self.tv["shell"])
    def view(self,mode,timeout):return self.controls(mode,timeout=timeout)
    def window(self):
        self.budget(8)
        if self.tv["shell"]("pidof",PKG,timeout=3)!=self.owner.pid:return None
        output=self.tv["shell"]("dumpsys","window",timeout=4)
        rows=[line for line in output.splitlines() if line.lstrip().startswith("mCurrentFocus=")]
        hit=FOCUS.fullmatch(rows[0]) if len(rows)==1 else None
        return hit[1] if hit else None
    def surface(self):
        self.surface_rejection="OFFSET_PLAYER_WINDOW_OWNER_NOT_WITNESSED"
        first=self.window()
        if first!=self.owner.window:return None
        self.budget(21)
        nodes=snapshot(self.view)
        if not nodes:
            self.surface_rejection="OFFSET_PLAYER_PROJECTION_NOT_WITNESSED"
            return None
        found=player_surface(nodes,first)
        if first!=self.window():return None
        if found is None:self.surface_rejection="OFFSET_PLAYER_STRUCTURE_NOT_WITNESSED"
        else:self.surface_rejection="OFFSET_PLAYER_NOT_STABLE"
        return found
    def hidden_surface(self):
        owner=self.window()
        if owner is None or owner!=self.owner.window:return None
        self.budget(17)
        # The existing healthy Android mode already checks full geometry,
        # higher app windows, exact input focus, and unique absence of rail.
        if not self.view("OWNED_FULLSCREEN",5) or self.window()!=owner:return None
        if not self.codec["scope"](self.sample(),self.pid):return None
        return Player(owner,(),(),None)
    def ready_surface(self,context="ENTRY"):
        need(context in ("ENTRY","TEXT_RAIL","REPLAY_RAIL","AFTER_SETTINGS"),"OFFSET_SURFACE_CONTEXT")
        held=None
        def check():
            nonlocal held
            sight=self.hidden_surface()
            if sight is None:
                sight=self.surface()
                if sight is not None and sight.strip is None:
                    # A bare projected video is not proof MENU would open
                    # rather than close something: require the direct gate.
                    self.surface_rejection="OFFSET_HIDDEN_OWNER_NOT_WITNESSED"
                    sight=None
                if sight is not None and not self.codec["scope"](self.sample(),self.pid):
                    self.surface_rejection="OFFSET_PLAYER_CLOCK_NOT_WITNESSED"
                    sight=None
            else:
                self.surface_rejection="OFFSET_PLAYER_NOT_STABLE"
            if sight is None:
                held=None
                return None
            if sight==held:return sight
            held=sight
            return None
        try:
            return self.wait(check,"OFFSET_PLAYER_SURFACE_NOT_WITNESSED",20)
        except Exception as error:
            if str(error)!="OFFSET_PLAYER_SURFACE_NOT_WITNESSED":raise
            raise ValueError("OFFSET_"+context+"_"+self.surface_rejection.removeprefix("OFFSET_")) from None
    def inspect(self,kind):
        if kind=="STRIP":
            sight=self.surface()
            return sight.strip if sight else None
        self.popup_rejection="OWNER"
        first=self.window()
        if first is None or first==self.owner.window:return None
        self.budget(21)
        nodes=snapshot(self.view)
        if not nodes:
            self.popup_rejection="PROJECTION"
            return None
        self.popup_rejection="STRUCTURE_OR_FOCUS"
        def refuse(code):self.popup_rejection=code if kind=="SETTINGS" else "STRUCTURE_OR_FOCUS"
        candidate=read(nodes,first,kind,refuse=refuse)
        if first!=self.window():
            self.popup_rejection="OWNER"
            return None
        if candidate is not None:self.popup_rejection="UNSTABLE"
        return candidate
    def stable(self,kind,expect=lambda _:True,*,phase=None):
        need(phase in ("ENTER","NAVIGATE","OPEN","RESET","ADJUST") if kind=="SETTINGS" else phase is None,
             "OFFSET_SETTINGS_PHASE_SCOPE")
        held=None
        def check():
            nonlocal held
            now=self.inspect(kind)
            if now is None or not expect(now):
                if now is not None and kind=="SETTINGS":self.popup_rejection="EXPECTED_READBACK"
                held=None;return None
            if now==held:return now
            held=now
            return None
        label="OFFSET_"+kind+"_NOT_WITNESSED"
        try:return self.wait(check,label,9)
        except Exception as error:
            if str(error)!=label or kind not in ("TRACK","SETTINGS"):raise
            if kind=="TRACK":raise ValueError("OFFSET_TRACK_"+self.popup_rejection+"_NOT_WITNESSED") from None
            raise ValueError("OFFSET_SETTINGS_"+phase+"_"+self.popup_rejection+"_NOT_WITNESSED") from None
    def send(self,key,*,long=False):
        self.budget(4)
        need(key in {"MENU","DPAD_CENTER","DPAD_UP","DPAD_DOWN","DPAD_LEFT","DPAD_RIGHT","BACK"} and
             (not long or key in {"DPAD_RIGHT","DPAD_LEFT"}),"OFFSET_REMOTE_SCOPE")
        call=self.tv["shell"]("input","dpad","keyevent",*(("--longpress",) if long else ()),
                              "KEYCODE_"+key,timeout=4,check=False)
        need(call.returncode==0 and not call.stdout.strip(),"OFFSET_KEY_NOT_ACKNOWLEDGED")
    def key(self,row,key,*,long=False):
        if row.kind in ("TRACK","SETTINGS"):
            need(self.popup_playing() is True and self.window()==row.owner,"OFFSET_POPUP_SESSION_CHANGED")
        # Read input focus last; a session census is not current focus.
        need(self.inspect(row.kind)==row,"OFFSET_FOCUS_CHANGED_BEFORE_KEY")
        self.send(key,long=long)
    def target(self,kind,start,want):
        has={start.focus}
        for _ in range(13 if kind=="STRIP" else 7 if kind=="TRACK" else 5):
            if start.focus==want:return start
            path=route(start,want)
            need(path is not None,"OFFSET_DIRECTION_NOT_WITNESSED")
            nextkey,expected=path
            arrivals=frozenset((expected,)) if isinstance(expected,str) else expected
            need(arrivals and arrivals.isdisjoint(has),"OFFSET_DIRECTION_NOT_WITNESSED")
            # When a real tab selection hands focus to the selected pane's
            # own visible reset, only the exact verified header role can
            # lead back Down. Down itself must reach the tab, not cycle.
            next_header=frozenset(r for r,t in RESET_TAB.items() if t in arrivals) if (
                kind=="SETTINGS" and nextkey in ("DPAD_RIGHT","DPAD_LEFT")) else frozenset()
            admitted=arrivals|(next_header-has)
            self.key(start,nextkey)
            stable=self.stable(kind,lambda x:x.owner==start.owner and x.focus in admitted,
                               phase="NAVIGATE" if kind=="SETTINGS" else None)
            has.add(stable.focus)
            start=stable
        need(start.focus==want,"OFFSET_REMOTE_BUDGET")
        return start
    def strip(self,want):
        need(want in ("text","replay"),"OFFSET_CHIP_SCOPE")
        current=self.ready_surface("TEXT_RAIL" if want=="text" else "REPLAY_RAIL")
        if current.strip is not None:
            return self.target("STRIP",current.strip,want)
        # MENU toggles, it is not a show command. Recheck the same clean
        # owner immediately before the only permitted opening key.
        need(self.hidden_surface()==current and self.window()==current.owner,"OFFSET_HIDDEN_SURFACE_CHANGED")
        self.send("MENU")
        return self.target("STRIP",self.stable("STRIP",lambda x:x.owner==current.owner),want)
    def replay(self):
        self.key(self.strip("replay"),"DPAD_CENTER")
        self.wait(lambda:self.window()==self.owner.window,"OFFSET_REPLAY_WINDOW_NOT_WITNESSED",5)
    def setting(self,prior,commands,expected):
        # Only exact three combinations, as used by the one pinned playback case.
        need((prior,commands,expected) in {(0,(),0),(0,("RIGHT_LONG",),30100),
            (30100,("RESET","LEFT_LONG"),-30100),(-30100,("RESET",),0)},"OFFSET_CONTROL_SCOPE")
        self.key(self.strip("text"),"DPAD_CENTER")
        panel=self.stable("TRACK")
        self.key(self.target("TRACK",panel,"setting"),"DPAD_CENTER")
        stage=self.stable("SETTINGS",lambda x:x.owner!=panel.owner,phase="ENTER")
        stage=self.target("SETTINGS",stage,"tabOffset")
        if stage.value is None:
            # Leanback's bindTabs selects on input focus, not on a Center
            # activation. No speculative Center if the readback has not
            # arrived: wait for its offset panel on exactly the same tab.
            stage=self.stable("SETTINGS",lambda x:x.owner==stage.owner and x.focus=="tabOffset" and
                              x.value is not None,phase="OPEN")
        need(stage.value==prior,"OFFSET_INITIAL_VALUE_NOT_WITNESSED")
        for op in commands:
            if op=="RESET":
                stage=self.target("SETTINGS",stage,"subtitleResetOffset")
                self.key(stage,"DPAD_CENTER")
                stage=self.stable("SETTINGS",lambda x:x.owner==stage.owner and x.value==0,phase="RESET")
            else:
                stage=self.target("SETTINGS",stage,"slider")
                self.key(stage,"DPAD_RIGHT" if op=="RIGHT_LONG" else "DPAD_LEFT",long=True)
                stage=self.stable("SETTINGS",lambda x:x.owner==stage.owner and x.value==expected and x.focus=="slider",phase="ADJUST")
        need(stage.value==expected,"OFFSET_TARGET_VALUE_NOT_WITNESSED")
        self.key(stage,"BACK")
        # A normal Back can return to either owned player surface. Do not
        # touch the rail just to make it hidden before the next action.
        self.ready_surface("AFTER_SETTINGS")
