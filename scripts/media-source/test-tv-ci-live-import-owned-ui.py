"""Real L04 UI driver and controlled shell clock, without Android or outward network."""
import hashlib,html,http.client,pathlib,runpy,threading,time,unittest
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from xml.etree import ElementTree as ET
from types import SimpleNamespace as N
ROOT=pathlib.Path(__file__).resolve().parent
M=runpy.run_path(str(ROOT/"tv-ci-live-import.py"))
ST=runpy.run_path(str(ROOT/"tv-ci-source-storage.py"))
PROOF=runpy.run_path(str(ROOT/"tv-ci-media-proof.py"))
P=M["PKG"]; TAG="1234"; NET="http://127.0.0.1:11123/atlas-import-0000000000000000/atlas.txt"

class DriverStop(Exception):pass

class Guest:
 def __init__(self,*,start="field",latency=0.,issue="",scope=300.):
    self.t=time.monotonic()
    self.until=self.t+scope
    self.latency,self.issue=latency,issue
    self.focus=start
    self.tag=TAG
    self.field=""
    self.keys=[]
    self.dumps=[]
    self.text=[]
    self.cache={}
    self.submit=0
    self.created=set()
    self.deleted=[]
    self.holds=[]
 def clock(self):return self.t
 def wait(self,t):self.t+=t
 def board(self):
    def node(name,text,bounds,kind):
       return '<node package="%s" resource-id="%s:id/%s" text="%s" bounds="%s" class="%s" enabled="true" focusable="true" clickable="true" focused="%s" />'%(P,P,"text" if name=="field" else "positive",html.escape(text,quote=True),bounds,kind, str(self.focus==name).lower())
    t=self.field
    if self.issue=="changed-before-confirm" and self.focus=="positive" and t==NET:t="http://127.0.0.1:11123/unexpected"
    return ('<hierarchy rotation="0">'+node("field",t,"[90,120][730,220]","android.widget.EditText")+
        node("positive","OK","[90,315][730,410]","android.widget.Button")+'</hierarchy>')
 def sh(self,*args,timeout=4,check=True):
    cmd=args[:2]
    done=lambda ret=0,out="":N(returncode=ret,stdout=out)
    if cmd==("pidof",P):return "1001"
    if cmd==("dumpsys","window"):
        return "mCurrentFocus=Window{"+self.tag+" u0 "+P+"/.SettingActivity}\n"
    if cmd in (("test","-e"),("test","-L")):
        if self.issue=="preexisting" and not self.dumps:return done(0)
        return done(0 if args[2] in self.cache else 1)
    if cmd==("uiautomator","dump"):
        self.dumps.append(timeout);p=args[2]
        if timeout<self.latency:
            self.wait(timeout);raise DriverStop("ADB_SHELL_TIMEOUT")
        self.wait(self.latency)
        if self.issue=="idle":return done(0,"ERROR: could not get idle state.\n")
        if self.issue=="null":return done(0,"ERROR: null root node returned by UiTestAutomationBridge.\n")
        self.cache[p]=self.board();self.created.add(p)
        if self.issue=="owner-changed":self.tag="abcd"
        return done(0,"UI hierchary dumped to: "+p)
    if args[0]=="cat":return done(0,self.cache[args[-1]]) if args[-1] in self.cache else done(1)
    if cmd==("rm","-f"):
        if args[2] in self.created:
           self.deleted.append(args[2]);self.cache.pop(args[2],None)
        return ""
    if args[:3]==("input","dpad","keyevent"):
        self.keys.append(args[-1])
        if args[-1]=="KEYCODE_DPAD_UP" and self.focus=="positive":self.focus="field"
        if args[-1]=="KEYCODE_DPAD_DOWN" and self.focus=="field":self.focus="positive"
        if args[-1]=="KEYCODE_DPAD_CENTER" and self.focus!="positive":
            raise AssertionError("extra EditText Center opened the IME")
        if args[-1]=="KEYCODE_DPAD_CENTER":self.submit+=1
        return done()
    if cmd==("input","text"):
        if self.focus!="field":raise AssertionError("typing into the wrong control")
        self.text.append(args[2])
        self.field="http://" if args[2]=="h" else self.field+args[2]
        return ""
    raise AssertionError(args)
 def view(self):
    q={"shell":self.sh,"Stop":DriverStop,"require":M["require"]}
    active=M["Bound"](q,self.until,self.clock,self.wait)
    clean=M["Bound"](q,self.until+24.,self.clock,self.wait)
    d=M["driver"](ST,{},active,clean,"0"*16); d.pid="1001"
    return d,active
 def enter(self):
    d,b=self.view();d.editor=lambda:None # real normal dialog already opened
    d.enter(NET,{""},lambda:self.holds.append(self.submit))

class OwnedUI(unittest.TestCase):
 def test_only_known_fixture_names_with_exact_nonce_can_be_submitted(self):
    for key in (M["TXT"],M["M3U"],M["BAD"],M["EMPTY"],M["BLANK"]):
       with self.subTest(key=key):
          g=Guest();d,_=g.view();d.editor=lambda:None
          u=NET.rsplit("/",1)[0]+"/"+M["FILES"][key]
          d.enter(u,{""},lambda:g.holds.append(g.submit))
          self.assertEqual((g.holds,g.field,g.submit),([0],u,1))
    for target in (NET.replace("127.0.0.1","192.0.2.1"),NET.replace("11123","99999"),
                   NET.replace("0"*16,"1"*16),NET.replace("atlas.txt","extra.txt"),
                   NET.replace("atlas.txt","a.mp4"),NET+"?secret=synthetic",NET.rsplit("/",1)[0]+"/../atlas.txt"):
       with self.subTest(target=target):
          g=Guest();d,_=g.view();d.editor=lambda:None
          with self.assertRaisesRegex(ValueError,"URL_SCOPE"):d.enter(target,{""},lambda:g.holds.append(1))
          self.assertEqual((g.keys,g.text,g.holds,g.submit),([],[],[],0))
 def test_used_full_bounded_idle_window_not_old_four_seconds(self):
    g=Guest(latency=5.2);d,_=g.view()
    self.assertIsNotNone(d.snapshot(P,"SettingActivity"))
    self.assertEqual(g.dumps,[12]);self.assertEqual(g.created,set(g.deleted))
 def test_existing_focus_does_not_click_edit_text(self):
    g=Guest();g.enter()
    self.assertEqual(g.keys,["KEYCODE_DPAD_DOWN","KEYCODE_DPAD_CENTER"])
    self.assertEqual((g.holds,g.text,g.submit),([0],["h",NET[7:]],1))
    self.assertEqual(g.created,set(g.deleted))
 def test_focus_only_nav_before_typing_without_center_then_confirm(self):
    g=Guest(start="positive");g.enter()
    self.assertEqual(g.keys,["KEYCODE_DPAD_UP","KEYCODE_DPAD_DOWN","KEYCODE_DPAD_CENTER"])
    self.assertEqual((g.holds,g.submit),([0],1))
 def test_window_change_or_non_exact_text_never_arms_confirm(self):
    for issue,code in (("owner-changed","UI_OWNER_CHANGED"),("changed-before-confirm","EDITOR_CHANGED_BEFORE_CONFIRM")):
        with self.subTest(issue=issue):
            g=Guest(issue=issue)
            with self.assertRaisesRegex(ValueError,code):g.enter()
            self.assertNotIn("KEYCODE_DPAD_CENTER",g.keys)
            self.assertEqual((g.holds,g.submit,g.cache),([],0,{}))
 def test_fixed_idle_null_and_host_timeout_reasons(self):
    for issue,code,latency in (("idle","ANDROID_NOT_IDLE",0.),("null","ANDROID_NULL_ROOT",0.),("","UI_DUMP_HOST_TIMEOUT",13.)):
        with self.subTest(code=code):
            g=Guest(issue=issue,latency=latency);d,_=g.view()
            with self.assertRaisesRegex(ValueError,code):d.snapshot(P,"SettingActivity")
            self.assertEqual((g.submit,g.keys), (0,[]))
 def test_late_nested_wait_cannot_count_as_snapshot(self):
    g=Guest(latency=9.5);d,b=g.view()
    with self.assertRaisesRegex(ValueError,"UI_DUMP_HOST_TIMEOUT"):
        b.wait(lambda:d.snapshot(P,"SettingActivity"),"WAIT",8)
    self.assertLess(g.dumps[0],8.)
    self.assertEqual(g.cache,{})
 def test_owned_name_guard_no_delete_or_dump_when_occupied(self):
    g=Guest(issue="preexisting");d,_=g.view()
    with self.assertRaisesRegex(ValueError,"XML_NAME_OWNED"):d.snapshot(P,"SettingActivity")
    self.assertEqual((g.dumps,g.deleted,g.keys),([],[],[]))

class HomeGuest(Guest):
 def __init__(self,*,issue="",focus="vod",target="setting"):
    super().__init__(start=focus)
    self.page="HomeActivity";self.home_issue=issue;self.target=target
    self.actions=[];self.media_reads=0;self.activate=lambda:None
    self.roles=("vod","live","search","keep","connect","setting") if issue=="live" or (
        target=="live" and issue!="no_live") else ("vod","search","keep","connect","setting")
 def board(self):
    if self.page!="HomeActivity":return super().board()
    root=ET.Element("hierarchy")
    def node(parent,rid,bounds,label="",selected=False,action=False):
       return ET.SubElement(parent,"node",{"package":P,"resource-id":P+":id/"+rid,"bounds":bounds,"text":label,
          "enabled":"true","focused":str(selected).lower(),"focusable":str(action).lower(),"clickable":str(action).lower()})
    top=node(root,"decor","[0,0][640,480]")
    title="AltTitle" if self.home_issue=="wrong_title" else "FongMi-Xray"
    node(top,"title","[18,5][630,38]",title,self.focus=="title",True)
    grid=node(top,"recycler","[0,40][640,475]")
    row=node(grid,"row_content","[5,52][634,145]")
    row.set("class","androidx.leanback.widget.HorizontalGridView")
    roles={"vod":"Vod","live":"Live","search":"Search","keep":"Keep","connect":"Connect","setting":"Setting"}
    if self.home_issue=="duplicate":roles["connect"]="Setting"
    for i,k in enumerate(self.roles):
       x=15+100*i+(2 if self.focus==k else 0)
       card=node(row,"",f"[{x},64][{x+84},138]",selected=self.focus==k,action=True)
       node(card,"text",f"[{x+4},103][{x+77},126]",roles[k])
    return ET.tostring(root,encoding="unicode")
 def sh(self,*args,timeout=4,check=True):
    if args==("dumpsys","window"):
       return "mCurrentFocus=Window{"+self.tag+" u0 "+P+"/.ui.activity."+self.page+"}\n"
    if args==("dumpsys","media_session"):
       assert self.page=="LiveActivity"
       self.media_reads+=1
       position=self.media_reads*900
       return ("MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"
               f"    Fixture {P}/Fixture (userId=0)\n"
               f"      ownerPid=1001, ownerUid=10123, userId=0\n      package={P}\n      active=true\n"
               "      metadata: size=2, description=Atlas593, null, null\n"
               f"      state=PlaybackState {{state=PLAYING(3), position={position}, speed=1.0, updated={position}}}\n")
    if args[:3]==("input","dpad","keyevent"):
       k=args[-1];self.keys.append(k)
       if k=="KEYCODE_DPAD_DOWN" and self.focus=="title":self.focus=self.roles[0]
       elif k=="KEYCODE_DPAD_RIGHT" and self.focus in self.roles[:-1]:
          n=self.roles.index(self.focus)+1
          if self.home_issue=="no_move":pass
          elif self.home_issue=="skip_role":self.focus=self.roles[n+1]
          elif self.home_issue=="owner_changes":self.tag="abcde";self.focus=self.roles[n]
          else:self.focus=self.roles[n]
       elif k=="KEYCODE_DPAD_LEFT" and self.focus in self.roles[1:]:
          self.focus=self.roles[self.roles.index(self.focus)-1]
       elif k=="KEYCODE_DPAD_CENTER" and self.focus==self.target:
          self.page="SettingActivity" if self.target=="setting" else "LiveActivity"
          self.submit+=1;self.actions.append("center")
          self.activate()
       else:raise AssertionError("unexpected Home key or target")
       return N(returncode=0,stdout="")
    return super().sh(*args,timeout=timeout,check=check)

class HomeUI(unittest.TestCase):
 def test_only_ordinary_real_neighbors_on_same_stock_home(self):
    for issue,focus,right in (("","vod",4),("live","title",5)):
       with self.subTest(issue=issue):
          g=HomeGuest(issue=issue,focus=focus);d,_=g.view();d.home_settings()
          expected=(["KEYCODE_DPAD_DOWN"] if focus=="title" else [])+["KEYCODE_DPAD_RIGHT"]*right+["KEYCODE_DPAD_CENTER"]
          self.assertEqual((g.keys,g.page,g.submit),(expected,"SettingActivity",1))
          self.assertEqual(g.cache,{})
 def test_repeated_bounds_or_foreign_home_never_click(self):
    for issue,code,keys in (("wrong_title","HOME_FUNCTION_ROW_NOT_WITNESSED",0),("duplicate","HOME_FUNCTION_ROW_NOT_WITNESSED",0),
                           ("no_move","HOME_FOCUS_NOT_WITNESSED",1),("skip_role","HOME_FOCUS_NOT_WITNESSED",1),
                           ("owner_changes","HOME_OWNER_CHANGED",1)):
       with self.subTest(issue=issue):
          g=HomeGuest(issue=issue);d,_=g.view()
          with self.assertRaisesRegex(ValueError,code):d.home_settings()
          self.assertEqual((len(g.keys),g.submit,g.cache),(keys,0,{}))

class LiveFromHome(unittest.TestCase):
 def test_owned_semantic_live_not_anonymous_card_and_real_http_fence(self):
    movie=M["clip"]()
    expected=hashlib.sha256(movie).hexdigest()
    for start,direction,steps in (("setting","DPAD_LEFT",4),("vod","DPAD_RIGHT",1)):
       with self.subTest(start=start):
          g=HomeGuest(focus=start,target="live")
          d,_=g.view()
          # This supplied parser is used by the real production-shaped
          # Tv.play method. No fake play/emit function substitutes for it.
          d=M["driver"](ST,PROOF,M["Bound"]({"shell":g.sh,"Stop":DriverStop,"require":M["require"]},g.until,g.clock,g.wait),
                            M["Bound"]({"shell":g.sh,"Stop":DriverStop,"require":M["require"]},g.until+24.,g.clock,g.wait),"0"*16)
          d.pid="1001"
          got=[]
          class Handler(BaseHTTPRequestHandler):
             def log_message(self,*a):pass
             def do_GET(self):
                if self.path!="/atlas-test-live.mp4":self.send_error(404);return
                self.send_response(200);self.send_header("Content-Length",str(len(movie)));self.end_headers(); self.wfile.write(movie)
          with ThreadingHTTPServer(("127.0.0.1",0),Handler) as h:
             runner=threading.Thread(target=h.serve_forever,kwargs={"poll_interval":.05},daemon=True);runner.start()
             def act():
                assert g.actions==["fence","center"],g.actions
                with closing(http.client.HTTPConnection("127.0.0.1",h.server_port,timeout=2)) as c:
                   c.request("GET","/atlas-test-live.mp4")
                   r=c.getresponse()
                   assert r.status==200
                   got.append(hashlib.sha256(r.read()).hexdigest())
             g.activate=act
             try:
                self.assertEqual(d.play("Atlas593",lambda _:got==[expected],lambda:g.actions.append("fence"))[2],
                                 ".ui.activity.LiveActivity")
             finally:
                h.shutdown();runner.join(2)
          self.assertEqual(g.keys,["KEYCODE_"+direction]*steps+["KEYCODE_DPAD_CENTER"])
          self.assertGreaterEqual(g.media_reads,2)
          self.assertEqual((g.actions,got),(["fence","center"],[expected]))
 def test_missing_live_never_moves_input_or_starts_http(self):
    g=HomeGuest(issue="no_live",focus="setting",target="live");d,_=g.view()
    with self.assertRaisesRegex(ValueError,"HOME_FUNCTION_NOT_VISIBLE"):
       d.play("Atlas593",lambda _:False,lambda:g.actions.append("fence"))
    self.assertEqual((g.keys,g.actions,g.submit),([],[],0))
 def test_settings_progress_refusal_not_relabelled_into_media_error(self):
    g=HomeGuest();d,_=g.view()
    def stuck(*a,**k):raise ValueError("STORAGE_FOCUS_NO_PROGRESSION")
    d.click=stuck
    with self.assertRaisesRegex(ValueError,"LIVE_MENU_FOCUS_NO_PROGRESSION"):
       d.option("live","SettingActivity",stage="LIVE_MENU")
    self.assertEqual((g.keys,g.actions,g.submit),([],[],0))

class ExistingEditReadBudget(unittest.TestCase):
 def rig(self,*,existing_edit,slow_move=False,scope=170.,foreign=False):
    class SlowGuest(Guest):
        def sh(self,*args,**opts):
            if args[:2]==("uiautomator","dump"):
                self.latency=9.2 if not slow_move or "KEYCODE_DPAD_DOWN" in self.keys else .1
            return super().sh(*args,**opts)
    guest=SlowGuest(start="field" if slow_move else "positive",scope=scope,
                    issue="owner-changed" if foreign else "")
    q={"shell":guest.sh,"Stop":DriverStop,"require":M["require"]}
    active=M["Bound"](q,guest.until,guest.clock,guest.wait)
    clean=M["Bound"](q,guest.until+24.,guest.clock,guest.wait)
    driver=M["driver"](ST,{},active,clean,"0"*16,existing_edit=existing_edit)
    driver.pid="1001"
    return driver,guest

 def choose(self,d):
    d.choose(lambda node:M["label"](node,"positive"),"SettingActivity",stage="SOURCE_EDIT")

 def test_exact_old_8_and_6_second_outer_windows_truncate_one_ordinary_dump(self):
    for moved,prefix in ((False,[]),(True,["KEYCODE_DPAD_DOWN"])):
        with self.subTest(moved=moved):
            driver,g=self.rig(existing_edit=False,slow_move=moved)
            with self.assertRaisesRegex(ValueError,"^L04_IMPORT_UI_DUMP_HOST_TIMEOUT$"):
                self.choose(driver)
            self.assertEqual(g.keys,prefix)
            self.assertEqual(g.submit,0)
            self.assertFalse(g.cache)
            self.assertLess(g.dumps[-1],8.0 if not moved else 6.0)

 def test_edit_scope_reads_same_owned_state_and_sends_each_normal_key_once(self):
    for moved,prefix in ((False,[]),(True,["KEYCODE_DPAD_DOWN"])):
        with self.subTest(moved=moved):
            driver,g=self.rig(existing_edit=True,slow_move=moved)
            self.choose(driver)
            self.assertEqual(g.keys,prefix+["KEYCODE_DPAD_CENTER"])
            self.assertEqual(g.submit,1)
            self.assertFalse(g.cache)
            self.assertTrue(all(x>=9.2 for x in g.dumps))
            self.assertEqual(len(g.created),len(g.deleted))

 def test_active_deadline_caps_the_revised_read_and_wrong_owner_never_gets_a_key(self):
    for opts,why in (({"scope":8.4},"L04_IMPORT_SOURCE_EDIT_UI_DUMP_HOST_TIMEOUT"),
                     ({"foreign":True},"L04_IMPORT_UI_OWNER_CHANGED")):
        with self.subTest(opts=opts):
            driver,g=self.rig(existing_edit=True,**opts)
            with self.assertRaisesRegex(ValueError,"^"+why+"$"):self.choose(driver)
            self.assertEqual(g.keys,[])
            self.assertEqual(g.submit,0)
            self.assertFalse(g.cache)
            self.assertEqual(len(g.created),len(g.deleted))


if __name__=="__main__":unittest.main(verbosity=2)
