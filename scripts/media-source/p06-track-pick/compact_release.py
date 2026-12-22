"""Common case original two normal Back guards, no uiautomator XML exit path."""
from pathlib import Path
from runpy import run_path

E=run_path(str(Path(__file__).with_name("compact_entry.py")))

def walk(g,anchor,deadline,*,step):
    if (g.clock()+44>=deadline or not step("ARM_OWNER",g.same_player,anchor) or
            not step("ARM_FULLSCREEN",g.owned_fullscreen) or not step("ARM_OWNER",g.same_player,anchor)):
        return "NOT_ARMED"
    if not step("FIRST_BACK",g.back,anchor,deadline-36):
        return "FIRST_ACK_UNWITNESSED"
    cut=min(deadline-14,g.clock()+29)
    tries=0
    while g.clock()+4.5<cut:
        if step("FIRST_HOME",g.stopped_on_same_home,anchor):
            return "DIRECT_HOME_RELEASED"
        if g.clock()+4.5>=cut:
            break
        if not step("DETAIL_OWNER",g.same_player,anchor):
            g.sleep(.4);continue
        # This already-signed P06 helper records two *same* native roots,
        # exact compact video/Title/geometry, no drawer, and true focus on
        # the video before returning a single fixed success marker.
        seen=step("DETAIL_COMPACT",g.post_back_focus,anchor,cut)
        if seen==E["FOCUSED"]:
            if g.clock()+1>=cut or not step("DETAIL_OWNER",g.same_player,anchor) or g.clock()+1>=cut:
                return "DETAIL_CHANGED"
            if not step("SECOND_BACK",g.back,anchor,cut):
                return "SECOND_ACK_UNWITNESSED"
            return ("COMPACT_HOME_RELEASED" if step("SECOND_HOME",g.wait_exact_home_release,anchor,deadline)
                    else "SECOND_RELEASE_UNWITNESSED")
        # Overlay/input focus is not failure of playback. Do not try an
        # alternate snapshot or another key when a scoped receipt is absent.
        if seen not in E["REFUSALS"] or seen in ("OWNER_CHANGED","OWNER_ROOT_FOREIGN","OWNER_ROOT_DISAGREES",
                                                  "OWNER_WINDOW_OCCLUDER","DEADLINE"):
            return "DETAIL_UNWITNESSED"
        tries+=1
        if tries==4:break
        g.sleep(.4)
    return "DETAIL_UNWITNESSED"
