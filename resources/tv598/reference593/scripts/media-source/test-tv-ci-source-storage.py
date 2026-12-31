from contextlib import contextmanager
from hashlib import sha256
from tempfile import TemporaryDirectory
from zipfile import ZipFile, BadZipFile
from pathlib import Path
import runpy
import json
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener
from types import SimpleNamespace as N
from unittest import TestCase, main
from unittest.mock import patch
import xml.etree.ElementTree as ET

S=runpy.run_path(str(Path(__file__).with_name("tv-ci-source-storage.py")))
G=S["run"].__globals__
PKG,ROOT,BK,STAGES,FILES=(S["PKG"],S["ROOT"],S["BK"],S["RESTORED"],(S["AJSON"],S["ALTERNATE"]))
def req(x,why):
    if not x:raise ValueError(why)
def wait(f,label,_timeout):
    r=f(); req(r,label); return r
def node(**a):
    return ET.Element("node",{"package":PKG,"enabled":"true","focusable":"true",
                            "clickable":"true","bounds":"[10,10][100,65]",**a})

REAL_DRIVER=S["Driver"]


def timed_visible_revocation(until,now,variant,events):
    # Use the real Driver, owner/switch parser and normal D-pad action with
    # a fake API30 Settings UI/clock. Four ordinary XML reads can genuinely
    # need longer than the incidental old 18-second cleanup ceiling.
    sys=S["SYS"]
    target="Settings$AppManageExternalStorageActivity"
    visible=[False]
    checked=[True]
    focus_id=["aa"]

    def frame():
        root=ET.Element("hierarchy")
        row=ET.SubElement(root,"node",{"package":sys,"enabled":"true",
            "bounds":"[0,100][500,180]","clickable":"true","focusable":"true","focused":"true"})
        ET.SubElement(row,"node",{"package":sys,"enabled":"true","bounds":"[0,100][350,140]",
            "text":"Allow access to manage all files"})
        ET.SubElement(row,"node",{"package":sys,"enabled":"true","bounds":"[350,100][500,180]",
            "class":"android.widget.Switch","checkable":"true","checked":str(checked[0]).lower()})
        ET.SubElement(root,"node",{"package":sys,"enabled":"true",
            "bounds":"[0,10][500,60]","text":"FingMi-Xray"})
        return ET.tostring(root,encoding="unicode")

    def shell(*args,**kw):
        if args[:2]==("dumpsys","window"):
            now[0]+=.35
            if visible[0]:
                return f"  mCurrentFocus=Window{{{focus_id[0]} u0 {sys}/.{target}}}"
            return f"  mCurrentFocus=Window{{bb u0 {PKG}/.ui.activity.HomeActivity}}"
        if args[:2]==("am","start"):
            assert args==("am","start","-W","-a",S["SYSTEM_ACTION"],"-d","package:"+PKG)
            now[0]+=1.5;visible[0]=True
            return N(returncode=0,stdout="Status: ok\n")
        if args==("dumpsys","activity","activities"):
            now[0]+=.3
            selected=PKG if variant!="visible-foreign-target" else "example.other"
            return f"  Intent {{ act={S['SYSTEM_ACTION']} dat=package:{selected} cmp={sys}/.{target} }}"
        if args[:2]==("uiautomator","dump"):
            spent=4.3
            if kw["timeout"]<spent:
                now[0]+=kw["timeout"]
                raise ValueError("ADB_SHELL_TIMEOUT")
            now[0]+=spent
            return N(returncode=0,stdout="")
        if args[0]=="cat":
            now[0]+=.2
            return N(returncode=0,stdout=frame())
        if args[:2]==("rm","-f"):
            now[0]+=.1
            return N(returncode=0,stdout="")
        if args[:3]==("input","dpad","keyevent"):
            now[0]+=.2
            key=args[3]
            events.append(("visible-key",key))
            if key=="KEYCODE_DPAD_CENTER":
                if variant!="visible-off-unwitnessed":checked[0]=False
                if variant=="visible-owner-replaced":focus_id[0]="cc"
            elif key=="KEYCODE_BACK":
                visible[0]=False
            else:raise AssertionError(args)
            return N(returncode=0,stdout="")
        raise AssertionError(args)

    driver=REAL_DRIVER({"shell":shell,"require":req,"wait":wait},until)
    driver.a05_read=True
    with patch.dict(G,time=N(monotonic=lambda:now[0])):
        return driver.revoke()


class ColdUi:
    HOME=("aa",PKG,".ui.activity.HomeActivity")
    CATEGORY=("cc",PKG,".ui.activity.VodActivity")
    def __init__(self,index=0,issue="",card=False):
        self.index,self.issue,self.card=index,issue,card
        self.active=self.HOME
        self.focus="title"
        self.keys=[]
        self.launch=7.
        self.opened=None
        self.pid="42"
        self.reads=0
        self.req,self.wait=req,wait
        self.tv={"require":req,"wait":wait,"shell":self.shell,"Stop":ValueError}

    def check(self):pass

    def reopen(self):
        self.pid="43"
        return self.launch

    def screen(self,name):
        value=self.owns(PKG,name)
        req(value is not None,"BAD_FAKE_SCREEN")
        return value

    def owns(self,pkg,cls=None):
        if self.issue=="pid_changed" and self.reads and self.active==self.HOME:return None
        return self.active if pkg==PKG and (cls is None or self.active[2].endswith(cls)) else None

    def has(self,select,cls):
        home=self.snapshot(PKG,cls)
        return home is not None and sum(select(n) for n in home.nodes)==1

    def add(self,parent,kind,coords,label="",**attr):
        return ET.SubElement(parent,"node",{"package":PKG,"enabled":"true","clickable":"false",
            "focusable":"false","resource-id":PKG+":id/"+kind,"bounds":coords,"text":label,**attr})

    def snapshot(self,pkg,cls):
        window=self.owns(pkg,cls)
        if window is None:return None
        self.reads+=1
        tree=ET.Element("hierarchy")
        s,t=S["LABELS"][self.index],S["MEDIA_TITLES"][self.index]
        if window==self.HOME:
            self.add(tree,"title","[12,5][500,49]",s if self.issue!="site_title" else S["LABELS"][1-self.index],
                     focusable="true",focused=str(self.focus=="title").lower())
            grid=self.add(tree,"recycler","[0,56][740,535]")
            row=self.add(grid,"row_content","[10,61][700,130]",**{"class":"androidx.leanback.widget.HorizontalGridView"})
            for i,(k,label) in enumerate((("vod","Vod"),("search","Search"),("setting","Setting"))):
                left=20+i*125
                item=self.add(row,"menu",f"[{left},63][{left+90},126]",focusable="true",clickable="true",
                              focused=str(k==self.focus).lower())
                self.add(item,"text",f"[{left+4},80][{left+70},100]",label)
            if self.card or self.issue in ("wrong_card","duplicate","outside_card"):
                self.add_card(tree if self.issue=="outside_card" else grid,t,home=True)
                if self.issue=="duplicate":self.add_card(grid,t,home=True)
                if self.issue=="wrong_card":self.add_card(grid,S["MEDIA_TITLES"][1-self.index],home=True)
        else:
            header=self.add(tree,"recycler","[0,0][650,80]")
            self.add(header,"text","[6,6][150,70]",s if self.issue!="wrong_category_tab" else S["LABELS"][1-self.index],
                     focusable="true",focused="true",clickable="true")
            pager=self.add(tree,"pager","[0,81][740,950]")
            grid=self.add(pager,"recycler","[0,90][730,935]")
            if self.issue not in ("no_cat_card","swapped_category_card") or self.issue=="swapped_category_card" and self.reads<16:
                self.add_card(grid,t,home=False)
        if self.issue=="wrong_home_owner" and window==self.HOME:
            window=("b0",PKG,window[2])
        return S["Surface"](window,list(tree.iter("node")))

    def add_card(self,where,label,*,home):
        top=196 if home else 120
        tile=self.add(where,"tile",f"[20,{top}][490,{top+180}]",focusable="true",clickable="true")
        self.add(tile,"name",f"[28,{top+130}][470,{top+160}]",label)

    def shell(self,*args,**_):
        req(args[:2]==("input","dpad"),"UNEXPECTED_FAKE_SHELL")
        k=args[-1].removeprefix("KEYCODE_")
        self.key(self.active,k)
        return N(returncode=0,stdout="")

    def key(self,owner,k):
        req(self.active==owner,"WRONG_FAKE_OWNER")
        self.keys.append((self.active[0],k))
        if self.active==self.HOME:
            if k=="DPAD_DOWN" and self.focus=="title":
                self.focus="setting" if self.issue!="unacknowledged_navigation" else "title"
            elif k=="DPAD_LEFT":
                menu=("vod","search","setting");self.focus=menu[menu.index(self.focus)-1]
            elif k=="DPAD_CENTER" and self.focus=="vod":
                self.active=self.CATEGORY
                self.opened=time.monotonic()
            else:raise AssertionError(k)
        elif k=="BACK":
            self.active=self.HOME if self.issue!="no_back" else self.CATEGORY
        else:raise AssertionError(k)

    def back(self,owner):self.key(owner,"BACK")

    def seen(self,i,since,kind="home"):
        if i!=self.index:return False
        if kind=="home":return since==self.launch and self.issue!="old_home"
        if self.issue=="old_category":return since==self.launch
        if self.issue=="no_cat_body":return False
        return self.opened is not None and self.opened>=since

class Tests(TestCase):
    def test_fixed_fixture(self):
        import json
        for url in ("https://127.0.0.1:443","http://127.0.0.1:9","http://127.0.0.1:66000","http://example.invalid:8333","http://127.0.0.1:8000/"):
            with self.subTest(url=url),self.assertRaisesRegex(ValueError,"STORAGE_FIXTURE_LOOPBACK_ONLY"):
                S["source"](url)
        self.assertEqual(S["SOURCE_URL"],"file://00-AtlasStorage593/atlas-settings.json")
        r=json.loads(S["source"]("http://127.0.0.1:8238"))
        self.assertEqual(tuple(x["name"] for x in r["sites"]),S["LABELS"])
        self.assertEqual([x["api"] for x in r["sites"]],["http://127.0.0.1:8238/site/0","http://127.0.0.1:8238/site/1"])

    def test_real_type_one_site_homes_have_owned_poster_without_fake_detail(self):
        transfers=[]
        http=build_opener(ProxyHandler({}))
        def only_reverse(*args,**_):
            self.assertEqual(args[0],"reverse")
            transfers.append(args)
        with S["serve"]({"adb":only_reverse}) as (origin,seen):
            for i in range(2):
                self.assertFalse(seen(i,0))
                before=time.monotonic()
                exact=origin+"/site/"+str(i)
                with http.open(exact,timeout=2) as f:
                    self.assertEqual(f.status,200)
                    album=json.load(f)
                card=album["list"][0]
                self.assertEqual(card["vod_name"],S["MEDIA_TITLES"][i])
                self.assertEqual(card["vod_pic"],origin+S["POSTER"])
                with http.open(card["vod_pic"],timeout=2) as f:
                    self.assertEqual(f.headers["Content-Type"],"image/png")
                    self.assertTrue(f.read().startswith(bytes.fromhex("89504e470d0a1a0a")))
                end=time.monotonic()+1
                while not seen(i,before) and time.monotonic()<end:
                    time.sleep(.005)
                self.assertTrue(seen(i,before))
                # A missing poster in the previous type-1 metadata caused
                # SiteApi.fetchPic to require this unsupported detail route.
                with self.assertRaises(HTTPError) as old:
                    http.open(exact+"?ac=detail&ids="+card["vod_id"],timeout=2).close()
                self.assertEqual(old.exception.code,404)
            with self.assertRaises(HTTPError) as scope:
                http.open(origin+S["POSTER"]+"?other=1",timeout=2).close()
            self.assertEqual(scope.exception.code,404)
        self.assertEqual(len(transfers),2)
        self.assertEqual(transfers[0][2],transfers[0][3])
        self.assertEqual(transfers[1],("reverse","--remove",transfers[0][2]))

    def test_visible_exact_current_home_card_needs_no_remote_keys(self):
        for index in (0,1):
            home=ColdUi(index,card=True)
            S["Driver"].cold_site(home,index,home.seen)
            self.assertEqual(home.pid,"43")
            self.assertEqual(home.keys,[])

    def test_offscreen_recommendation_uses_real_owned_vod_menu_and_restores_home(self):
        for index in (0,1):
            home=ColdUi(index)
            S["Driver"].cold_site(home,index,home.seen)
            self.assertEqual(home.active,home.HOME)
            self.assertEqual(home.keys,[("aa","DPAD_DOWN"),("aa","DPAD_LEFT"),("aa","DPAD_LEFT"),
                                        ("aa","DPAD_CENTER"),("cc","BACK")])

    def test_no_fresh_body_wrong_title_pid_or_card_never_sends_a_key(self):
        for kind,code in (("old_home","FRESH_BODY_UNWITNESSED"),("site_title","HOME_UI_UNWITNESSED"),
                          ("wrong_home_owner","HOME_OWNER_CHANGED"),("pid_changed","HOME_OWNER_CHANGED"),("duplicate","CARD_AMBIGUOUS"),
                          ("wrong_card","OTHER_SITE_CARD"),("outside_card","CARD_AMBIGUOUS")):
            with self.subTest(kind=kind):
                h=ColdUi(issue=kind)
                with self.assertRaisesRegex(ValueError,code):
                    S["Driver"].cold_site(h,0,h.seen)
                self.assertEqual(h.keys,[])

    def test_unacknowledged_move_does_not_retry_or_click(self):
        h=ColdUi(issue="unacknowledged_navigation")
        with self.assertRaisesRegex(ValueError,"VOD_HOME_FOCUS_MOVE_UNWITNESSED"):
            S["Driver"].cold_site(h,0,h.seen)
        self.assertEqual(h.keys,[("aa","DPAD_DOWN")])

    def test_category_must_be_fresh_exact_and_return_to_same_home(self):
        for kind,code,last in (("no_cat_body","CATEGORY_CARD_UNWITNESSED","DPAD_CENTER"),
                ("no_cat_card","CATEGORY_CARD_UNWITNESSED","DPAD_CENTER"),
                ("wrong_category_tab","CATEGORY_CARD_UNWITNESSED","DPAD_CENTER"),
                ("old_category","CATEGORY_PREEXISTING",None),
                ("no_back","HOME_RETURN_UNWITNESSED","BACK")):
            with self.subTest(kind=kind):
                h=ColdUi(issue=kind)
                with self.assertRaisesRegex(ValueError,code):
                    S["Driver"].cold_site(h,0,h.seen)
                self.assertEqual(h.keys[-1][1] if h.keys else None,last)
                self.assertLessEqual(sum(k=="DPAD_CENTER" for _,k in h.keys),1)

    def test_fresh_category_and_home_reply_tokens_are_not_interchangeable(self):
        http=build_opener(ProxyHandler({}))
        with S["serve"]({"adb":lambda *_args,**_kwargs:None}) as (origin,sea):
            start=time.monotonic()
            with http.open(origin+"/site/1?ac=detail&t=1&pg=1",timeout=2) as r:
                self.assertEqual(json.load(r)["list"][0]["vod_name"],S["MEDIA_TITLES"][1])
            end=time.monotonic()+1
            while not sea(1,start,"category") and time.monotonic()<end:time.sleep(.005)
            self.assertTrue(sea(1,start,"category"))
            self.assertFalse(sea(1,start))
            self.assertFalse(sea(0,start,"category"))
            self.assertFalse(sea(1,10**10,"category"))
            for query in ("ac=detail&t=1&t=1&pg=1","ac=detail&t=2&pg=1","ac=detail&t=1&pg=2"):
                with self.assertRaises(HTTPError) as malformed:
                    http.open(origin+"/site/1?"+query,timeout=2).close()
                self.assertEqual(malformed.exception.code,404)

    def test_a_home_reply_started_before_the_new_guest_process_cannot_win(self):
        # A finished transfer can appear long after its start. The normal
        # server must reconcile the existing detail with a new PID/time, not
        # merely the prior connection's eventual write completion.
        fake=[2.]
        def after_receipt(i,origin):
            fake[0]=4.  # serialization/completion happens after new process start
            return S["site_response"](i,origin)
        tv={"adb":lambda *_args,**_kwargs:None}
        http=build_opener(ProxyHandler({}))
        with patch.dict(S["serve"].__wrapped__.__globals__,
                        {"time":N(monotonic=lambda:fake[0]),"site_response":after_receipt}):
            with S["serve"](tv) as (origin,seen):
                with http.open(origin+"/site/0",timeout=2) as f:
                    self.assertEqual(f.status,200)
                    f.read()
                until=time.monotonic()+1
                while not seen(0,0) and time.monotonic()<until:
                    time.sleep(.005)
                self.assertTrue(seen(0,2.))
                self.assertFalse(seen(0,3.))
                with http.open(origin+"/site/0",timeout=2) as f:
                    self.assertEqual(f.status,200)
                    f.read()
                until=time.monotonic()+1
                while not seen(0,3.) and time.monotonic()<until:
                    time.sleep(.005)
                self.assertTrue(seen(0,3.))

    def test_settings_only_exact_app_target(self):
        act=S["SYSTEM_ACTION"]
        ok=f"  Intent {{ act={act} dat=package:{PKG} cmp=com.android.settings/.Settings$AppManageExternalStorageActivity }}"
        self.assertTrue(S["permission_target"](ok))
        self.assertTrue(S["permission_target"](ok+"\n"+ok))
        for raw in (ok.replace(PKG,"example.else"),ok+"\n"+ok.replace(PKG,"example.else"),"free text "+ok,
                    ok.replace(act,"android.settings.MANAGE_ALL_FILES_ACCESS_PERMISSION"),ok.replace("dat=package:","dat=https://")):
            self.assertFalse(S["permission_target"](raw))

    def test_owned_row_focus_and_no_delayed_key(self):
        wanted=lambda n:n.get("resource-id")==PKG+":id/vod"
        owner=("aa",PKG,".ui.activity.SettingActivity")
        row=node(**{"resource-id":PKG+":id/vod","focused":"true"})
        label=ET.SubElement(row,"node",{"text":"Atlas"})
        self.assertIs(S["action_node"]([row],wanted),row)
        self.assertIsNone(S["action_node"]([row,node(**{"resource-id":PKG+":id/vod"})],wanted))
        self.assertIs(S["action_node"]([row,label],S["text"]("Atlas")),row)
        for changed in (False,True):
            d=S["Driver"]({"shell":None,"wait":wait,"require":req},99999999)
            frames=iter((S["Surface"](owner,[row]),S["Surface"](("bb",*owner[1:]) if changed else owner,[row])))
            d.snapshot=lambda *args:next(frames)
            sends=[]
            d.key=lambda who,key:sends.append((who,key))
            if changed:
                with self.assertRaisesRegex(ValueError,"STORAGE_FOCUS_CHANGED"):d.click(wanted)
                self.assertEqual(sends,[])
            else:
                d.click(wanted);self.assertEqual(sends,[(owner,"DPAD_CENTER")])

    def test_permission_control_refuses_another_settings_surface(self):
        d=S["Driver"]({"shell":None,"wait":wait,"require":req},99999999)
        sys=S["SYS"]
        other=("12",sys,"SyntheticOtherSettings")
        target=("a2",sys,"Settings$AppManageExternalStorageActivity")
        d.snapshot=lambda *args:S["Surface"](other,[node(**{"focused":"true"})])
        d.key=lambda *_:self.fail("Never toggle an unrelated settings surface")
        with self.assertRaisesRegex(ValueError,"STORAGE_PERMISSION_TARGET_CHANGED"):
            d.click(lambda _:True,pkg=sys,anchor=target)

    def test_only_visible_owned_switch_is_toggled_for_revocation(self):
        sys=S["SYS"]
        owner=("aa",sys,"Settings$AppManageExternalStorageActivity")
        observed=[]
        for checked in ("false","true"):
            for needs_open in (False,True):
                d=S["Driver"]({"shell":None,"wait":wait,"require":req},99999999)
                d.owns=lambda _: None if needs_open else owner
                def opened(*args,**_):
                    self.assertEqual(args,("am","start","-W","-a",S["SYSTEM_ACTION"],"-d","package:"+PKG))
                    observed.append("visible-system-screen")
                    return N(returncode=0,stdout="Status: ok\n")
                d.sh=opened
                switch=node(**{"checked":checked})
                d.permission_switch=lambda:(owner,lambda:(None,switch,None))
                def click(select,*,pkg,anchor):
                    self.assertEqual((pkg,anchor),(sys,owner))
                    observed.append("exact-target-toggle")
                    switch.set("checked","false")
                d.click=click
                d.back=lambda wh:self.assertEqual(wh,owner)
                self.assertIs(d.revoke(),True)
        self.assertEqual(observed.count("exact-target-toggle"),2)
        self.assertEqual(observed.count("visible-system-screen"),2)

    def test_bad_backup_requires_exact_owned_callback(self):
        good=f"    TextToastRecord{{b10b 42:{PKG}/u0a194 token=Binder@abc text=Restore failed duration=1}}"
        self.assertTrue(S["restore_toast"](good,"42",False))
        self.assertFalse(S["restore_toast"](good,"42",True))
        for raw in (good.replace(PKG,"com.other.app"),good.replace("text=Restore failed","text=Load failed"),
                    good.replace("42:","43:"),good+"\n"+good,"UNRELATED "+good):
            self.assertFalse(S["restore_toast"](raw,"42",False))

    def test_ui_never_accepts_foreign_xml_or_entity(self):
        valid=node(text="Known")
        foreign=node(package="com.synthetic.other",text="Known")
        raw=lambda *x:"<hierarchy>"+''.join(ET.tostring(y,encoding="unicode") for y in x)+"</hierarchy>"
        self.assertEqual(len(S["clean_nodes"](raw(valid,foreign),PKG)),1)
        for bad in ("<!DOCTYPE x>\n"+raw(valid),raw(valid)+raw(valid),raw(node(bounds="[5,5][0,0]")),
                    raw(node(enabled="false"))):
            self.assertFalse(S["clean_nodes"](bad,PKG))

    def test_A05_documented_android_idle_read_scope_and_strict_active_cut(self):
        owner=("aa",PKG,".ui.activity.SettingActivity")
        xml="<hierarchy>"+ET.tostring(node(text="Known"),encoding="unicode")+"</hierarchy>"
        def sample(scoped,*,remaining=35,late=False,foreign=False,cleanup=True):
            tick=[1000.0];calls=[];seen=[0]
            def shell(*args,**kw):
                calls.append((args[0],kw["timeout"]))
                if args[0]=="uiautomator":
                    if kw["timeout"]<5.2:
                        tick[0]+=kw["timeout"];raise ValueError("ADB_SHELL_TIMEOUT")
                    tick[0]+=remaining+1.0 if late else 5.2
                    return N(returncode=0,stdout="")
                if args[0]=="cat":
                    tick[0]+=0.2
                    return N(returncode=0,stdout=xml)
                if args[0]=="rm":return N(returncode=0 if cleanup else 1,stdout="")
                raise AssertionError(args)
            d=S["Driver"]({"shell":shell,"require":req,"wait":wait},tick[0]+remaining)
            d.a05_read=scoped
            def owns(*_):
                seen[0]+=1
                return None if foreign and seen[0]>1 else owner
            d.owns=owns
            with patch.dict(G,time=N(monotonic=lambda:tick[0])):
                try:
                    result=d.snapshot(PKG,"SettingActivity")
                    result="OWNED" if result is not None and result.owner==owner else None
                except ValueError as e:result=str(e)
            return result,calls
        old,argv=sample(False)
        self.assertEqual((old,argv),("ADB_SHELL_TIMEOUT",[("uiautomator",4),("rm",3)]))
        new,argv=sample(True)
        self.assertEqual((new,argv),("OWNED",[("uiautomator",12),("cat",3),("rm",3)]))
        self.assertEqual(sample(True,remaining=6),("STORAGE_A05_UI_READ_BUDGET_UNWITNESSED",[]))
        late,argv=sample(True,late=True)
        self.assertEqual(late,"STORAGE_TIME_EXPIRED")
        self.assertEqual([x[0] for x in argv],["uiautomator","rm"])
        self.assertIsNone(sample(True,foreign=True)[0])
        self.assertEqual(sample(True,cleanup=False)[0],"STORAGE_A05_UI_FILE_CLEANUP_UNWITNESSED")

    def use(self, anomaly=None, *, only_a05=False, seconds=None, headroom=800):
        ops=[]; emitted=[]; scene=["HomeActivity"]; state=[""]; active=[-1]; attempts=[]
        date="2026-12-18"; now=[1000.]
        cold=[0]
        folder=TemporaryDirectory(prefix="synthetic-local-restore-")
        self.addCleanup(folder.cleanup)
        real=Path(folder.name)
        archive=BK+"/"+date+".tv"
        def item(remote):
            req(remote in (archive,BK+"/"+S["BAD"]), "NON_DISPOSABLE_FAKE_IO")
            return real/Path(remote).name
        def shell(*a,**kw):
            ops.append(a)
            if a==("getprop","ro.build.version.sdk"):return "31" if anomaly=="api" else "30"
            if a==("getprop","ro.kernel.qemu"):return "1"
            if a==("pidof",PKG):return "42"
            if a==("date","+%F"):return date
            if a[:2]==("test","-s"):
                f=item(a[2])
                return N(returncode=0 if f.is_file() and f.stat().st_size>0 else 1)
            if a[0]=="sha256sum":
                f=item(a[1])
                return sha256(f.read_bytes()).hexdigest()+"  "+a[1] if f.is_file() else ""
            raise AssertionError(a)
        @contextmanager
        def serve(_):
            ops.append(("serve",))
            try:yield "http://127.0.0.1:8333",lambda i,t:active[0]==i
            finally:ops.append(("ended",))
        @contextmanager
        def files(tv,scratch,origin):
            owned=[]
            def exists(p):return item(p).exists()
            def put(p,b):
                req(not item(p).exists(),"FAKE_OVERWRITE")
                item(p).write_bytes(b);owned.append(p);ops.append(("put",p))
                if anomaly=="wrong_bad_bytes":item(p).write_bytes(b"other fixture")
            try:yield exists,put,owned
            finally:
                for f in owned:item(f).unlink(missing_ok=True)
                ops.append(("cleanup",))
        class Fake:
            def __init__(self,_tv,until):self.wait=wait;self.until=until;self.grant_possible=False
            def check(self):req(now[0]<self.until,"STORAGE_TIME_EXPIRED")
            def settings(self):scene[0]="SettingActivity"
            def screen(self,what):req(scene[0]==what,"UNEXPECTED_SCENE");return ("ff",PKG,what)
            def value(self):return tuple(state)
            def editor_value(self):return tuple(state)
            def choose(self):
                req(scene[0]=="SettingActivity","SETTING_FIRST")
                scene[0]="FileActivity";ops.append(("choose",))
            def permit(self,grant):
                self.screen("FileActivity")
                ops.append(("grant" if grant else "deny",))
                self.grant_possible=grant
                if not grant and anomaly=="denial_mutation":state[0]="changed"
                if anomaly=="unsupported":raise ValueError("STORAGE_PERMISSION_SURFACE_NOT_RUN")
            def revoke(self):
                ops.append(("visible-revoke",))
                self.check()
                if anomaly and anomaly.startswith("visible-"):
                    return timed_visible_revocation(self.until,now,anomaly,ops)
                if anomaly=="late-revoke-return":
                    # A caller must not credit a response after its own
                    # cleanup deadline even if Revoke returned True.
                    now[0]+=56
                return anomaly!="revoke-unwitnessed"
            def cancel(self):
                self.screen("FileActivity")
                scene[0]="SettingActivity";ops.append(("cancel",))
                if anomaly=="cancel_mutation" and state[0]:state[0]="changed"
            def click(self,select,**kw):
                if scene[0]=="FileActivity":
                    if select(node(text="00-AtlasStorage593")):
                        ops.append(("folder",));return
                    req(select(node(text=FILES[0])),"UNEXPECTED_FILE")
                    state[0]=S["SOURCE_URL"];active[0]=0
                    scene[0]="SettingActivity";ops.append(("local-file",));return
                req(select(node(**{"resource-id":PKG+":id/backup"})),"UNEXPECTED_CHOOSE")
                if anomaly!="no_backup":
                    with ZipFile(item(archive),"x") as package:package.writestr("synthetic.readback",str(active[0]))
                if only_a05:now[0]+=110.75 if anomaly=="stage_budget" else 44.975
                ops.append(("backup",))
            def site(self,i):
                self.screen("SettingActivity")
                active[0]=i;scene[0]="HomeActivity";ops.append(("site",i))
                if anomaly=="backup_replaced" and i==0 and item(archive).is_file():
                    item(archive).write_bytes(b"changed fixture")
            def cold_site(self,i,seen):
                self.screen("HomeActivity")
                req(active[0]==i and seen(i,0),"STORAGE_COLD_SITE_CONTENT_UNWITNESSED")
                ops.append(("cold",i))
                if only_a05:
                    cold[0]+=1
                    n=cold[0]
                    if (anomaly=="late_good" and n==4) or (anomaly=="late_bad" and n==5):
                        now[0]=self.until+1. # deliberately late evidence, but still cleanup time
                    else:now[0]+=(119.0,46.258,46.258,42.0,48.0)[n-1]
            def restore(self,filename,*,expect_success,strict=False):
                f=item(BK+"/"+filename)
                req(f.is_file(),"STORAGE_RESTORE_ITEM_UNWITNESSED")
                req(expect_success==(filename!=S["BAD"]) and strict==only_a05,"BAD_RESTORE_CALLBACK_DEMAND")
                if filename==S["BAD"] and anomaly=="late_bad_restore":
                    raise ValueError("STORAGE_RESTORE_CALLBACK_UNWITNESSED")
                try:
                    with ZipFile(f) as z: recovered=int(z.read("synthetic.readback"))
                except BadZipFile:
                    req(not expect_success,"STORAGE_RESTORE_CALLBACK_UNWITNESSED")
                    if anomaly=="bad_backup_mutates":active[0]=0
                    if anomaly=="bad_replaces_good":item(archive).write_bytes(b"changed fixture from bad path")
                else:
                    req(expect_success,"STORAGE_WRONG_BAD_FIXTURE")
                    if anomaly!="restore_did_not_apply":active[0]=recovered
                    if anomaly=="normal_replaces_good":item(archive).write_bytes(b"changed fixture from good path")
                if only_a05:now[0]+=55. if expect_success else 72.
                attempts.append(filename)
                ops.append(("restore",filename))
            def back(self,_):
                self.screen("SettingActivity");scene[0]="HomeActivity"
        opts={"abi":"arm64-v8a","confirmed_isolated":True}
        if only_a05:opts.update(deadline=now[0]+headroom)
        if seconds is not None:opts["seconds"]=seconds
        with patch.dict(G,Driver=Fake,serve=serve,files=files,time=N(monotonic=lambda:now[0])), \
                patch.object(G["socket"],"if_nameindex",return_value=[(1,"lo")]):
            try:
                result=S["run_a05" if only_a05 else "run"]({"shell":shell,"require":req,
                    "storage_progress_note":lambda code:ops.append(("progress",code))},real,emitted.append,**opts)
            except ValueError as error:result=str(error)
        self.assertEqual(tuple(real.iterdir()),())
        return result,emitted,ops,attempts

    def test_actual_orchestration_all_stages_and_both_restore_attempts(self):
        ok,stages,ops,attempts=self.use()
        self.assertIs(ok,True)
        self.assertEqual(stages,list(STAGES))
        self.assertEqual([op for op in ops if op[:1] in (("grant",),("deny",),("cold",))],
                         [("deny",),("grant",),("cold",0),("cold",1),("cold",0),("cold",1),("cold",1)])
        self.assertEqual(attempts,["2026-12-18.tv",S["BAD"]])
        self.assertEqual(ops[-1],("visible-revoke",))

    def test_independent_a05_keeps_write_restore_and_cleanup_without_a07_score(self):
        ok,stages,ops,attempts=self.use(only_a05=True)
        self.assertIs(ok,True)
        self.assertEqual(stages,list(STAGES[3:]))
        self.assertEqual([op[1] for op in ops if op[0]=="progress"],
                         ["STORAGE_A05_RETURN_SITE_STARTED","STORAGE_A05_RETURN_SITE_SELECTED",
                          "STORAGE_A05_RETURN_SITE_COLD_READBACK","STORAGE_A05_GOOD_RESTORE_STARTED",
                          "STORAGE_A05_GOOD_RESTORE_CALLBACK","STORAGE_A05_BAD_RESTORE_STARTED",
                          "STORAGE_A05_BAD_RESTORE_CALLBACK"])
        self.assertEqual([op for op in ops if op[:1] in (("grant",),("deny",),("cancel",))],[("grant",)])
        self.assertEqual(attempts,["2026-12-18.tv",S["BAD"]])
        self.assertEqual(ops[-1],("visible-revoke",))

    def test_a05_uses_existing_cleanup_reserve_for_the_real_visible_ui_sequence(self):
        outcome,stages,ops,_=self.use("visible-normal",only_a05=True)
        self.assertIs(outcome,True)
        self.assertEqual(stages,list(STAGES[3:]))
        self.assertEqual([x for x in ops if x[0]=="visible-key"],
            [("visible-key","KEYCODE_DPAD_CENTER"),("visible-key","KEYCODE_BACK")])

    def test_a05_never_credits_late_or_unwitnessed_cleanup(self):
        for issue,expected_keys in (
                ("visible-foreign-target",[]),
                ("visible-off-unwitnessed",["KEYCODE_DPAD_CENTER"]),
                ("visible-owner-replaced",["KEYCODE_DPAD_CENTER"]),
                ("late-revoke-return",[])):
            with self.subTest(issue=issue):
                result,stages,ops,_=self.use(issue,only_a05=True)
                self.assertEqual(result,"STORAGE_CLEANUP_REVOCATION_UNWITNESSED")
                self.assertEqual(stages,list(STAGES[3:]))
                self.assertEqual([x[1] for x in ops if x[0]=="visible-key"],expected_keys)

    def test_narrow_backup_never_calls_unseen_permission_cleanup_complete(self):
        outcome,stages,ops,attempts=self.use("revoke-unwitnessed",only_a05=True)
        self.assertEqual(outcome,"STORAGE_CLEANUP_REVOCATION_UNWITNESSED")
        self.assertEqual(stages,list(STAGES[3:]))
        self.assertEqual(ops[-1],("visible-revoke",))

    def test_real_driver_uses_one_owned_dialog_and_a_new_same_live_pid_toast(self):
        owner=("a2",PKG,".ui.activity.SettingActivity")
        dialog=("b3",PKG,".ui.activity.SettingActivity")
        for success,issue in ((True,""),(False,""),(True,"preexisting"),(False,"missing"),
                              (True,"replaced_pid"),(False,"foreign_dialog"),(True,"replaced_window"),
                              (False,"wrong_kind")):
            with self.subTest(success=success,issue=issue):
                fname="2026-12-18.tv" if success else S["BAD"]
                state=["closed"]; taps=[]; pid_reads=[0]
                def screen(which):
                    req(which=="SettingActivity" and state[0]=="closed","BAD_RESTORE_SCREEN")
                    return owner
                def snap(pkg,kind):
                    if state[0]!="dialog":return None
                    the=owner if issue=="foreign_dialog" else dialog
                    return S["Surface"](the,[node(text=fname,**{"resource-id":PKG+":id/text"})])
                def click(selector,*,step,cls=None,anchor=None):
                    req(cls=="SettingActivity","UNSCOPED_RESTORE_CLICK")
                    if step=="RESTORE":
                        req(anchor==owner and state[0]=="closed" and selector(node(**{"resource-id":PKG+":id/restore"})),
                            "WRONG_RESTORE_BUTTON")
                        state[0]="dialog"
                    else:
                        req(step=="RESTORE_PICK" and anchor==dialog and state[0]=="dialog" and
                            selector(node(text=fname,**{"resource-id":PKG+":id/text"})),
                            "WRONG_RESTORE_FILE")
                        state[0]="callback"
                    taps.append(step)
                def sh(*args,**_):
                    if args==("pidof",PKG):
                        pid_reads[0]+=1
                        if issue=="replaced_pid" and state[0]=="callback" and pid_reads[0]>=4:
                            return "89"
                        return "43"
                    req(args==("dumpsys","notification"),"WRONG_TOAST_SOURCE")
                    if ((state[0]=="dialog" and issue!="preexisting") or issue=="missing"):
                        return ""
                    wanted=not success if issue=="wrong_kind" else success
                    return f"TextToastRecord{{ff 43:{PKG}/u0a123 token=dead text={S['RESTORE_MESSAGES'][wanted][0]} duration=1}}"
                scope=N(pid="43",screen=screen,snapshot=snap,click=click,sh=sh,req=req,wait=wait,
                        value=lambda:("safe",),has=lambda *_:state[0]=="dialog",check=lambda:None,
                        owns=lambda *_:dialog if issue=="replaced_window" else owner)
                reasons={"preexisting":"TOAST_PREEXISTING","missing":"CALLBACK_UNWITNESSED",
                         "replaced_pid":"PID_CHANGED","foreign_dialog":"ITEM_UNWITNESSED",
                         "replaced_window":"WINDOW_CHANGED","wrong_kind":"CALLBACK_UNWITNESSED"}
                if not issue:S["Driver"].restore(scope,fname,expect_success=success,strict=True)
                else:
                    with self.assertRaisesRegex(ValueError,reasons[issue]):
                        S["Driver"].restore(scope,fname,expect_success=success,strict=True)
                self.assertEqual(taps,["RESTORE"] if issue in ("preexisting","foreign_dialog") else ["RESTORE","RESTORE_PICK"])

    def test_a05_rejects_v39_cap_or_missing_cleanup_margin_before_guest_access(self):
        for kw in ({"seconds":285},{"seconds":541},{"headroom":619.9},{"headroom":1121}):
            with self.subTest(kw=kw):
                code,stages,ops,attempts=self.use(only_a05=True,**kw)
                self.assertEqual(code,"STORAGE_A05_START_BUDGET_NOT_RUN")
                self.assertFalse(stages or ops or attempts)

    def test_a05_budget_minimum_uses_real_owned_file_bytes_and_preserves_both_restores(self):
        ok,stages,ops,attempts=self.use(only_a05=True,seconds=500,headroom=580)
        self.assertIs(ok,True)
        self.assertEqual(stages,list(STAGES[3:]))
        self.assertEqual(attempts,["2026-12-18.tv",S["BAD"]])
        self.assertIn(("cleanup",),ops)
        self.assertEqual(ops[-1],("visible-revoke",))
        self.assertGreaterEqual(sum(k[0]=="sha256sum" and k[1].endswith(".tv") for k in ops),7)

    def test_a05_late_or_rewritten_restore_never_scores_that_phase(self):
        cases=(("stage_budget","STORAGE_A05_RESTORE_TAIL_BUDGET_UNWITNESSED",3,0),
               ("late_good","STORAGE_TIME_EXPIRED",3,1),
               ("late_bad","STORAGE_TIME_EXPIRED",4,2),
               ("wrong_bad_bytes","STORAGE_BAD_FIXTURE_DIGEST_UNWITNESSED",4,1),
               ("normal_replaces_good","STORAGE_BACKUP_REPLACED_AFTER_RESTORE",3,1),
               ("bad_replaces_good","STORAGE_BACKUP_REPLACED_AFTER_BAD",4,2),
               ("late_bad_restore","STORAGE_RESTORE_CALLBACK_UNWITNESSED",4,1))
        for anomaly,label,count,actions in cases:
            with self.subTest(anomaly=anomaly):
                code,stages,ops,attempts=self.use(anomaly,only_a05=True)
                self.assertEqual(code,label)
                self.assertEqual(stages,list(STAGES[3:3+count]))
                self.assertEqual(len(attempts),actions)
                self.assertIn(("cleanup",),ops)
                self.assertEqual(ops[-1],("visible-revoke",))

    def test_failures_never_receive_later_phase_credit(self):
        for (anomaly,error,count) in (("api","STORAGE_RUNTIME_SCOPE",0),
            ("unsupported","STORAGE_PERMISSION_SURFACE_NOT_RUN",0),
            ("denial_mutation","STORAGE_DENIAL_CHANGED_SOURCE",0),
            ("cancel_mutation","STORAGE_CANCEL_CHANGED_SOURCE",2),
            ("no_backup","STORAGE_BACKUP_NOT_WRITTEN",5),
            ("backup_replaced","STORAGE_BACKUP_REPLACED",6),
            ("restore_did_not_apply","STORAGE_COLD_SITE_CONTENT_UNWITNESSED",6),
            ("bad_backup_mutates","STORAGE_COLD_SITE_CONTENT_UNWITNESSED",7),
            ("late_bad_restore","STORAGE_RESTORE_CALLBACK_UNWITNESSED",7)):
            with self.subTest(anomaly=anomaly):
                actual,stages,ops,attempts=self.use(anomaly)
                self.assertEqual(actual,error)
                self.assertEqual(stages,list(STAGES[:count]))
                self.assertEqual(("cleanup",) in ops,anomaly!="api")
                self.assertEqual(("visible-revoke",) in ops,count>=2)

if __name__=="__main__":
    main(verbosity=2)
