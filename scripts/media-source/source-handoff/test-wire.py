import json,runpy,time,unittest,urllib.request
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
P=runpy.run_path(str(Path(__file__).with_name("wire.py")))
L=P["L"]
class Fixture:
    def __init__(self,origin):self.origin=origin
    def resolve(self,verb,path,span):
        if (verb!="GET" or span or path not in (
                "/north/config.json","/south/config.json","/south/api.json","/south/api.json?ac=detail&t=1&pg=1","/north/api.json")):
            return None
        p="north" if path.startswith("/north/") else "south"
        k="config" if path.endswith("config.json") else "category" if '?' in path else "home"
        return p,k,P["safe_json"]({"sites":[],"kind":k}),"application/json",200,None
def wait(f,why,n):
    end=time.monotonic()+min(n,1)
    while time.monotonic()<end:
        if v:=f():return v
        time.sleep(.008)
    raise L["Refused"](why)
def get(origin,path,header=None,*,timeout=2):
    h={} if header is None else {P["HEAD"]:header}
    with urllib.request.urlopen(urllib.request.Request(origin+path,headers=h),timeout=timeout) as r:
        return json.loads(r.read())
class Wire(unittest.TestCase):
    def test_real_receipts(self):
        for mode in ("normal","normal-a-ledger-delayed","normal-b-ledger-delayed","wrong-b-header","late-a-route"):
            with self.subTest(mode=mode),P["scoped"](Fixture) as (origin,j,armed):
                self.assertNotIn("headers",get(origin,"/north/config.json")) # warm seed is unchanged
                self.assertEqual(get(origin,"/south/config.json")["headers"],P["one_header"](P["MARK"]))
                worker=[];late=[];marks=[]
                original_complete=j.complete
                def delayed_complete(i,*,closed):
                    with j.lock:kind=j.rows[i].kind
                    if armed.is_set() and (mode,kind) in (("normal-a-ledger-delayed","A_CONFIG"),("normal-b-ledger-delayed","B_HOME")):
                        # Socket body is already flushed. Model the real worker
                        # yielding before recording its own completion.
                        time.sleep(.2)
                    return original_complete(i,closed=closed)
                j.complete=delayed_complete
                armed.set()
                def async_a():
                    path=get(origin,"/north/config.json")["headers"].split(origin,1)[1]
                    late.append(get(origin,path))
                def select(target,*_args,**_kw):
                    if target=="north":
                        t=Thread(target=async_a,daemon=True);worker.append(t);t.start()
                    else:
                        self.assertTrue(j.open.is_set())
                        self.assertEqual(get(origin,"/south/config.json")["headers"],P["one_header"](P["MARK"]))
                    return "owned_setting"
                def warm(_):get(origin,"/south/api.json",P["MARK"])
                def browse():
                    h="north-retired" if mode=="wrong-b-header" else P["MARK"]
                    if mode=="late-a-route":get(origin,"/north/api.json")
                    get(origin,"/south/api.json?ac=detail&t=1&pg=1",h)
                d=SimpleNamespace(select=select,dismiss_progress_once=lambda _o:None,confirm_warm_b=warm,
                                  proceed_category_b=browse,exit_same_owner=lambda:True)
                if mode.startswith("normal"):
                    self.assertTrue(L["flow"](d,j,wait,marks.append,time.monotonic()+100.))
                    self.assertEqual(tuple(marks),L["PARTS"])
                else:
                    with self.assertRaises(L["Refused"]):
                        L["flow"](d,j,wait,marks.append,time.monotonic()+100.)
                    self.assertEqual(tuple(marks),L["PARTS"][:2])
                worker[0].join(2);self.assertFalse(worker[0].is_alive())
                self.assertEqual(late,[P["one_header"]("north-retired")])
if __name__=="__main__":unittest.main(verbosity=2)
