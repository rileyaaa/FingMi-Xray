"""Normal no-touch TV settings/Live path using the already qualified stock import driver."""
import math
import re

class BadEntry(ValueError):pass

def enter(*, setup, driver, stock_same, route, confirm_catalogue,
          media_clock_fence, live_owner, prior_pid, deadline, clock):
    def ok(q,name):
        if not q:raise BadEntry("L06_SAME_CHANNEL_"+name)
    def at_stage(stage, work, *args):
        # Give the normal operation a fixed label without exposing any
        # adapter text, path, URI, focus details or raw device state.
        try:
            return work(*args)
        except BadEntry:
            raise
        except TimeoutError:
            raise BadEntry("L06_SAME_CHANNEL_NORMAL_"+stage+"_TIMEOUT") from None
        except (ValueError, OSError):
            raise BadEntry("L06_SAME_CHANNEL_NORMAL_"+stage+"_UNWITNESSED") from None
    # Narrow the existing normal import API to one generated, private M3U
    # filename and its precise port/nonce. No generic user URL submission.
    hit=(re.fullmatch(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})/atlas-import-([a-f0-9]{16})/atlas[.]m3u",route)
         if type(route) is str else None)
    ok(hit is not None and 1024<=int(hit[1])<=65535 and setup["exact_import_source"](route,hit[2]) is True,
       "NORMAL_ENTRY_SOURCE_SCOPE")
    ok(type(prior_pid) is int and prior_pid>0 and type(deadline) is float and math.isfinite(deadline)
       and deadline-clock()>80. and stock_same() is True,"NORMAL_ENTRY_OWNED_INSTALL")
    admitted=[]
    def arm_catalogue():
        ok(not admitted and clock()<deadline-35.,"NORMAL_ENTRY_CATALOGUE_FENCE")
        t=clock();admitted.append(t)
    armed_media=[]
    def arm_live():
        ok(len(admitted)==1 and not armed_media and clock()<deadline-24.,"NORMAL_ENTRY_MEDIA_FENCE")
        at=clock()
        ok(media_clock_fence(at) is True,"NORMAL_ENTRY_MEDIA_CLOCK")
        armed_media.append(at)
    at_stage("SETTINGS",driver.home_settings)
    at_stage("EDITOR",driver.enter,route,{""},arm_catalogue)
    ok(len(admitted)==1,"NORMAL_ENTRY_CATALOGUE_FENCE")
    at_stage("CATALOGUE",driver.selected,route,lambda:confirm_catalogue(admitted[0]) is True)
    at_stage("HOME_RETURN",driver.back_to_home)
    at_stage("LIVE_CARD",driver.home_function,"live",arm_live)
    ok(len(armed_media)==1,"NORMAL_ENTRY_MEDIA_FENCE")
    at_stage("LIVE_WINDOW",driver.screen,"LiveActivity")
    owned=at_stage("LIVE_OWNER",live_owner)
    ok(type(owned) is tuple and len(owned)==2 and owned[0]==prior_pid and type(owned[1]) is str
       and 0<len(owned[1])<=150 and stock_same() is True and at_stage("LIVE_OWNER",live_owner)==owned
       and clock()<deadline-19.,"NORMAL_ENTRY_EXACT_LIVE_PID_WINDOW")
    return owned
