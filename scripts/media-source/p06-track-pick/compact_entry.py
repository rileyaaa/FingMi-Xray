"""A single ordinary Center on the positively identified focused, compact Video frame."""
import runpy
from pathlib import Path
R=runpy.run_path(str(Path(__file__).with_name("compact_owner.py")))
PKG=R["PKG"];IDENT=PKG+":id/video"
def focused(xml):
    item=R["inspect"](xml)
    if item is None or item.focus_name!=IDENT or item.focus!=item.video:return None
    # The approved ordinary TV layout uses a clickable FrameLayout for
    # mBinding.video. A label, Track Video button or accessibility-only focus
    # cannot authorize pressing the current focused item.
    tree=R["ET"].fromstring(xml)
    nodes=[n for n in tree.iter("node") if R["name"](n,"video") and R["box"](n)==item.video
           and n.get("focused")=="true" and n.get("enabled")=="true"
           and n.get("focusable")=="true" and n.get("clickable")=="true"
           and n.get("class")=="android.widget.FrameLayout"]
    return item if len(nodes)==1 else None
def enter(g,anchor,deadline):
    if g.clock()+26>=deadline or not g.same_player(anchor):return "BEFORE_FULL_OWNER"
    observed=g.fullscreen_state()
    if observed=="FULL":
        return "ALREADY_FULL" if g.same_player(anchor) else "FULL_OWNER_CHANGED"
    if observed!="NOT_FULL":return "FULLSCREEN_HELPER_UNAVAILABLE"
    witness_cut=deadline-8
    first=focused(g.private_xml(witness_cut))
    if first is None or not g.same_player(anchor):return "VIEW_COMPACT_FOCUS_UNWITNESSED"
    g.sleep(.18)
    if focused(g.private_xml(witness_cut))!=first or not g.same_player(anchor):return "VIEW_COMPACT_FOCUS_CHANGED"
    current=focused(g.private_xml(witness_cut))
    if current!=first or not g.same_player(anchor) or g.clock()+7>=deadline:return "VIEW_COMPACT_PREKEY_CHANGED"
    if not g.center(anchor):return "VIEW_CENTER_ACK_UNWITNESSED"
    return "VIEW_FULLSCREEN_WITNESSED" if g.confirm_fullscreen(anchor,deadline) else "VIEW_FULLSCREEN_NOT_WITNESSED"
