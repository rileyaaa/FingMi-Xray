import pathlib,runpy,types,unittest
D=pathlib.Path(__file__).resolve().parent
N=runpy.run_path(str(D/"wall-stock-settings.py"))
PKG=N["PKG"]; PREFIX=N["PREFIX"]
URL="http://127.0.0.1:9803/a.gif"
ERR="Current Notification Manager state:\n  Toast Queue:\n    TextToastRecord{10ab 5002:"+PKG+"/u0a155 token=fixture text=配置取得失敗\\nExample \u2013 invalid wallpaper duration=1}\n\n  misc:"
class App:
    def __init__(self,flaw=""):
        self.flaw=flaw;self.activity="HomeActivity";self.token="home";self.input=""; self.trace=[]
    def home_settings(self):
        assert self.activity=="HomeActivity"
        self.activity,self.token="SettingActivity","plain"
    def screen(self,cls):
        assert cls==self.activity
        return self.token
    def screen_view(self):
        return types.SimpleNamespace(owner=self.token,nodes=[{"resource-id":PREFIX+"wall","enabled":"true"}])
    def snapshot(self,pkg,cls):
        assert pkg==PKG
        return self.screen_view() if self.activity==cls and self.token=="plain" else None
    def owns(self,pkg,cls):
        return self.token if self.activity==cls and pkg==PKG else None
    def wait(self,f,m,t):
        r=f()
        if not r:raise ValueError(m)
        return r
    def choose(self,match,activity,*,anchor):
        assert activity=="SettingActivity" and anchor==self.token and match({"resource-id":PREFIX+"wall"})
        self.trace.append("open wall")
        if self.flaw!="same plain window":self.token="dialog"
    def editor_view(self):
        attrs={"resource-id":PREFIX+"text","class":"android.widget.EditText","focused":"true","text":self.input}
        if self.flaw=="unproven field":attrs["focused"]="false"
        return self.token,attrs
    def editor_focus(self,node):return node
    def confirm_source(self,who,url,report):
        assert who==self.token=="dialog" and url==self.input
        report()  # the exact stock replay does this before its one input command
        self.trace.append("confirmed")
        self.token="plain"
    def key(self,who,key):
        assert who==self.token=="plain" and key=="BACK"
        self.trace.append("back");self.activity,self.token="HomeActivity","home"
    def sh(self,*a,timeout):
        if a==("pidof",PKG):return "5002"
        if a==("dumpsys","notification"):return ERR
        assert a[:2]==("input","text")
        if self.flaw=="wrong expansion" and a[2]=="h":self.input="literal h"
        elif a[2]=="h":self.input="http://"
        else:self.input+=a[2]
        self.trace.append(a)
class Cases(unittest.TestCase):
    def ordinary(self,app):
        return N["Ordinary"](app,pid="5002",home_token=lambda:None,photo=lambda c:None,
              clean=lambda o,c:False,route_clear=lambda:True,ms=lambda:34500)
    def test_actually_focused_tv_dialog_uses_allowed_source_only(self):
        app=App(); d=self.ordinary(app);r=d.normal_settings_save(URL,"/a.gif",lambda:34500)
        self.assertEqual(app.trace,["open wall",("input","text","h"),("input","text","127.0.0.1:9803/a.gif"),"confirmed"])
        self.assertTrue(r.same_app)
        self.assertEqual(r.path,"/a.gif")
    def test_late_arm_refuses_before_actual_confirmation_input(self):
        a=App();d=self.ordinary(a)
        def late():raise ValueError("A06_WALL_CONFIRM_CUTOFF_NOT_RUN")
        with self.assertRaisesRegex(ValueError,"CONFIRM_CUTOFF_NOT_RUN"):
            d.normal_settings_save(URL,"/a.gif",late)
        self.assertNotIn("confirmed",a.trace)
        self.assertEqual(d.previous,[])
    def test_same_pinned_journey_namespace_is_returned(self):
        app=App()
        copy=runpy.run_path(str(D/"wall-journey.py"))
        self.assertIsNot(copy["Ack"],N["S"]["Ack"])
        d=N["Ordinary"](app,pid="5002",home_token=lambda:None,photo=lambda _:None,
            clean=lambda *_:False,route_clear=lambda:True,ms=lambda:34500,contract=copy)
        self.assertIs(type(d.normal_settings_save(URL,"/a.gif",lambda:34500)),copy["Ack"])
    def test_boundary_and_wrong_editor_do_not_confirm(self):
        for flaw,url in (("wrong expansion",URL),("same plain window",URL),("unproven field",URL),
                         ("",URL+"/other"),("",URL.replace("127.0.0.1","my-actual-host.invalid"))):
            a=App(flaw);d=self.ordinary(a)
            with self.assertRaisesRegex(ValueError,"A06_WALL_"):d.normal_settings_save(url,"/a.gif",lambda:34500)
            self.assertNotIn("confirmed",a.trace)
    def test_android_notification_only_live_app_same_pid_and_error_prefix(self):
        self.assertTrue(N["notified"](ERR,"5002"))
        self.assertFalse(N["notified"](ERR,"5003"))
        self.assertFalse(N["notified"](ERR.replace("Toast Queue","Historical Queue"),"5002"))
        self.assertFalse(N["notified"](ERR.replace("配置取得失敗","Unauthored"),"5002"))
        self.assertFalse(N["notified"](ERR.split("\n\n")[0],"5002"))
        self.assertFalse(N["notified"](ERR.replace("\n\n",("\n"+ERR.splitlines()[2]+"\n\n")),"5002"))
if __name__=="__main__":unittest.main(verbosity=2)
