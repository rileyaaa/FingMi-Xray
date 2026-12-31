"""Disposable API30 stock V02 wrapper; use only after package/receipt verification."""
from pathlib import Path
import re
import runpy
import socket
import time
import xml.etree.ElementTree as ET

C=runpy.run_path(str(Path(__file__).resolve().with_name("v02-filter-normal.py")))
W=C["W"]
PKG=C["PKG"]
PORT=re.compile(r"[1-9][0-9]{3,4}")
URL=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})/tv593-category[.]json")
HINTS={"","Please enter the config…","請輸入配置…","请输入配置…"}
WORK_MIN=735
RESERVE=55

def need(ok,reason):
    if not ok:raise ValueError(reason)

def output(o):
    return o.stdout.strip() if getattr(o,"returncode",None)==0 and type(o.stdout) is str else None

def scope(scope,deadline):
    return (type(scope) is tuple and scope==("V02_FILTER", "arm64-v8a", 30, "1", True, True)
            and type(scope[2]) is int and all(type(x) is bool for x in scope[-2:])
            and type(deadline) is float and WORK_MIN+RESERVE<=deadline-time.monotonic()<=1120
            and {name for _,name in socket.if_nameindex()}=={"lo"})

def driver(tv,storage,cut):
    raw=tv["shell"]
    def shell(*args,timeout=20,check=True):
        rest=cut-time.monotonic()
        need(rest>.35,"V02_LOCAL_ACTIVE_DEADLINE")
        answer=raw(*args,timeout=min(timeout,rest-.10),check=check)
        need(time.monotonic()<cut,"V02_LOCAL_ACTIVE_DEADLINE")
        return answer
    class Owned(storage["Driver"]):
        def snapshot(self,pkg=PKG,cls=None):
            need(pkg==PKG and cls in (None,"HomeActivity","SettingActivity","VodActivity"),"V02_LOCAL_VIEW_SCOPE")
            self.check()
            a=self.owns(pkg,cls)
            if a is None or a[2].rsplit(".",1)[-1] not in ("SettingActivity","HomeActivity","VodActivity"):
                return None
            need(cut-time.monotonic()>=24,"V02_LOCAL_VIEW_BUDGET")
            leaf=f"/data/local/tmp/atlas593-v02-{time.monotonic_ns()}.xml"
            try:
                ok=output(self.sh("uiautomator","dump",leaf,timeout=12,check=False))
                if ok!="UI hierchary dumped to: "+leaf:
                    return None
                text=output(self.sh("cat",leaf,timeout=2,check=False))
                if text is None or len(text)>180000 or "<!" in text:return None
                try:tree=ET.fromstring(text)
                except ET.ParseError:return None
                if (tree.tag!="hierarchy" or len(tree)!=1 or tree[0].tag!="node"
                        or tree[0].get("package")!=pkg or any(n.get("focused")=="true" and n.get("package")!=pkg
                                                          for n in tree.iter("node"))):
                    return None
                nodes=storage["clean_nodes"](text,pkg)
            finally:
                gone=raw("rm","-f",leaf,timeout=2,check=False)
                need(getattr(gone,"returncode",None)==0,"V02_LOCAL_VIEW_CLEANUP")
            return storage["Surface"](a,nodes) if nodes and self.owns(pkg,cls)==a else None
    return Owned(dict(tv,shell=shell),cut)

def config(d,wire,address,vod):
    need(type(address) is str and URL.fullmatch(address) is not None,"V02_LOCAL_CONFIG_BOUNDARY")
    home=C["focus_home_setting"](d,vod)
    d.key(home,"DPAD_CENTER")
    setting=d.screen("SettingActivity")
    d.click(lambda n:C["rid"](n,"vod"),cls="SettingActivity",anchor=setting)
    def editor():
        s=d.snapshot(PKG,"SettingActivity")
        if s is None or s.owner==setting:return None
        node=C["uniq"](n for n in s.nodes if C["rid"](n,"text") and n.get("class")=="android.widget.EditText")
        if node is None:return None
        if C["uniq"](n for n in s.nodes if C["rid"](n,"positive") and n.get("clickable")=="true") is None:
            return None
        return s.owner,node.get("text",""),node.get("focused")=="true",C["bounds"](node)
    current=d.wait(editor,"V02_LOCAL_CONFIG_EDITOR",10)
    need(current[1] in HINTS and current[2] is True and current[3] and editor()==current,
         "V02_LOCAL_CONFIG_EDITOR_NOT_EMPTY_OR_FOCUSED")
    # ConfigDialog.detect("h") itself appends "ttp://". A literal full
    # URL entered one key at a time would duplicate that prefix.
    d.sh("input","text","h",timeout=4)
    prefix=d.wait(lambda:(x if (x:=editor()) and x[1]=="http://" else None),"V02_LOCAL_CONFIG_PREFIX",8)
    need(prefix==editor() and (prefix[0],prefix[2],prefix[3])==(current[0],True,current[3]),
         "V02_LOCAL_CONFIG_PREFIX_CHANGED")
    d.sh("input","text",address[7:],timeout=4)
    now=d.wait(lambda:(x if (x:=editor()) and x[1]==address else None),"V02_LOCAL_CONFIG_TEXT",9)
    need(now==editor() and (now[0],now[2],now[3])==(current[0],True,current[3]),"V02_LOCAL_CONFIG_CHANGED")
    d.click(lambda n:C["rid"](n,"positive"),cls="SettingActivity",anchor=current[0])
    d.wait(lambda:wire.bootstrap_seen("config"),"V02_LOCAL_CONFIG_RESPONSE",12)
    need(d.screen("SettingActivity")==setting,"V02_LOCAL_CONFIG_RETURN")
    d.back(setting)
    need(d.screen("HomeActivity")==home,"V02_LOCAL_CONFIG_HOME")

def use_reverse(tv,port,action):
    # Establish exactly one temporary binding, prove ownership, restore original list.
    need(type(port) is int and PORT.fullmatch(str(port)) and port<=65535,"V02_LOCAL_REVERSE_SCOPE")
    name="tcp:"+str(port)
    adb=tv["adb"]
    before=adb("reverse","--list",timeout=4)
    need(isinstance(before,str) and not before.strip(),"V02_LOCAL_REVERSE_PREEXISTING")
    try:
        # A failed acknowledgement does not guarantee adb did not bind.
        # The exact list was empty immediately before the only dispatch;
        # even then only remove a sole matching pair owned by this fixture.
        adb("reverse","--no-rebind",name,name,timeout=5)
        now=adb("reverse","--list",timeout=4)
        fields=now.strip().split()
        need(len(fields)==3 and fields[1:]==[name,name],"V02_LOCAL_REVERSE_OWNERSHIP")
        return action()
    finally:
        current=adb("reverse","--list",timeout=4)
        fields=current.strip().split()
        if len(fields)==3 and fields[1:]==[name,name]:
            adb("reverse","--remove",name,timeout=4)
        need(adb("reverse","--list",timeout=4)==before,"V02_LOCAL_REVERSE_RESTORE")

def run(tv,storage,vod,scope_facts,report,*,deadline):
    need(scope(scope_facts,deadline) and callable(report),"V02_LOCAL_SCOPE_NOT_RUN")
    sh=tv["shell"]
    need(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and sh("getprop","ro.build.version.sdk",timeout=3)=="30",
         "V02_LOCAL_DEVICE_NOT_RUN")
    valid=sh("pidof",PKG,timeout=3)
    need(type(valid) is str and W["PID"].fullmatch(valid),"V02_LOCAL_PRODUCT_PID")
    cut=deadline-RESERVE
    d=driver(tv,storage,cut);d.pid=valid
    marks=[]
    def witness(step):
        order=W["STEPS"]+("NORMAL_EXIT",)
        n=len(marks)
        need(n<len(order) and order[n]==step,"V02_LOCAL_PHASE_ORDER")
        marks.append(step)
        if step!="NORMAL_EXIT":report(step)
    with W["loopback"]() as (port,wire):
        def visit():
            config(d,wire,f"http://127.0.0.1:{port}"+W["ROOT"],vod)
            d.wait(lambda:wire.bootstrap_seen(W["NORTH"]),"V02_LOCAL_INITIAL_HOME_BODY",12)
            C["Normal"](d,vod,wire,cut).test(witness)
        use_reverse(tv,port,visit)
    need(tuple(marks)==W["STEPS"]+("NORMAL_EXIT",),"V02_LOCAL_INCOMPLETE")
    report("NORMAL_EXIT")
    return True
