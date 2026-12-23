"""Same original settings window after the existing, pin-verified TV config flow."""
PKG="com.fongmi.android.tv"
ALLOWED=frozenset(("pid","owns","snapshot","wait","key","sh","back"))

def need(ok,why):
    if not ok:raise ValueError("V02_LOCAL_CONFIG_RETURN_"+why)

class Reader:
    def __init__(self,driver,wire):
        self.d,self.wire=driver,wire
        self.original=self.editor=None
    def __getattr__(self,name):
        if name not in ALLOWED:raise AttributeError(name)
        return getattr(self.d,name)
    def click(self,select,*,cls,anchor):
        need(cls=="SettingActivity" and self.original is not None,"SCOPE")
        if anchor!=self.original:
            need(self.editor is None and self.d.owns(PKG,cls)==anchor,"EDITOR_CHANGED")
            self.editor=anchor
        return self.d.click(select,cls=cls,anchor=anchor)
    def screen(self,cls):
        need(cls in ("SettingActivity","HomeActivity"),"SCOPE")
        if cls=="HomeActivity":return self.d.screen(cls)
        if self.original is None:
            self.original=self.d.screen(cls)
            return self.original
        need(self.editor is not None and self.wire.bootstrap_seen("config"),"NO_COMPLETE_BODY")
        def read():
            current=self.d.window()
            if current is None:return None
            need(current in (self.original,self.editor),"FOREIGN")
            owner=self.d.owns(PKG,cls)
            need(owner in (None,self.original,self.editor),"FOREIGN")
            return self.original if current==owner==self.original else None
        owned=self.d.wait(read,"V02_LOCAL_CONFIG_RETURN",10)
        need(owned==self.original and read()==owned,"CHANGED")
        return owned

def seed(actor,driver,wire,address,vod):
    return actor(Reader(driver,wire),wire,address,vod)
