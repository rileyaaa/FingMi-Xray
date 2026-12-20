"""Real existing selector, one added normal scope; not a workflow trigger."""
import contextlib,io,runpy,tempfile
from pathlib import Path

N=runpy.run_path(str(Path(__file__).resolve().parents[1]/"tv-ci-lane.py"))
good=b"mode=full\nscope=tv-p05-aspect-present\nrun=20261220t172803z-01\n"
assert len(good)<65
with tempfile.TemporaryDirectory() as scratch:
    d=Path(scratch)
    f=d/".ac/fingmi593-tv-test";f.parent.mkdir()
    f.write_bytes(good)
    chosen=io.StringIO()
    with contextlib.redirect_stderr(chosen):
        assert N["select_mode"](d,record=True)=="full"
    assert "TV_TEST_ARM64_EXO_ASPECT" in chosen.getvalue()
    assert N["tv_p05_aspect"](d) and N["tv_stock_with_helper_pack"](d)
    assert not (N["tv_p05_owned_visual"](d) or N["xray_probe"](d) or N["tv_home_history_view"](d)
                or N["tv_live_channel_keep"](d) or N["tv_dual_subtitles"](d) or N["tv_focused_timebar"](d))
    for raw in (good+b"\n",good.rstrip(),good.replace(b"20t",b"32t"),good.replace(b"z-01",b"z-00"),
                good.replace(b"mode=full",b"mode=synthetic-media"),good.replace(b"scope=",b"probe="),
                good[:25]+b"non-aspect-test\n"):
        f.write_bytes(raw)
        assert not N["tv_p05_aspect"](d)
        try:N["select_mode"](d)
        except ValueError:pass
        else:raise AssertionError("invalid marker admitted")
    for scope,check in (("tv-p05-mpv-visual","tv_p05_owned_visual"),("tv-home-history-view","tv_home_history_view"),
                        ("tv-live-channel-keep","tv_live_channel_keep"),("tv-dual-subtitles","tv_dual_subtitles"),
                        ("tv-focused-timebar","tv_focused_timebar")):
        f.write_bytes(good.replace(b"tv-p05-aspect-present",scope.encode()))
        assert N["select_mode"](d)=="full" and N[check](d) and not N["tv_p05_aspect"](d)
    f.unlink()
    src=d/"elsewhere";src.write_bytes(good);f.symlink_to(src)
    assert not N["tv_p05_aspect"](d)
print("P05_ASPECT_LANE 14/14; exact markers, five old modes, symlink and malformed refused; no run started")
