"""Restricted P06 synthetic initial media transport, separate from P05 complete-body proof."""
import hashlib,math,threading

ASSET="/atlas-ep02.mkv"
INITIAL_BYTES=512*1024
MIN_SIZE=1024*1024
MAX_SIZE=6*1024*1024
# This validator approves only the short list of expected generated payload constraints.
# A separate same-job sealed fixture/FFprobe proof must generate the byte/hash pins.
def validate(raw,size,digest):
    return (type(raw) is bytes and type(size) is int and MIN_SIZE<=size<=MAX_SIZE and
            raw.startswith(b"\x1a\x45\xdf\xa3") and len(raw)==size and type(digest) is str and
            hashlib.sha256(raw).hexdigest()==digest)

class InitialCoverage:
    def __init__(self,base,asset,size):
        if asset!=ASSET or type(size) is not int or not MIN_SIZE<=size<=MAX_SIZE:
            raise ValueError("P06_AUDIO_ASSET_SCOPE")
        self.base,self.clock,self.size=base,base.clock,size
        self.fence=None
        self.mistimed=self.inconsistent=False
        self.parts=[]
        self.starts=0
        self.lock=threading.Lock()
    def __getattr__(self,name):return getattr(self.base,name)
    def arm(self):
        with self.lock:
            if self.fence is not None or self.mistimed:raise ValueError("P06_AUDIO_EARLY_MEDIA")
            self.fence=self.clock()
            return self.fence
    def start_media(self,kind,at):
        self.base.start_media(kind,at)
        if kind==ASSET:
            with self.lock:
                if self.fence is None or not isinstance(at,(int,float)) or not math.isfinite(at) or at<=self.fence:
                    self.mistimed=True
                elif self.starts>96:
                    self.inconsistent=True
                else:self.starts+=1
    def complete_span(self,kind,at,low,high,size):
        if kind!=ASSET:return
        with self.lock:
            if self.fence is None or self.mistimed or self.inconsistent or self.starts<1 or at<=self.fence:return
            if size!=self.size or not (type(low) is int and type(high) is int and 0<=low<high<=size):
                self.inconsistent=True
                return
            # Only continuous useful bytes from zero are required to witness the exact input.
            # Does not claim the whole 155-second file was fetched or heard.
            if low>=INITIAL_BYTES:return
            seg=[]
            for a,b in sorted((*self.parts,(low,min(high,INITIAL_BYTES)))):
                if seg and a<=seg[-1][1]:seg[-1]=(seg[-1][0],max(b,seg[-1][1]))
                else:seg.append((a,b))
            if len(seg)>64:self.inconsistent=True;return
            self.parts=seg
    def proved_initial_body(self):
        with self.lock:return (not self.inconsistent and not self.mistimed and self.starts>0 and
                                self.parts==[(0,INITIAL_BYTES)])
