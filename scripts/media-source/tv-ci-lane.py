"""Return one explicitly selected lane from the existing, bounded marker."""
from datetime import datetime
from pathlib import Path
import argparse
import os
import re
import stat
import sys

MKV_MODE = "synthetic-mkv"
CHECKOUT_MEDIA_MODES = ("synthetic-media", MKV_MODE)
MEDIA_MODES = ("synthetic-media", "synthetic-hls", MKV_MODE)
ANDROID_MODES = ("full", *MEDIA_MODES)
DEPENDENCY_MODE = "dependency-only"


def marker_bytes(folder):
    try:
        root = folder.resolve(strict=True)
        marker = root / ".ac/fingmi593-tv-test"
        if marker.parent.resolve(strict=True) != marker.parent:
            raise ValueError("TV_TEST_MODE_REQUIRED")
        fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("TV_TEST_MODE_REQUIRED")
            raw = stream.read(65)
    except (OSError, RuntimeError):
        raise ValueError("TV_TEST_MODE_REQUIRED") from None
    return raw


def xray_probe_marker(raw):
    m=re.fullmatch(rb"mode=full\nprobe=xray-call\nrun=([0-9]{8}t[0-9]{6}z)-(0[1-9]|[1-9][0-9])\n",raw)
    if not m:return False
    try:datetime.strptime(m[1].decode("ascii"),"%Y%m%dt%H%M%Sz")
    except ValueError:return False
    return True


def tv_regression_marker(raw):
    match = re.fullmatch(rb"mode=full\nscope=(?:tv-regression(?:-vod)?|tv-vod|tv-lifecycle|tv-recovery|tv-history|tv-engine|tv-acceptance|tv-followup|tv-return|tv-remote|tv-navigation|tv-coverage|tv-paging|tv-natural|tv-av1-ab|tv-stock-detail|tv-av1-control|tv-continuity|tv-format-evidence|tv-local-replay|tv-visual-followup|tv-settings-subtitle|tv-comments-storage|tv-playback-proof|tv-subtitle-offset|tv-external-search(?:-tail)?|tv-external-recent|tv-external-player|tv-external-returns|tv-settings-prefs|tv-category-filters|tv-vod-profiles|tv-vod-skip-auto|tv-vod-skip-manual|tv-vod-playback-tail|tv-vod-manual-redraw|tv-local-sources|tv-local-lines|tv-live-import|tv-live-guide-lifetime|tv-live-guide-late|tv-live-replay-edges|tv-home-history-view|tv-a04-single-delete|tv-v09-search-retry|tv-v09-detail-tail|tv-a05-hist-remove|tv-a05-edit-rollback|tv-p04-plain-rtmp|tv-live-channel-journey|tv-live-channel-tail|tv-live-channel-keep|tv-exo-audio-focus|tv-p06-track-pick|tv-p06-view-audio|tv-p03-render-switch|tv-p05-mpv-visual|tv-p05-aspect-(?:present|exit)|tv-vod-line-(?:fallback|tail)|tv-dual-subtitles|tv-focused-timebar|tv-comment-management|tv-module-readback|tv-sustained-playback|tv-n02-tls-rejection|tv-settings-cache|tv-local-file-picker|tv-local-file-recovery|tv-home-task-recreate|tv-home-apps-reentry)\nrun=([0-9]{8}t[0-9]{6}z)-(0[1-9]|[1-9][0-9])\n", raw)
    if match is None:
        return False
    try:
        datetime.strptime(match[1].decode("ascii"), "%Y%m%dt%H%M%Sz")
    except ValueError:
        return False
    return True


def tv_regression(folder):
    try:
        return tv_regression_marker(marker_bytes(folder))
    except ValueError:
        return False


def tv_catalog(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-regression-vod\n")
    except ValueError:
        return False


def tv_catalog_focus(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-vod\n")
    except ValueError:
        return False


def tv_lifecycle(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-lifecycle\n")
    except ValueError:
        return False


def tv_recovery(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-recovery\n")
    except ValueError:
        return False


def tv_history(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-history\n")
    except ValueError:
        return False


def tv_engine(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-engine\n")
    except ValueError:
        return False


def tv_acceptance(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-acceptance\n")
    except ValueError:
        return False


def tv_followup(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-followup\n")
    except ValueError:
        return False


def tv_return(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-return\n")
    except ValueError:
        return False


def tv_remote(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-remote\n")
    except ValueError:
        return False


def tv_navigation(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-navigation\n")
    except ValueError:
        return False


def tv_coverage(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-coverage\n")
    except ValueError:
        return False


def tv_paging(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-paging\n")
    except ValueError:
        return False


def tv_visual_followup(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-visual-followup\n")
    except ValueError:
        return False


def tv_settings_subtitle(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-settings-subtitle\n")
    except ValueError:
        return False


def tv_comments_storage(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-comments-storage\n")
    except ValueError:
        return False


def tv_local_sources(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-local-sources\n")
    except ValueError:
        return False


def tv_local_lines(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-local-lines\n")
    except ValueError:
        return False


def tv_live_channel_journey(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-live-channel-journey\n")
    except ValueError:
        return False



def tv_live_channel_tail(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-live-channel-tail\n")
    except ValueError:
        return False


def tv_live_channel_keep(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-live-channel-keep\n")
    except ValueError:
        return False


def tv_focused_timebar(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-focused-timebar\n")
    except ValueError:
        return False


def tv_dual_subtitles(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-dual-subtitles\n")
    except ValueError:
        return False


def tv_p09_management(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-comment-management\n")
    except ValueError:
        return False

def tv_v04_vod_lines(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith((b"mode=full\nscope=tv-vod-line-fallback\n",
                                                            b"mode=full\nscope=tv-vod-line-tail\n"))
    except ValueError:
        return False


def tv_v04_vod_lines_tail(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-vod-line-tail\n")
    except ValueError:
        return False


def tv_p03_render_switch(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-p03-render-switch\n")
    except (OSError,ValueError):
        return False


def tv_p06_view_audio(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-p06-view-audio\n")
    except ValueError:
        return False


def tv_p06_track_pick(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-p06-track-pick\n")
    except ValueError:
        return False

def tv_p06_audio_pack(folder):
    return tv_p06_track_pick(folder) or tv_p06_view_audio(folder)


def tv_p05_aspect_exit(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-p05-aspect-exit\n")
    except ValueError:
        return False

def tv_p05_aspect(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-p05-aspect-present\n")
    except ValueError:
        return False


def tv_p05_owned_visual(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-p05-mpv-visual\n")
    except ValueError:
        return False


def tv_exo_audio_focus(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-exo-audio-focus\n")
    except ValueError:
        return False


def tv_v09_search_retry(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-v09-search-retry\n")
    except (OSError,ValueError):
        return False


def tv_v09_detail_tail(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-v09-detail-tail\n")
    except (OSError,ValueError):
        return False


def tv_a05_hist_remove(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-a05-hist-remove\n")
    except (OSError,ValueError):
        return False


def tv_a05_edit_return(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-a05-edit-rollback\n")
    except (OSError,ValueError):
        return False


def tv_p04_plain_rtmp(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-p04-plain-rtmp\n")
    except (OSError,ValueError):
        return False


def tv_a04_single_delete(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-a04-single-delete\n")
    except (OSError,ValueError):
        return False


def tv_home_history_view(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-home-history-view\n")
    except (OSError,ValueError):
        return False

def tv_live_replay_edges(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-live-replay-edges\n")
    except (OSError,ValueError):
        return False


def tv_live_guide_late(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-live-guide-late\n")
    except (OSError,ValueError):
        return False


def tv_live_guide_lifetime(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-live-guide-lifetime\n")
    except ValueError:
        return False


def tv_live_import(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-live-import\n")
    except ValueError:
        return False


def tv_external_search(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith((b"mode=full\nscope=tv-external-search\n",
                                                            b"mode=full\nscope=tv-external-search-tail\n",
                                                            b"mode=full\nscope=tv-external-recent\n",
                                                            b"mode=full\nscope=tv-external-player\n",
                                                            b"mode=full\nscope=tv-external-returns\n"))
    except ValueError:
        return False


def tv_home_apps_reentry(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-home-apps-reentry\n")
    except (OSError,ValueError):
        return False


def tv_home_task_recreate(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-home-task-recreate\n")
    except (OSError,ValueError):
        return False


def tv_local_file_recovery(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-local-file-recovery\n")
    except (OSError,ValueError):
        return False


def tv_local_file_picker(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-local-file-picker\n")
    except (OSError,ValueError):
        return False


def tv_settings_cache(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-settings-cache\n")
    except (OSError,ValueError):
        return False


def tv_n02_tls_rejection(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-n02-tls-rejection\n")
    except ValueError:
        return False


def tv_sustained_playback(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-sustained-playback\n")
    except ValueError:
        return False


def tv_module_readback(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-module-readback\n")
    except ValueError:
        return False


def tv_settings_prefs(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-settings-prefs\n")
    except ValueError:
        return False


def tv_category_filters(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-category-filters\n")
    except ValueError:
        return False


def tv_vod_profiles(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-vod-profiles\n")
    except ValueError:
        return False


def tv_vod_skip_auto(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-vod-skip-auto\n")
    except ValueError:
        return False


def tv_vod_skip_manual(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-vod-skip-manual\n")
    except ValueError:
        return False


def tv_vod_playback_tail(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-vod-playback-tail\n")
    except ValueError:
        return False


def tv_vod_manual_redraw(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-vod-manual-redraw\n")
    except ValueError:
        return False


def tv_stock_with_helper_pack(folder):
    return tv_local_file_recovery(folder) or tv_local_file_picker(folder) or tv_settings_cache(folder) or tv_local_sources(folder) or tv_local_lines(folder) or tv_vod_profiles(folder) or tv_vod_skip_auto(folder) or tv_vod_skip_manual(folder) or tv_vod_playback_tail(folder) or tv_vod_manual_redraw(folder) or tv_live_guide_lifetime(folder) or tv_live_guide_late(folder) or tv_live_replay_edges(folder) or tv_home_history_view(folder) or tv_a04_single_delete(folder) or tv_live_channel_journey(folder) or tv_live_channel_tail(folder) or tv_live_channel_keep(folder) or tv_exo_audio_focus(folder) or tv_p03_render_switch(folder) or tv_p06_audio_pack(folder) or tv_a05_edit_return(folder) or tv_p04_plain_rtmp(folder) or tv_p05_owned_visual(folder) or tv_p05_aspect(folder) or tv_p05_aspect_exit(folder) or tv_v04_vod_lines(folder) or tv_p09_management(folder) or tv_dual_subtitles(folder)


def tv_stock_only_pack(folder):
    return tv_home_task_recreate(folder) or tv_home_apps_reentry(folder) or tv_live_import(folder) or tv_settings_prefs(folder) or tv_category_filters(folder) or tv_module_readback(folder) or tv_sustained_playback(folder) or tv_n02_tls_rejection(folder) or tv_v09_search_retry(folder) or tv_v09_detail_tail(folder) or tv_a05_hist_remove(folder) or tv_focused_timebar(folder)


def tv_external_returns(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-external-returns\n")
    except ValueError:
        return False


def tv_external_player(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-external-player\n")
    except ValueError:
        return False


def tv_external_recent(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-external-recent\n")
    except ValueError:
        return False


def tv_external_search_tail(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-external-search-tail\n")
    except ValueError:
        return False


def tv_subtitle_offset(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-subtitle-offset\n")
    except ValueError:
        return False


def tv_playback_proof(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-playback-proof\n")
    except ValueError:
        return False


def tv_local_replay(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-local-replay\n")
    except ValueError:
        return False


def tv_format_evidence(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-format-evidence\n")
    except ValueError:
        return False


def tv_continuity(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-continuity\n")
    except ValueError:
        return False


def tv_av1_control(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-av1-control\n")
    except ValueError:
        return False

def tv_stock_detail(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-stock-detail\n")
    except ValueError:
        return False


def tv_av1_ab(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-av1-ab\n")
    except ValueError:
        return False


def tv_natural(folder):
    try:
        raw=marker_bytes(folder)
        return tv_regression_marker(raw) and raw.startswith(b"mode=full\nscope=tv-natural\n")
    except ValueError:
        return False


def xray_probe(folder):
    try:return xray_probe_marker(marker_bytes(folder))
    except ValueError:return False  # select_mode still refuses an invalid active marker


def select_mode(folder, *, record=False):
    raw=marker_bytes(folder)
    # Exact environment-only lane, intentionally not an APK/regression mode.
    env_match=re.fullmatch(rb"mode=android9-environment\nrun=([0-9]{8}t[0-9]{6}z)-(0[1-9]|[1-9][0-9])\n",raw)
    if env_match:
        try:datetime.strptime(env_match[1].decode("ascii"),"%Y%m%dt%H%M%Sz")
        except ValueError:raise ValueError("TV_TEST_MODE_REQUIRED") from None
        if record:print("TV_ANDROID9_ENVIRONMENT_ONLY",file=sys.stderr)
        return "android9-environment"
    view_match=re.fullmatch(rb"mode=android9-license-view\nrun=([0-9]{8}t[0-9]{6}z)-(0[1-9]|[1-9][0-9])\n",raw)
    if view_match:
        try:datetime.strptime(view_match[1].decode("ascii"),"%Y%m%dt%H%M%Sz")
        except ValueError:raise ValueError("TV_TEST_MODE_REQUIRED") from None
        if record:print("TV_ANDROID9_LICENSE_VIEW_ONLY",file=sys.stderr)
        return "android9-license-view"
    # Repeat the original full application suite on a changed revision
    # without a marker-only reset or selecting any reduced regression scope.
    full_app = re.fullmatch(rb"mode=full\nsuite=stock-app\nrun=([0-9]{8}t[0-9]{6}z)-(0[1-9]|[1-9][0-9])\n", raw)
    if full_app:
        try:datetime.strptime(full_app[1].decode("ascii"),"%Y%m%dt%H%M%Sz")
        except ValueError:raise ValueError("TV_TEST_MODE_REQUIRED") from None
        if record:print("TV_TEST_FULL_APP", file=sys.stderr)
        return "full"
    if tv_regression_marker(raw):
        if record:
            if raw.startswith(b"mode=full\nscope=tv-home-apps-reentry\n"):
                name="TV_TEST_ARM64_HOME_APPS_REENTRY"
            elif raw.startswith(b"mode=full\nscope=tv-home-task-recreate\n"):
                name="TV_TEST_ARM64_HOME_TASK_RECREATE"
            elif raw.startswith(b"mode=full\nscope=tv-local-file-recovery\n"):
                name="TV_TEST_ARM64_EMPTY_LOCAL_RECOVERY"
            elif raw.startswith(b"mode=full\nscope=tv-local-file-picker\n"):
                name="TV_TEST_ARM64_LOCAL_FILE_PICKER"
            elif raw.startswith(b"mode=full\nscope=tv-settings-cache\n"):
                name="TV_TEST_ARM64_GUIDE_CACHE_CLEAR"
            elif raw.startswith(b"mode=full\nscope=tv-n02-tls-rejection\n"):
                name="TV_TEST_ARM64_STOCK_TLS_CERTIFICATE_REJECTION"
            elif raw.startswith(b"mode=full\nscope=tv-sustained-playback\n"):
                name="TV_TEST_ARM64_SUSTAINED_PLAYBACK"
            elif raw.startswith(b"mode=full\nscope=tv-module-readback\n"):
                name="TV_TEST_ARM64_MODULE_ADMISSION"
            elif raw.startswith(b"mode=full\nscope=tv-comment-management\n"):
                name="TV_TEST_ARM64_COMMENT_MANAGEMENT"
            elif raw.startswith(b"mode=full\nscope=tv-focused-timebar\n"):
                name="TV_TEST_ARM64_FOCUSED_TIMEBAR"
            elif raw.startswith(b"mode=full\nscope=tv-dual-subtitles\n"):
                name="TV_TEST_ARM64_EMBEDDED_DUAL_SUBTITLES"
            elif raw.startswith(b"mode=full\nscope=tv-vod-line-tail\n"):
                name="TV_TEST_ARM64_VOD_LINE_TAIL"
            elif raw.startswith(b"mode=full\nscope=tv-vod-line-fallback\n"):
                name="TV_TEST_ARM64_VOD_LINE_FALLBACK"
            elif raw.startswith(b"mode=full\nscope=tv-p03-render-switch\n"):
                name="TV_TEST_ARM64_P03_RENDER_SWITCH"
            elif raw.startswith(b"mode=full\nscope=tv-p06-view-audio\n"):
                name="TV_TEST_ARM64_EXO_ORDINARY_VIEW_AUDIO"
            elif raw.startswith(b"mode=full\nscope=tv-p06-track-pick\n"):
                name="TV_TEST_ARM64_EXO_NORMAL_TRACK_PICK"
            elif raw.startswith(b"mode=full\nscope=tv-p05-aspect-exit\n"):
                name="TV_TEST_ARM64_EXO_ASPECT_EXIT"
            elif raw.startswith(b"mode=full\nscope=tv-p05-aspect-present\n"):
                name="TV_TEST_ARM64_EXO_ASPECT"
            elif raw.startswith(b"mode=full\nscope=tv-p05-mpv-visual\n"):
                name="TV_TEST_ARM64_H264_MPV_OWNED_VISUAL"
            elif raw.startswith(b"mode=full\nscope=tv-exo-audio-focus\n"):
                name="TV_TEST_ARM64_EXO_AUDIO_FOCUS"
            elif raw.startswith(b"mode=full\nscope=tv-live-channel-keep\n"):
                name="TV_TEST_ARM64_LIVE_CHANNEL_KEEP_TAIL"
            elif raw.startswith(b"mode=full\nscope=tv-live-channel-tail\n"):
                name="TV_TEST_ARM64_LIVE_CHANNEL_TAIL"
            elif raw.startswith(b"mode=full\nscope=tv-live-channel-journey\n"):
                name="TV_TEST_ARM64_LIVE_CHANNEL_JOURNEY"
            elif raw.startswith(b"mode=full\nscope=tv-live-guide-late\n"):
                name="TV_TEST_ARM64_GUIDE_LATE_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-v09-search-retry\n"):
                name="TV_TEST_ARM64_V09_SAME_QUERY_RETRY"
            elif raw.startswith(b"mode=full\nscope=tv-v09-detail-tail\n"):
                name="TV_TEST_ARM64_V09_DETAIL_TAIL"
            elif raw.startswith(b"mode=full\nscope=tv-a05-hist-remove\n"):
                name="TV_TEST_ARM64_A05_HIST_REMOVE"
            elif raw.startswith(b"mode=full\nscope=tv-a05-edit-rollback\n"):
                name="TV_TEST_ARM64_A05_EDIT_RETURN"
            elif raw.startswith(b"mode=full\nscope=tv-p04-plain-rtmp\n"):
                name="TV_TEST_ARM64_P04_PLAIN_RTMP"
            elif raw.startswith(b"mode=full\nscope=tv-a04-single-delete\n"):
                name="TV_TEST_ARM64_ONE_HISTORY_DELETE"
            elif raw.startswith(b"mode=full\nscope=tv-home-history-view\n"):
                name="TV_TEST_ARM64_HOME_HISTORY_VIEW_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-vod-manual-redraw\n"):
                name="TV_TEST_ARM64_VOD_MANUAL_REDRAW_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-vod-playback-tail\n"):
                name="TV_TEST_ARM64_VOD_PRELOAD_REPEAT_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-vod-skip-manual\n"):
                name="TV_TEST_ARM64_VOD_MANUAL_MARKERS_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-vod-skip-auto\n"):
                name="TV_TEST_ARM64_VOD_AUTO_MARKERS_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-vod-profiles\n"):
                name="TV_TEST_ARM64_VOD_PROFILES_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-category-filters\n"):
                name="TV_TEST_ARM64_CATEGORY_FILTERS_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-settings-prefs\n"):
                name="TV_TEST_ARM64_SETTINGS_PREFERENCES_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-external-returns\n"):
                name="TV_TEST_ARM64_EXTERNAL_RESULTS_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-external-player\n"):
                name="TV_TEST_ARM64_EXTERNAL_PLAYER_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-external-recent\n"):
                name="TV_TEST_ARM64_EXTERNAL_RETURN_AND_RECENT_SEARCH"
            elif raw.startswith(b"mode=full\nscope=tv-live-import\n"):
                name="TV_TEST_ARM64_L04_PLAYLIST_IMPORT"
            elif raw.startswith(b"mode=full\nscope=tv-local-sources\n"):
                name="TV_TEST_ARM64_L04_LINES_AND_LOCAL_STRM"
            elif raw.startswith(b"mode=full\nscope=tv-local-lines\n"):
                name="TV_TEST_ARM64_L04_LOCAL_LINES_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-lifecycle\n"):
                name="TV_TEST_DUAL_ABI_LIFECYCLE_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-recovery\n"):
                name="TV_TEST_DUAL_ABI_RECOVERY_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-history\n"):
                name="TV_TEST_DUAL_ABI_HISTORY_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-engine\n"):
                name="TV_TEST_DUAL_ABI_ENGINE_ONLY"
            elif raw.startswith(b"mode=full\nscope=tv-acceptance\n"):
                name="TV_TEST_ARM64_ACCEPTANCE_WITHOUT_XRAY"
            elif raw.startswith(b"mode=full\nscope=tv-av1-ab\n"):
                name="TV_TEST_ARM64_PAGING_DIRECT_RTSP_AUTHORED_AV1_PAIR"
            elif raw.startswith(b"mode=full\nscope=tv-natural\n"):
                name="TV_TEST_ARM64_PAGING_NATURAL_EPISODE_AND_DIRECT_RTSP"
            elif raw.startswith(b"mode=full\nscope=tv-paging\n"):
                name="TV_TEST_ARM64_STOCK_PAGING_AND_AV1_FORMAT"
            elif raw.startswith(b"mode=full\nscope=tv-coverage\n"):
                name="TV_TEST_ARM64_STOCK_QUEUE_AND_VIDEO_FORMATS"
            elif raw.startswith(b"mode=full\nscope=tv-navigation\n"):
                name="TV_TEST_ARM64_STOCK_REMOTE_NAVIGATION"
            elif raw.startswith(b"mode=full\nscope=tv-remote\n"):
                name="TV_TEST_ARM64_STOCK_REMOTE_RETURN"
            elif raw.startswith(b"mode=full\nscope=tv-return\n"):
                name="TV_TEST_ARM64_SYNTHETIC_RETURN_EVIDENCE"
            elif raw.startswith(b"mode=full\nscope=tv-followup\n"):
                name="TV_TEST_ARM64_POST_SWEEP_FOUR"
            else:
                name="TV_TEST_DUAL_ABI_CATALOG_ONLY" if raw.startswith(b"mode=full\nscope=tv-vod\n") else "TV_TEST_DUAL_ABI_REGRESSION_WITHOUT_XRAY"
            print(name, file=sys.stderr)
        return "full"
    if xray_probe_marker(raw):
        if record:print("TV_TEST_XRAY_CALL_PROBE",file=sys.stderr)
        return "full"  # Same builder; only the scoped device batch changes.
    for mode in ("full", "synthetic-media"):
        if raw == ("mode=" + mode + "\n").encode("ascii"):
            return mode
    match = re.fullmatch(
        rb"mode=(synthetic-media|synthetic-hls|synthetic-mkv|dependency-only)\nrun=([0-9]{8}t[0-9]{6}z)-(0[1-9]|[1-9][0-9])\n", raw)
    if not match:
        raise ValueError("TV_TEST_MODE_REQUIRED")
    mode, stamp, ordinal = (part.decode("ascii") for part in match.groups())
    try:
        datetime.strptime(stamp, "%Y%m%dt%H%M%Sz")
    except ValueError:
        raise ValueError("TV_TEST_MODE_REQUIRED") from None
    if record:
        label = {"synthetic-media":"TV_TEST_MEDIA_BATCH","synthetic-hls":"TV_TEST_HLS_BATCH",
                 MKV_MODE:"TV_TEST_MKV_BATCH", DEPENDENCY_MODE:"TV_TEST_DEPENDENCY_BATCH"}[mode]
        print(label, stamp + "-" + ordinal, file=sys.stderr)
    # The date is only for the safe stderr receipt, never a shell input.
    return mode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        print(select_mode(args.folder, record=True))
    except ValueError:
        print("TV_TEST_MODE_REQUIRED", file=sys.stderr)
        raise SystemExit(2) from None
