from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import runpy,time,unittest
S=runpy.run_path(str(Path(__file__).with_name("entry.py")))
L=S["L"]
class Test(unittest.TestCase):
    def test_stock_lease(self):
        for mode in ("ok","wrong-ak","wrong-abi","wrong-api","wrong-stamp","other-interface",
                     "reverse-in-use","not-cleared","incomplete","short","prior-product"):
            with self.subTest(mode=mode):
                timeline=[];marks=[]
                props={"sys.boot_completed":"1","ro.build.version.sdk":"30","ro.kernel.qemu":"1",
                       "ro.dalvik.vm.native.bridge":"libndk_translation.so"}
                if mode=="wrong-api":props["ro.build.version.sdk"]="28"
                m={"abi":"arm64-v8a","attempt":1,"api":30,"apk":"f"*64,"generator":S["GENERATOR"]}
                if mode=="wrong-abi":m["abi"]="armeabi-v7a"
                if mode=="wrong-stamp":m["generator"]="c"*40
                if mode=="prior-product":m["generator"]="7263124fa3c839d04ed2dda4eb4e33b04e70359e"
                reverse_state=["bad" if mode=="reverse-in-use" else ""]
                def shell(*x,timeout):
                    self.assertEqual(x[0],"getprop")
                    return props[x[1]]
                def adb(*x,timeout):
                    self.assertEqual(x,("reverse","--list"))
                    return reverse_state[0]
                @contextmanager
                def reverse(tv,port):
                    self.assertGreater(port,1024);timeline.append("owned reverse")
                    reverse_state[0]="temporary"
                    try:yield
                    finally:
                        timeline.append("reverse cleanup")
                        if mode!="not-cleared":reverse_state[0]=""
                def setup(a):self.assertTrue(a.endswith("/atlas-profiles.json"));timeline.append("setup")
                def switch(a,b):self.assertEqual((a,b),("north","south"));timeline.append("normal B")
                g=SimpleNamespace(setup=setup,switch=switch,home=lambda a:a=="south",d=None)
                def flow(_g,wire,wait,report,cut):
                    self.assertGreater(cut-time.monotonic(),80)
                    for fact in L["PARTS"][:2 if mode=="incomplete" else 3]:report(fact)
                    timeline.append("measured")
                    return mode!="incomplete"
                original=L["flow"];L["flow"]=flow
                try:
                    params=({"shell":shell,"adb":adb,"wait":None},
                            {"Fixture":lambda origin,*args:SimpleNamespace(origin=origin),
                             "BOOT":"/atlas-profiles.json","reverse":reverse},
                            {},{},g,m,marks.append)
                    kwargs={"deadline":time.monotonic()+(479 if mode=="short" else 500),
                            "installed":lambda sh,x:x==m["apk"] and mode!="wrong-ak",
                            "interfaces":lambda:[(1,"lo")]+([(2,"eth0")] if mode=="other-interface" else [])}
                    if mode=="ok":
                        self.assertEqual(S["run"](*params,**kwargs),S["FINAL"])
                        self.assertEqual(timeline,["owned reverse","setup","normal B","measured","reverse cleanup"])
                        self.assertEqual(marks,list(L["PARTS"][:2]))
                    else:
                        with self.assertRaises(L["Refused"]):S["run"](*params,**kwargs)
                        self.assertNotIn(S["FINAL"],marks)
                        if mode not in ("not-cleared","incomplete"):self.assertEqual(timeline,[])
                        else:self.assertEqual(timeline[-1],"reverse cleanup")
                finally:L["flow"]=original
if __name__=="__main__":unittest.main(verbosity=2)
