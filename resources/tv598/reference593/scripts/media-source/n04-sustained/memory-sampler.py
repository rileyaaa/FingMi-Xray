"""Optional N04 memory sampler; no new signatures, writes or Android permissions."""
from pathlib import Path
import runpy
from subprocess import SubprocessError

M=runpy.run_path(str(Path(__file__).resolve().with_name("owned-meminfo.py")))
A=M["State"]
HOME="HOME"
WINDOW_MS=24_000

def playing(x):
    p=x.player
    return A(x.pid,x.window,p.record_tag,M["SESSION"] if p.title=="TITLE_MATCH" else "",
             x.stamp,p.status,False)

class Sampler:
    def __init__(self,io,first,home,*,runner_stop,scope=False):
        if (scope is not True or not isinstance(runner_stop,type) or not issubclass(runner_stop,Exception)
                or runner_stop is Exception or io.target!=home or io.deadline-io.now()<285):
            raise M["Rejected"]("N04_MEMORY_SAMPLER_SCOPE")
        self.io=io
        self.trace=M["Trace"](playing(first),home.home_window)
        self.stop=(M["Rejected"],ValueError,OSError,SubprocessError,runner_stop)
        self.pending=None
        self.ruled_out=False
        self.attempts=0
    def read(self):
        if self.attempts>=4 or self.io.deadline-self.io.now()<12:
            raise M["Rejected"]("N04_MEMORY_BUDGET")
        self.attempts+=1
        r=self.io.cmd(*M["allowed_command"](30,self.trace.start.pid),timeout=1.5,check=False)
        if getattr(r,"returncode",None)!=0 or type(getattr(r,"stdout",None)) is not str:
            raise M["Rejected"]("N04_MEMORY_COMMAND")
        return r.stdout
    def observe(self,capture):
        if self.ruled_out:return
        try:
            sample=playing(capture)
            if self.pending is not None:
                a,data=self.pending;self.pending=None
                self.trace.add_play(a,sample,data)
                return
            if self.trace.ready(sample.guest) is None:return
            if ((sample.pid,sample.window,sample.record,sample.name,sample.presentation)
                !=(self.trace.start.pid,self.trace.start.window,self.trace.start.record,M["SESSION"],"PLAYING")):
                raise M["Rejected"]("N04_MEMORY_OWNER")
            if self.io.deadline-self.io.now()<WINDOW_MS/1000:return
            self.pending=(sample,self.read())
        except self.stop:
            self.ruled_out=True;self.pending=None
    def finish(self,verified_release,post_check=None):
        if self.ruled_out or self.pending is not None:return None
        try:self.trace.released(verified_release.stamp)
        except self.stop:return None
        if callable(post_check) and self.io.deadline-self.io.now()>=12:
            try:
                before=post_check()
                if before is not None:
                    raw=self.read()
                    after=post_check()
                    if after is not None:
                        h=lambda v:A(v.pid,v.window,"","",v.stamp,HOME,
                            v.session_absent is True and v.service_absent is True and v.new_body_after_return is False)
                        self.trace.add_home(h(before),h(after),raw)
            except self.stop:
                pass # optional Home stat never erases complete playing stats or changes N04 results
        return self.trace.export()

class Adapter:
    def __init__(self,io,first,home,store,runner_stop):
        self.store=store
        try:self.probe=Sampler(io,first,home,runner_stop=runner_stop,scope=True)
        except M["Rejected"]:self.probe=None
    def observe(self,x):
        if self.probe is not None:self.probe.observe(x)
    def after_evidence(self,released,post_check):
        self.store(self.probe.finish(released,post_check) if self.probe is not None else None)
