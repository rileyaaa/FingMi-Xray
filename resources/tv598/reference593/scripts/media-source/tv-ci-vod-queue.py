"""Local-only prototype for a future stock V10 acceptance profile."""
from decimal import Decimal
from pathlib import Path
import re
import runpy
import socket
import subprocess
import time
from types import SimpleNamespace

Q=runpy.run_path(str(Path(__file__).with_name("tv-ci-queue-proof.py")))

KNOWN_TIME=re.compile(rb"(?:[3-9][0-9]|1[01][0-9])\.[0-9]{6}\r?\n")
SCHEMA=23

def duration(body):
    if (type(body) is not bytes or not 8<=len(body)<6*1024**2 or
            not (body[4:8]==b"ftyp" or body.startswith(b"\x1a\x45\xdf\xa3"))):
        raise ValueError("QUEUE_FIXTURE_NOT_VERIFIED")
    p=subprocess.run(("ffprobe","-hide_banner","-v","error","-protocol_whitelist","pipe",
                     "-show_entries","format=duration","-of","default=nw=1:nk=1","pipe:0"),
                     input=body,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=8)
    if KNOWN_TIME.fullmatch(p.stdout) is None:
        raise ValueError("QUEUE_FIXTURE_DURATION_UNVERIFIED")
    return int(Decimal(p.stdout.decode().strip())*1000)


def tv_queue_case(tv,vod,proof,mp4,mkv,controls,report,*,deadline):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    receipt=tv.get("REPORT")
    now=time.monotonic
    req(type(deadline) is float and deadline-now()>=133 and
        {name for _,name in socket.if_nameindex()}=={"lo"} and receipt is not None and callable(controls),
        "QUEUE_NOT_IN_SCOPE")
    r=receipt.load()
    arm=r["tests"].get("arm64-v8a",{})
    req(r["v"]==SCHEMA and r["phase"]=="ANDROID_READY" and r["identity"]==receipt.who and
        receipt.who["attempt"]=="1" and arm.get("install")=="VERIFIED" and arm["cases"].get("V10_QUEUE")=="STARTED",
        "QUEUE_NOT_IN_SCOPE")
    try:
        lengths={"QUEUE_NEXT":duration(mkv),"QUEUE_PREV":duration(mp4)}
    except (ValueError,OSError,subprocess.SubprocessError):
        raise tv["Stop"]("QUEUE_FIXTURE_NOT_VERIFIED") from None
    label,path=vod["EPISODES"][1],vod["MEDIA"][1]
    with vod["catalog_server"](tv,mp4,mkv) as (origin,journal):
        owner=vod["show_catalog"](tv,origin,journal,lambda _label:None)
        def same():
            owner.verify(tv,"QUEUE_ACTIVITY_REPLACED")
        def on_view(mode,timeout):
            same()
            outcome=controls(mode,timeout=timeout)
            same()
            return outcome
        inspect,key=vod["direct_detail"](tv,owner,controls)
        initial=wait(inspect,"QUEUE_DETAIL_NOT_VISIBLE",11)
        vod["prime_detail"](tv,initial,inspect,key,lambda _label:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        try:fence=journal.untouched_media_gate(path)
        except ValueError:raise tv["Stop"]("QUEUE_INITIAL_EPISODE_PREWARMED") from None
        key("DPAD_CENTER")
        vod["advance_episode"](tv,proof,label,owner,lambda:journal.full_file_after(path,fence))
        report("SECOND_EPISODE_PLAYING")
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        key("DPAD_CENTER")
        def sample(episode):
            same()
            x=vod["observed_episode"](sh("dumpsys","media_session",timeout=4),episode,proof)
            same()
            if x is None:return None
            return Q["Observation"](owner.window,episode,now(),x)
        def command(mode):
            # Only the scoped helper can claim that even the key was sent.
            return "QUEUE_KEY_SENT" if on_view(mode,timeout=10) else "QUEUE_KEY_NOT_WITNESSED"
        interface=SimpleNamespace(require=req,wait=wait,clock=now,pid=int(owner.pid),
            Stop=tv["Stop"], observe=sample,command=command,
            ready=lambda:on_view("OWNED_FULLSCREEN",timeout=4))
        Q["run_buttons"](interface,proof,journal,report,durations=lengths,deadline=deadline)

        # Ordinary Back twice only if each target is independently observed.
        # No HOME intent or blind Back loop is used to imply playback release.
        req(now()+15<=deadline,"QUEUE_EXIT_TIME_BUDGET")
        wait(interface.ready,"QUEUE_EXIT_NOT_FULLSCREEN",7)
        key("BACK")
        detail=wait(inspect,"QUEUE_BACK_DETAIL_NOT_WITNESSED",5)
        req(label in detail.order and inspect()==detail,"QUEUE_BACK_DETAIL_REPLACED")
        key("BACK")
        def closed():
            if sh("pidof",vod["PKG"],timeout=3)!=owner.pid:return False
            if not (vod["current_window"](tv,"VodActivity") or vod["current_window"](tv,"HomeActivity")):return False
            raw=sh("dumpsys","media_session",timeout=4)
            lines=raw.splitlines()
            if not lines or lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or lines.count("User Records:")!=1:
                return False
            z=proof["parse"](raw,vod["SHOW"])
            return z.status=="SESSION_MISSING" or z.active is False and z.status in ("NONE","STOPPED")
        wait(closed,"QUEUE_NORMAL_EXIT_NOT_WITNESSED",8)
        report("NORMAL_BACK_AND_RELEASE")
    return True
