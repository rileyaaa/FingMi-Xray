from contextlib import contextmanager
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

    def use(self, anomaly=None, *, only_a05=False):
        present=set(); ops=[]; emitted=[]; scene=["HomeActivity"]; state=[""]; active=[-1]; backup=[None]; attempts=[]
        date="2026-12-18"
        def shell(*a,**kw):
            ops.append(a)
            if a==("getprop","ro.build.version.sdk"):return "31" if anomaly=="api" else "30"
            if a==("getprop","ro.kernel.qemu"):return "1"
            if a==("pidof",PKG):return "42"
            if a==("date","+%F"):return date
            if a[:2]==("test","-s"):return N(returncode=0 if a[2] in present else 1)
            if a[0]=="sha256sum":
                return ("b" if anomaly=="backup_replaced" and active[0]==0 else "a")*64+"  "+a[1]
            raise AssertionError(a)
        @contextmanager
        def serve(_):
            ops.append(("serve",))
            yield "http://127.0.0.1:8333",lambda i,t:active[0]==i
            ops.append(("ended",))
        @contextmanager
        def files(tv,scratch,origin):
            def exists(p):return p in present
            def put(p,b):present.add(p);ops.append(("put",p))
            try:yield exists,put,[]
            finally:ops.append(("cleanup",))
        class Fake:
            def __init__(self,*a):self.wait=wait;self.until=99999999;self.grant_possible=False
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
                backup[0]=active[0]
                if anomaly!="no_backup":present.add(BK+"/"+date+".tv")
                ops.append(("backup",))
            def site(self,i):
                self.screen("SettingActivity")
                active[0]=i;scene[0]="HomeActivity";ops.append(("site",i))
            def cold_site(self,i,seen):
                self.screen("HomeActivity")
                req(active[0]==i and seen(i,0),"STORAGE_COLD_SITE_CONTENT_UNWITNESSED")
                ops.append(("cold",i))
            def restore(self,filename,*,expect_success):
                req(BK+"/"+filename in present,"STORAGE_RESTORE_ITEM_UNWITNESSED")
                req(expect_success==(filename!=S["BAD"]),"BAD_RESTORE_CALLBACK_DEMAND")
                if filename==S["BAD"] and anomaly=="late_bad_restore":
                    raise ValueError("STORAGE_RESTORE_CALLBACK_UNWITNESSED")
                if filename==date+".tv":active[0]=backup[0] if anomaly!="restore_did_not_apply" else 0
                elif anomaly=="bad_backup_mutates":active[0]=0
                attempts.append(filename)
                ops.append(("restore",filename))
            def back(self,_):
                self.screen("SettingActivity");scene[0]="HomeActivity"
        with patch.dict(G,Driver=Fake,serve=serve,files=files),patch.object(G["socket"],"if_nameindex",return_value=[(1,"lo")]):
            try:
                result=S["run_a05" if only_a05 else "run"]({"shell":shell,"require":req},Path("."),emitted.append,abi="arm64-v8a",confirmed_isolated=True)
            except ValueError as error:result=str(error)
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
        self.assertEqual([op for op in ops if op[:1] in (("grant",),("deny",),("cancel",))],[("grant",)])
        self.assertEqual(attempts,["2026-12-18.tv",S["BAD"]])
        self.assertEqual(ops[-1],("visible-revoke",))

    def test_narrow_backup_never_calls_unseen_permission_cleanup_complete(self):
        outcome,stages,ops,attempts=self.use("revoke-unwitnessed",only_a05=True)
        self.assertEqual(outcome,"STORAGE_CLEANUP_REVOCATION_UNWITNESSED")
        self.assertEqual(stages,list(STAGES[3:]))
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
