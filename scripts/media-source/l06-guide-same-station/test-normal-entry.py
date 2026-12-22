import pathlib,runpy,sys
a=runpy.run_path(str(pathlib.Path(__file__).with_name("normal_entry.py")))
actual=runpy.run_path(sys.argv[1])
setup={k:actual[k] for k in ("exact_import_source",)}
route="http://127.0.0.1:15093/atlas-import-0987654321abcdef/atlas.m3u"
class Fake:
    def __init__(self,issue=""):self.issue=issue;self.steps=[];self.t=30.;self.owner_reads=0
    def add(self,k):self.steps.append(k);self.t+=.06
    def home_settings(self):self.add("settings")
    def enter(self,q,old,arm):
        assert q==route and old=={""}
        self.add("editor")
        if self.issue!="no-catalogue-fence":arm()
    def selected(self,s,loaded):
        assert s==route
        self.add("selected")
        if not loaded():raise ValueError("catalogue not admitted")
    def back_to_home(self):self.add("back-home")
    def home_function(self,k,arm):
        assert k=="live";self.add("stock-live-function");arm()
    def screen(self,k):assert k=="LiveActivity";self.add("screen")
    def owner(self):
        self.owner_reads+=1
        return 93,"different-window" if self.owner_reads==2 and self.issue=="changed-live" else "valid-current-window"
    def media_gate(self,t):
        assert t==self.t and self.steps[-1]=="stock-live-function"
        return self.issue!="no-media-fence"
    def got_source(self,t):
        assert t<self.t and self.steps[-1]=="selected"
        return self.issue!="missing-catalogue"
    def run(self,s=route):
        return a["enter"](setup=setup,driver=self,route=s,prior_pid=93,deadline=205.,
             live_owner=self.owner,stock_same=lambda:self.issue!="unverified APK",
             media_clock_fence=self.media_gate,confirm_catalogue=self.got_source,clock=lambda:self.t)
f=Fake()
assert f.run()==(93,"valid-current-window") and f.steps==["settings","editor","selected","back-home","stock-live-function","screen"]
for issue,s,n in (("",route.replace("127.0.0.1","example.invalid"),0),("",route.replace("atlas.m3u","failure.json"),0),
        ("unverified APK",route,0),("no-catalogue-fence",route,2),("missing-catalogue",route,3),
        ("no-media-fence",route,5),("changed-live",route,6)):
    f=Fake(issue)
    try:f.run(s)
    except ValueError:pass
    else:raise AssertionError("wrong entry accepted")
    assert len(f.steps)==n,(issue,f.steps)
print("L06_SAME_CHANNEL_NORMAL_ENTRY 8/8; exact normal TV import URL guard + fake device handoff")
