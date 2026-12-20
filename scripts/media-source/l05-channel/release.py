"""L05 normal Back witnesses on an owned, disposable Android 11 emulator."""
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
SESSION = runpy.run_path(str(HERE.parent / "v06-profile/session-release.py"))
APP = SESSION["PKG"]
COMPONENT = APP + "/.service.PlaybackService"
LONG_COMPONENT = APP + "/" + APP + ".service.PlaybackService"
SERVICE_HEAD = "ACTIVITY MANAGER SERVICES (dumpsys activity services)"
SERVICE_ROW = re.compile(r"\s*\*?\s*ServiceRecord\{[a-f0-9]{1,16} u[0-9]{1,5} ([A-Za-z0-9_.$/]+)\}\s*")


def service_status(raw):
    if type(raw) is not str or not 0 < len(raw) <= 700000 or any(ord(c) < 32 and c not in "\r\n\t" for c in raw):
        return "SERVICE_DUMP_UNWITNESSED"
    lines = raw.splitlines()
    if not lines or lines[0] != SERVICE_HEAD:
        return "SERVICE_DUMP_UNWITNESSED"
    body = tuple(l.strip() for l in lines[1:] if l.strip())
    # Sized, exact empty for this *component* query, not an arbitrary substring.
    if body == ("(nothing)",) or body in (("No services match: " + COMPONENT,), ("No services match: " + LONG_COMPONENT,)):
        return "RELEASED"
    if any((m := SERVICE_ROW.fullmatch(l)) and m[1] in (COMPONENT, LONG_COMPONENT) for l in lines[1:]):
        return "SERVICE_RETAINED"
    return "SERVICE_DUMP_UNWITNESSED"


def session_status(raw, pid, parse):
    code = SESSION["app_absence_status"](raw, 0)
    if code == "COMPLETE_APP_ABSENT":
        return "RELEASED"
    if code != "OWN_STACK_RECORD":
        if type(raw) is not str or len(raw)>700000:
            return "SESSION_DUMP_UNWITNESSED"
        bullets=tuple(l for l in raw.splitlines() if l.startswith("  Media button session is "+APP+"/"))
        if code=="GLOBAL_REFERENCE" and any(
                l.startswith("Global priority session is "+APP+"/") for l in raw.splitlines()):
            return "SESSION_ROUTE_RETAINED"
        if code!="USER_BUTTON_OR_STRUCTURE" or len(bullets)!=1:
            return "SESSION_DUMP_UNWITNESSED"
        # The strict prior V06 parser (correctly) rejects an owned media-key
        # target before reading stack rows. Recheck only to classify a refused
        # snapshot; replacing the route must never create positive evidence.
        neutral=raw.replace(bullets[0],"  Media button session is null",1)
        if SESSION["app_absence_status"](neutral,0)!="OWN_STACK_RECORD":
            return "SESSION_ROUTE_RETAINED"
    # These are failure diagnostics, not proof of audio output or a product defect.
    published = parse(raw, "Atlas Twin")
    if published.owner is None or published.record_tag is None:
        return "SESSION_DUMP_UNWITNESSED"
    if published.owner[0] != pid or published.owner[2] != 0:
        return "SESSION_STALE_OWNER"
    if published.status == "PLAYING":
        return "SESSION_PLAYING_PUBLISHED"
    if published.status == "PAUSED":
        return "SESSION_PAUSED_RETAINED"
    if published.active is False and published.status in ("NONE", "STOPPED"):
        return "SESSION_INACTIVE_RETAINED"
    return "SESSION_RETAINED"


class Pair:
    def __init__(self):
        self.first = None

    def observe(self, code, stamp, new_request):
        if code != "RELEASED":
            self.first = None
            return False
        if self.first is None:
            self.first = stamp
            return False
        delta = stamp - self.first
        if not .30 <= delta <= 7.0:
            if delta < 0 or delta > 7.0:
                self.first = stamp
            return False
        return not new_request(self.first)
