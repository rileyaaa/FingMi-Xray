"""Standard private, time-bounded UI snapshot for the one synthetic player."""
import re
import secrets
import time

FILE=re.compile(r"/data/local/tmp/atlas-593-view-stage-[0-9a-f]{32}[.]xml\Z")
LIMIT=180000

def sample(shell,own,deadline,*,cleanup_deadline,now=time.monotonic,random=secrets.token_hex):
    # Only the exact attested active VideoActivity may start a read; no
    # fallback to another app or another window.
    before=own()
    if before is None or deadline-now()<4 or cleanup_deadline-deadline<10:return None
    path=f"/data/local/tmp/atlas-593-view-stage-{random(16)}.xml"
    if FILE.fullmatch(path) is None:return None
    def call(cut,*a,limit):
        remaining=cut-now()
        if remaining<.2:raise ValueError("P06_PRIVATE_DETAIL_BUDGET")
        return shell(*a,timeout=min(limit,remaining),check=False)
    def absent(cut,mode):
        x=call(cut,"test",mode,path,limit=2)
        return x.returncode==1 and x.stdout==""
    # Do not touch anything if known fresh ownership is not established.
    if not absent(deadline,"-e") or not absent(deadline,"-L"):return None
    if own()!=before or now()>=deadline:return None
    try:
        written=call(deadline,"uiautomator","dump",path,limit=12)
        if (written.returncode!=0 or type(written.stdout) is not str or
                re.search(r"(?im)\b(?:error|exception)\b",written.stdout) or own()!=before or now()>=deadline):
            return None
        if not absent(deadline,"-L"):return None
        length=call(deadline,"stat","-c","%s",path,limit=2)
        size=(int(length.stdout.strip()) if length.returncode==0 and type(length.stdout) is str and
              re.fullmatch(r"[1-9][0-9]{0,5}",length.stdout.strip()) else 0)
        if not 1<=size<LIMIT:return None
        reply=call(deadline,"cat",path,limit=4)
        if (reply.returncode!=0 or type(reply.stdout) is not str or not reply.stdout.lstrip().startswith("<?xml ") or
                not reply.stdout.rstrip().endswith("</hierarchy>") or "\0" in reply.stdout or
                len(reply.stdout.encode())!=size or own()!=before or now()>=deadline):
            return None
        return reply.stdout
    finally:
        # Independent reserve for the exact owned path, not counted as user
        # proof. Refuse a new symlink rather than deleting anything unexpected.
        if not absent(cleanup_deadline,"-L"):raise ValueError("P06_PRIVATE_DETAIL_SCOPE_CHANGED")
        last=call(cleanup_deadline,"rm","-f",path,limit=3)
        if last.returncode!=0 or last.stdout or not absent(cleanup_deadline,"-e"):
            raise ValueError("P06_PRIVATE_DETAIL_CLEANUP")
