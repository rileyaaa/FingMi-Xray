"""Local P07 bridge candidate: no signer, install or ADB of its own."""
from pathlib import Path
from runpy import run_path
from hashlib import sha1

D=Path(__file__).resolve().parent
p=D/"proof.py"
b=p.read_bytes()
if sha1(f"blob {len(b)}\0".encode()+b).hexdigest()!="4370d40d38cb8fa8e3bfe42afde2b881c929672c":
    raise ValueError("P07_PROOF_PIN")
P=run_path(str(p))
F=run_path(str(D/"foreground.py"))
KEY={P["PAUSE"]:("DPAD_CENTER_PAUSE","KEYCODE_DPAD_CENTER"),
     P["PLAY"]:("DPAD_CENTER_RESUME","KEYCODE_DPAD_CENTER"),
     P["FORWARD"]:("DEDICATED_FORWARD","KEYCODE_MEDIA_FAST_FORWARD"),
     P["REWIND"]:("DEDICATED_REWIND","KEYCODE_MEDIA_REWIND")}

class OwnedKeys:
    """Callbacks are supplied by a future exact stock Android bridge.

    sample returns the contracted fresh same-WMS same-session immutable
    Fullscreen reading. settle runs two cap-bounded read-only samples;
    recheck returns independent live WMS owner+PID+MediaSession, not XML.
    deliver encloses one ordinary public user key between two guest
    monotonic stamps and returns None if command acceptance is unknown.
    For any failed decision the run stops. No retry, key list fallback,
    service command, local gain change or other authority is introduced.
    """
    def __init__(self,device,settle,recheck,deliver,guest_stamp):
        self.device=device; self.settle=settle; self.recheck=recheck
        self.deliver=deliver; self.guest_stamp=guest_stamp; self.sent=[]
    def read(self):return self.device.read()
    def wait(self,f,s):return self.device.wait(f,s)
    def current_body_and_focus(self):return self.device.current_body_and_focus()
    def back_and_release(self,last):return self.device.back_and_release(last)
    def key(self,key,before):
        if (len(self.sent)>=4 or key!=P["KEYS"][len(self.sent)] or type(before) is not P["Reading"]):
            P["fail"]("OWNED_CENTER_SCOPE")
        action,wire=KEY[key]
        a,b=self.settle(action)
        if type(a) is not F["Reading"] or type(b) is not F["Reading"]:
            P["fail"]("OWNED_CENTER_SURFACE_UNWITNESSED")
        q=b.owner
        if (q.window,q.pid,q.record,q.title)!=(before.window,before.pid,before.record,before.title):
            P["fail"]("OWNED_CENTER_OWNER_CHANGED")
        now=self.device.read()
        if (not P["same"](before,now) or before.status!=now.status or now.published<before.published or
            (now.status=="PAUSED" and abs(now.position-before.position)>120)):
            P["fail"]("OWNED_CENTER_SESSION_CHANGED")
        if not F["eligible"](a,b,self.recheck(),action,self.guest_stamp()):
            P["fail"]("OWNED_CENTER_LAST_READ_REFUSED")
        self.sent.append(wire)  # single dispatch even if the command's ack is lost.
        bounds=self.deliver(wire)
        if (type(bounds) is not tuple or len(bounds)!=2 or any(type(i) is not int for i in bounds)
            or not (now.device<=bounds[0]<=bounds[1]<=bounds[0]+3000)):
            P["fail"]("OWNED_CENTER_ACK_UNWITNESSED")
        return P["Event"](key,*bounds,before)
