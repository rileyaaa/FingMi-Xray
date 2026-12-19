"""Strict, atomic <=8 KiB receipt for the synthetic TV Android Actions job."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

BOUND = 8192
JOB = "android-test"
SUITE = "TV593_ANDROID11_SYNTHETIC"
ABIS = ("arm64-v8a", "armeabi-v7a")
CASES = ("A02", "A03-A07", "B01-B08", "C01-C02", "D08", "D07", "D09")
REGRESSION_VERSION = 9
CATALOG_VERSION = 10
CATALOG_FOCUS_VERSION = 11
LIFECYCLE_VERSION = 12
RECOVERY_VERSION = 13
HISTORY_VERSION = 14
ENGINE_VERSION = 15
ACCEPTANCE_VERSION = 16
FOLLOWUP_VERSION = 17
GUIDE_SWEEP_VERSION = 18
POST_SWEEP_VERSION = 19
RETURN_WITNESS_VERSION = 20
STOCK_REMOTE_VERSION = 21
NAVIGATION_VERSION = 22
COVERAGE_VERSION = 23
PAGING_VERSION = 24
NATURAL_VERSION = 25
AV1_AB_VERSION = 26
STOCK_DETAIL_VERSION = 27
AV1_CONTROL_VERSION = 28
CONTINUITY_VERSION = 29
FORMAT_EVIDENCE_VERSION = 30
LOCAL_REPLAY_VERSION = 31
VISUAL_FOLLOWUP_VERSION = 32
SETTINGS_SUBTITLE_VERSION = 33
COMMENTS_STORAGE_VERSION = 34
PLAYBACK_PROOF_VERSION = 35
SUBTITLE_OFFSET_VERSION = 36
EXTERNAL_SEARCH_VERSION = 37
LOCAL_SOURCES_VERSION = 38
LIVE_IMPORT_VERSION = 39
LOCAL_LINES_VERSION = 40
EXTERNAL_SEARCH_TAIL_VERSION = 41
EXTERNAL_RECENT_VERSION = 42
A06_SETTINGS_VERSION = 43
P10_ONLY_VERSION = 44
V02_FILTERS_VERSION = 45
V06_PROFILES_VERSION = 46
V10_SKIP_AUTO_VERSION = 47
FULL_ARM64_TV_VERSIONS = (ACCEPTANCE_VERSION, GUIDE_SWEEP_VERSION)
ARM64_TV_VERSIONS = (*FULL_ARM64_TV_VERSIONS, FOLLOWUP_VERSION, POST_SWEEP_VERSION, RETURN_WITNESS_VERSION, STOCK_REMOTE_VERSION, NAVIGATION_VERSION, COVERAGE_VERSION, PAGING_VERSION, NATURAL_VERSION, AV1_AB_VERSION, STOCK_DETAIL_VERSION, AV1_CONTROL_VERSION, CONTINUITY_VERSION, FORMAT_EVIDENCE_VERSION, LOCAL_REPLAY_VERSION, VISUAL_FOLLOWUP_VERSION, SETTINGS_SUBTITLE_VERSION, COMMENTS_STORAGE_VERSION, PLAYBACK_PROOF_VERSION, SUBTITLE_OFFSET_VERSION, EXTERNAL_SEARCH_VERSION, EXTERNAL_SEARCH_TAIL_VERSION, EXTERNAL_RECENT_VERSION, A06_SETTINGS_VERSION, P10_ONLY_VERSION, V02_FILTERS_VERSION, V06_PROFILES_VERSION, V10_SKIP_AUTO_VERSION, LOCAL_SOURCES_VERSION, LIVE_IMPORT_VERSION, LOCAL_LINES_VERSION)
FOLLOWUP_SUITE = "TV593_ANDROID11_SYNTHETIC_ARM64_KEEP_WIFI_FOLLOWUP"
FOLLOWUP_CASES = ("A02", "V06_KEEP", "N01_EXTERNAL", "N01_PLAYER")
NAVIGATION_SUITE = "TV593_ANDROID11_SYNTHETIC_ARM64_STOCK_NAVIGATION"
NAVIGATION_CASES = ("A02","L05_NUMBER","P07_SEEK")
COVERAGE_SUITE = "TV593_ANDROID11_STOCK_ARM64_QUEUE_VIDEO_FORMATS"
COVERAGE_CASES = ("A02","V10_QUEUE","P05_VP9","P05_HEVC","P05_AV1")
PAGING_SUITE = "TV593_ANDROID11_STOCK_ARM64_PAGING_AV1"
PAGING_CASES = ("A02","V02_CATEGORY","P05_AV1")
NATURAL_SUITE = "TV593_ANDROID11_STOCK_ARM64_PAGING_NATURAL_AND_DIRECT_RTSP"
NATURAL_CASES = ("A02","V02_CATEGORY","V10_NATURAL","P04_RTSP","P04_RTSPT")
AV1_AB_SUITE = "TV593_ANDROID11_STOCK_ARM64_PAGING_RTSP_AV1_PAIR"
AV1_AB_CASES = ("A02","V02_CATEGORY","P04_RTSP","P04_RTSPT","P05_AV1_EXO","P05_AV1_MPV")
AV1_CONTROL_SUITE = "TV593_ANDROID11_STOCK_ARM64_DIRECT_RTSP_NEUTRAL_FORMATS"
AV1_CONTROL_CASES = ("A02","P04_RTSP","P04_RTSPT","P05_H264_GRID_EXO","P05_AV1_GRID_EXO","P05_H264_GRID_MPV","P05_AV1_GRID_MPV")
VISUAL_FOLLOWUP_SUITE = "TV593_ANDROID11_STOCK_ARM64_VISUAL_FOLLOWUP"
VISUAL_FOLLOWUP_CASES = ("L04_LINES","P05_H264_MPV_TEXTURE","P09_COMMENTS","A05_A07_STORAGE")
VISUAL_FOLLOWUP_STEPS = {
    "L04_LINES":("LINE_PRIMARY_SAME_STATION_PLAYING","LINE_EXACT_CONTROL_ACTIVATED",
                 "LINE_ALTERNATE_NEW_BODY_AND_SAME_STATION_PLAYING","LINE_EXACT_ALTERNATE_LABEL","LINE_NORMAL_EXIT"),
    "P05_H264_MPV_TEXTURE":("FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED","MPV_TEXTURE_SETTING_NORMAL_READBACK",
                            "EXACT_FORMAT_BODY_AND_OWNED_EPISODE_PLAYING","ACTUAL_FORMAT_ENGINE_WITNESSED",
                            "EARLY_GRID_AND_PLAYING_WITNESSED","LATE_GRID_AND_PROGRESS_WITNESSED",
                            "NORMAL_BACK_AND_RELEASE"),
    "P09_COMMENTS":("P09_COMMENT_LOAD_AND_AUTO_NORMAL_UI","P09_OLD_LOOKUP_HELD_AND_FIRST_PLAYING",
                    "P09_SECOND_PLAYING_AND_DELAYED_FIRST_RELEASED","P09_SCOPED_NEW_COLOUR_ON_ADVANCING_SECOND",
                    "P09_NORMAL_BACK_RELEASE"),
}
LOCAL_REPLAY_SUITE = "TV593_ANDROID11_STOCK_ARM64_LOCAL_REPLAY"
LOCAL_REPLAY_CASES = ("L07_REPLAY","A05_A07_STORAGE")
LOCAL_REPLAY_STEPS = {
    "L07_REPLAY":("L07_LIVE_PROGRAMME_PLAYING","L07_ARCHIVE_KEY_DISPATCHED",
                  "L07_ARCHIVE_BODY_AND_POSITION","L07_ORIGINAL_LIVE_BODY_AND_POSITION",
                  "L07_END_AND_NORMAL_BACK_RELEASE"),
    "A05_A07_STORAGE":("A07_PERMISSION_DENIED_UNCHANGED","A07_PERMISSION_GRANTED_AND_LOCAL_PICK",
                       "A07_PICKER_CANCEL_RETAINS_SOURCE","A05_SITE_ONE_COLD_READBACK",
                       "A05_SITE_TWO_COLD_READBACK","A05_GOOD_BACKUP_CREATED",
                       "A05_RESTORE_COLD_READBACK","A05_BAD_BACKUP_RETAINS_RESTORED_STATE"),
}
VISUAL_FOLLOWUP_STEPS["A05_A07_STORAGE"]=LOCAL_REPLAY_STEPS["A05_A07_STORAGE"]
SETTINGS_SUBTITLE_SUITE = "TV593_ANDROID11_STOCK_ARM64_SETTINGS_SUBTITLE"
SETTINGS_SUBTITLE_CASES = ("P08_SRT_SIDECAR","P09_COMMENTS","A05_A07_STORAGE")
SETTINGS_SUBTITLE_STEPS = {
    "P08_SRT_SIDECAR":("SRT_ENGINE_AND_PRELOAD_UI","SRT_E01_BASELINE","SRT_E02_WIRE_AND_TITLE",
                       "SRT_E02_POSITION_ADVANCES","SRT_E02_LEAD","SRT_E02_ACTIVE","SRT_E02_TAIL",
                       "SRT_NORMAL_BACK_RELEASE"),
    "P09_COMMENTS":VISUAL_FOLLOWUP_STEPS["P09_COMMENTS"],
    "A05_A07_STORAGE":VISUAL_FOLLOWUP_STEPS["A05_A07_STORAGE"],
}
COMMENTS_STORAGE_SUITE = "TV593_ANDROID11_STOCK_ARM64_COMMENTS_STORAGE"
COMMENTS_STORAGE_CASES = ("P09_COMMENTS","A05_SOURCE_BACKUP")
COMMENTS_STORAGE_STEPS = {"P09_COMMENTS":SETTINGS_SUBTITLE_STEPS["P09_COMMENTS"],
                          "A05_SOURCE_BACKUP":SETTINGS_SUBTITLE_STEPS["A05_A07_STORAGE"][3:]}
PLAYBACK_PROOF_SUITE = "TV593_ANDROID11_STOCK_ARM64_LINE_PLAYBACK_STABILITY"
PLAYBACK_PROOF_CASES = ("L04_LINES", "N04_PLAYBACK_CHURN")
PLAYBACK_PROOF_STEPS = {
    "L04_LINES":VISUAL_FOLLOWUP_STEPS["L04_LINES"],
    "N04_PLAYBACK_CHURN":("N04_WARMUP_NORMAL_BACK_RELEASE", "N04_POST_WARMUP_SETTLED_BASELINE",
                           *(f"N04_CYCLE_{j}_RELEASE_AND_SETTLED" for j in range(1,5)),
                           "N04_HOSTED_SAMPLE_BOUNDED"),
}
SUBTITLE_OFFSET_SUITE = "TV593_ANDROID11_STOCK_ARM64_SUBTITLE_OFFSET"
SUBTITLE_OFFSET_CASES = ("P08_OFFSET",)
SUBTITLE_OFFSET_STEPS = {"P08_OFFSET":("OFFSET_ZERO_ACTIVITY", "OFFSET_DELAY_ACTIVITY",
                                        "OFFSET_ADVANCE_ACTIVITY", "OFFSET_RESET_ACTIVITY", "OFFSET_NORMAL_EXIT")}
EXTERNAL_SEARCH_SUITE = "TV593_ANDROID11_STOCK_ARM64_EXTERNAL_SEARCH"
EXTERNAL_SEARCH_CASES = ("P10_EXTERNAL","V09_SEARCH_DETAIL")
EXTERNAL_SEARCH_STEPS = {
    "P10_EXTERNAL": ("STOCK_AND_FIXTURE_READY","OWNED_EPISODE_PLAYING","CHOOSER_CANCEL_CONTINUED",
                      "ABSENT_TIME_CONTINUED","EXPLICIT_NONZERO_CONTINUED","EXPLICIT_ZERO_CONTINUED","NORMAL_BACK_RELEASED"),
    "V09_SEARCH_DETAIL": ("V09_COLLIDING_CARDS","V09_DELAYED_DETAIL","V09_REOPEN_SAME_SITE",
                          "V09_DELAYED_SEARCH","V09_NORMAL_EXIT"),
}
EXTERNAL_SEARCH_TAIL_SUITE = "TV593_ANDROID11_STOCK_ARM64_EXTERNAL_SEARCH_TAIL"
EXTERNAL_SEARCH_TAIL_CASES = ("P10_EXTERNAL","V09_SEARCH_TAIL")
EXTERNAL_SEARCH_TAIL_STEPS = {
    "P10_EXTERNAL": EXTERNAL_SEARCH_STEPS["P10_EXTERNAL"],
    "V09_SEARCH_TAIL": ("V09_DELAYED_SEARCH","V09_NORMAL_EXIT"),
}
EXTERNAL_RECENT_SUITE = "TV593_ANDROID11_STOCK_ARM64_EXTERNAL_RECENT"
EXTERNAL_RECENT_CASES = ("P10_EXTERNAL","V09_SEARCH_RECENT")
EXTERNAL_RECENT_STEPS = {
    "P10_EXTERNAL": EXTERNAL_SEARCH_STEPS["P10_EXTERNAL"],
    "V09_SEARCH_RECENT": EXTERNAL_SEARCH_TAIL_STEPS["V09_SEARCH_TAIL"],
}
P10_ONLY_SUITE = "TV593_ANDROID11_STOCK_ARM64_EXTERNAL_PLAYER_ONLY"
P10_ONLY_CASES = ("P10_EXTERNAL",)
P10_ONLY_STEPS = {"P10_EXTERNAL": EXTERNAL_RECENT_STEPS["P10_EXTERNAL"]}
V10_SKIP_AUTO_SUITE = "TV593_ANDROID11_STOCK_ARM64_VOD_AUTO_MARKERS"
V10_SKIP_AUTO_CASES = ("V10_SKIP_AUTO",)
V10_SKIP_AUTO_STEPS = {"V10_SKIP_AUTO":("AUTO_OPENING_SKIPPED_AND_PLAYING","AUTO_ENDING_ADVANCED_EARLY","NORMAL_BACK_AND_RELEASE")}
V06_PROFILES_SUITE = "TV593_ANDROID11_STOCK_ARM64_VOD_PROFILES"
V06_PROFILES_CASES = ("V06_PROFILE",)
V06_PROFILES_STEPS = {"V06_PROFILE":("A_POSITION_STORED","B_FRESH_PLAYBACK","B_DISTINCT_POSITION_AND_HISTORY",
                                     "TWO_PROFILE_FAVORITES","A_HISTORY_RESUMES","NORMAL_EXIT")}
V02_FILTERS_SUITE = "TV593_ANDROID11_STOCK_ARM64_CATEGORY_FILTERS"
V02_FILTERS_CASES = ("V02_FILTER",)
V02_FILTERS_STEPS = {"V02_FILTER":("INITIAL_EMPTY","FILTER_BLUE","REFRESH_BLUE","CLEAR_FILTER","CHANGE_SITE","NORMAL_EXIT")}
A06_SETTINGS_SUITE = "TV593_ANDROID11_STOCK_ARM64_SETTINGS_PREFS"
A06_SETTINGS_CASES = ("A06_PREFS",)
A06_SETTINGS_STEPS = {"A06_PREFS":("A06_CLEAN_STOCK_SETTINGS","A06_WARM_PREFERENCES_READBACK",
                                  "A06_COLD_PREFERENCES_READBACK","A06_NORMAL_CONTROLS_RESTORED_AFTER_COLD")}
LOCAL_SOURCES_SUITE = "TV593_ANDROID11_STOCK_ARM64_LOCAL_SOURCES"
LOCAL_SOURCES_CASES = ("L04_LINES","L04_LOCAL_STRM")
LOCAL_SOURCES_STEPS = {
    "L04_LINES":VISUAL_FOLLOWUP_STEPS["L04_LINES"],
    "L04_LOCAL_STRM":("L04_STRM_PLAIN_PLAYED_AND_EXITED","L04_STRM_BOM_PLAYED_AND_EXITED",
                     "L04_STRM_CLEANED_AND_PERMISSION_REVOKED"),
}
LIVE_IMPORT_SUITE = "TV593_ANDROID11_STOCK_ARM64_LIVE_IMPORT"
LIVE_IMPORT_CASES = ("L04_IMPORT", "L04_BLANK_UPDATE")
LIVE_IMPORT_STEPS = {
    "L04_IMPORT": ("L04_TXT_IMPORTED_AND_PLAYING", "L04_M3U_HEADER_AND_PLAYING",
                   "L04_BAD_UPDATE_REJECTION_QUEUED", "L04_OLD_SOURCE_RESELECTED_AND_PLAYING"),
    "L04_BLANK_UPDATE": ("L04_BLANK_UPDATE_REJECTION_QUEUED", "L04_OLD_SOURCE_RESELECTED_AFTER_BLANK"),
}
LOCAL_LINES_SUITE = "TV593_ANDROID11_STOCK_ARM64_LOCAL_LINES"
LOCAL_LINES_CASES = ("L04_LINES",)
LOCAL_LINES_STEPS = {"L04_LINES":LOCAL_SOURCES_STEPS["L04_LINES"]}
SCOPED_STEPS={LOCAL_LINES_VERSION:LOCAL_LINES_STEPS,LIVE_IMPORT_VERSION:LIVE_IMPORT_STEPS,LOCAL_SOURCES_VERSION:LOCAL_SOURCES_STEPS,EXTERNAL_SEARCH_VERSION:EXTERNAL_SEARCH_STEPS,EXTERNAL_SEARCH_TAIL_VERSION:EXTERNAL_SEARCH_TAIL_STEPS,EXTERNAL_RECENT_VERSION:EXTERNAL_RECENT_STEPS,A06_SETTINGS_VERSION:A06_SETTINGS_STEPS,P10_ONLY_VERSION:P10_ONLY_STEPS,V02_FILTERS_VERSION:V02_FILTERS_STEPS,V06_PROFILES_VERSION:V06_PROFILES_STEPS,V10_SKIP_AUTO_VERSION:V10_SKIP_AUTO_STEPS,LOCAL_REPLAY_VERSION:LOCAL_REPLAY_STEPS,VISUAL_FOLLOWUP_VERSION:VISUAL_FOLLOWUP_STEPS,
              SETTINGS_SUBTITLE_VERSION:SETTINGS_SUBTITLE_STEPS,COMMENTS_STORAGE_VERSION:COMMENTS_STORAGE_STEPS,
              PLAYBACK_PROOF_VERSION:PLAYBACK_PROOF_STEPS,SUBTITLE_OFFSET_VERSION:SUBTITLE_OFFSET_STEPS}
FORMAT_EVIDENCE_SUITE = "TV593_ANDROID11_STOCK_ARM64_FORMAT_EVIDENCE"
FORMAT_EVIDENCE_CASES = ("L04_LINES","P05_AV1_MPV_HARDWARE","P05_AV1_EXO_SURFACE","P05_H264_MPV_SURFACE")
CONTINUITY_SUITE = "TV593_ANDROID11_STOCK_ARM64_LINE_KEEP_SPEED"
CONTINUITY_CASES = ("L04_LINES","V06_SITE","P07_SPEED")
STOCK_DETAIL_SUITE = "TV593_ANDROID11_STOCK_ARM64_DIRECT_KEEP_SPEED"
STOCK_DETAIL_CASES = ("A02","P04_RTSP","P04_RTSPT","V06_SITE","P07_SPEED")
STOCK_REMOTE_SUITE = "TV593_ANDROID11_SYNTHETIC_ARM64_STOCK_REMOTE_RETURN"
STOCK_REMOTE_CASES = ("A02", "X14_OFF", "L05_NUMBER")
RETURN_WITNESS_SUITE = "TV593_ANDROID11_SYNTHETIC_ARM64_RETURN_WITNESS"
RETURN_WITNESS_CASES = ("A02", "N01_PLAYER", "X14_OFF")
RETURN_TRACE_OUTCOMES = {
    "N01_PLAYER": frozenset("""
        N01_TRACE_UNAVAILABLE N01_TRACE_OWNER_CHANGED N01_TRACE_WINDOW_LOST
        N01_TRACE_ERROR_COUNT_UNKNOWN N01_TRACE_ORDER_UNWITNESSED
        N01_TRACE_PREPARE_RETURNED N01_TRACE_PREPARE_ENTERED_ONLY
        N01_TRACE_CLAIMED_RETURN_UNWITNESSED N01_TRACE_CLAIMED_RETRY_REJECTED
        N01_TRACE_CLAIMED_PREPARE_UNWITNESSED N01_TRACE_ERROR_NOT_ELIGIBLE
        N01_TRACE_ADMISSION_UNWITNESSED N01_TRACE_CONFIRMED_LOSS_ADMISSION_REJECTED
        N01_TRACE_ERROR_BEFORE_PROOF_STALE_ACTIVE N01_TRACE_ERROR_BEFORE_CALLBACK
        N01_TRACE_ADMISSION_WITHOUT_PROOF
        N01_TRACE_DENY_NO_SCOPE N01_TRACE_DENY_NO_PLAY_WITNESS N01_TRACE_DENY_ALREADY_USED
        N01_TRACE_DENY_ERROR_KIND N01_TRACE_DENY_PLAYER_STATE
        N01_TRACE_ENGINE_HANDLED_REFRESH N01_TRACE_ENGINE_HANDLED_RECOVERED
    """.split()),
    "X14_OFF": frozenset(("X14_OPTICAL_FRAME_CONTINUOUS","X14_OPTICAL_FRAME_FORWARD_GAP",
                         "X14_OPTICAL_UNWITNESSED","X14_OPTICAL_FIXTURE_UNAVAILABLE",
                         "X14_OPTICAL_OWNER_UNWITNESSED","X14_OPTICAL_HELPER_FRAMES_UNWITNESSED",
                         "X14_OPTICAL_GUEST_CLOCK_UNWITNESSED","X14_OPTICAL_CLOCK_PAIR_UNWITNESSED",
                         "X14_OPTICAL_OBSERVER_UNAVAILABLE")),
}

POST_SWEEP_SUITE = "TV593_ANDROID11_SYNTHETIC_ARM64_POST_SWEEP_FOUR"
POST_SWEEP_CASES = ("A02", "N01_PLAYER", "X14_OFF", "L06_GUIDE", "P03_ENGINE")
ACCEPTANCE_SUITE = "TV593_ANDROID11_SYNTHETIC_ARM64_TV_ACCEPTANCE"
ACCEPTANCE_CASES = ("A02", "A03-A07", "V06_KEEP", "N01_EXTERNAL", "D07", "D08", "MEDIA_HLS", "MEDIA_DASH",
                    "MKV_TRANSPORT", "MKV_VISUAL", "VOD_DETAIL", "V06_HISTORY", "P13", "N01_HOME",
                    "N01_PLAYER", "X14_OFF", "X14_ON", "P03_ENGINE")
GUIDE_SWEEP_SUITE = "TV593_ANDROID11_SYNTHETIC_ARM64_TV_GUIDE_SWEEP"
GUIDE_SWEEP_CASES = (*ACCEPTANCE_CASES[:-1], "L06_GUIDE", ACCEPTANCE_CASES[-1])
ENGINE_SUITE = "TV593_ANDROID11_SYNTHETIC_DUAL_ABI_ENGINE"
ENGINE_CASES = ("A02", "P03_ENGINE")
HISTORY_SUITE = "TV593_ANDROID11_SYNTHETIC_DUAL_ABI_HISTORY"
HISTORY_CASES = ("A02", "V06_HISTORY")
RECOVERY_SUITE = "TV593_ANDROID11_SYNTHETIC_DUAL_ABI_RECOVERY"
RECOVERY_CASES = ("A02", "N01_HOME", "N01_PLAYER", "X14_ON")
LIFECYCLE_VERSIONS = (LIFECYCLE_VERSION,RECOVERY_VERSION)
LIFECYCLE_SUITE = "TV593_ANDROID11_SYNTHETIC_DUAL_ABI_LIFECYCLE"
LIFECYCLE_CASES = ("A02", "P13", "N01_HOME", "N01_PLAYER", "X14_OFF", "X14_ON")
CATALOG_SUITE = "TV593_ANDROID11_SYNTHETIC_DUAL_ABI_CATALOG"
CATALOG_FOCUS_SUITE = "TV593_ANDROID11_SYNTHETIC_DUAL_ABI_CATALOG_ONLY"
REGRESSION_VERSIONS = (REGRESSION_VERSION, CATALOG_VERSION, CATALOG_FOCUS_VERSION, HISTORY_VERSION, ENGINE_VERSION, *ARM64_TV_VERSIONS, *LIFECYCLE_VERSIONS)
REGRESSION_SUITE = "TV593_ANDROID11_SYNTHETIC_DUAL_ABI_REGRESSION"
REGRESSION_CASES = ("A02", "A03-A07", "D07", "D08", "MEDIA_HLS", "MEDIA_DASH",
                    "MKV_TRANSPORT", "MKV_VISUAL")
MEDIA_VERSION = 4
HLS_VERSION = 5
MKV_TRANSPORT_VERSION = 6
MKV_TRACK_VERSION = 7
MKV_VISUAL_VERSION = 8
MKV_VERSIONS = (MKV_TRACK_VERSION, MKV_VISUAL_VERSION)
MEDIA_SCHEMA_VERSIONS = (MEDIA_VERSION, HLS_VERSION, MKV_TRANSPORT_VERSION, *MKV_VERSIONS)
HLS_SUITE = "TV593_ANDROID11_SYNTHETIC_HLS"
MEDIA_SUITE = "TV593_ANDROID11_SYNTHETIC_MEDIA"
MKV_TRACK_SUITE = "TV593_ANDROID11_SYNTHETIC_MKV"
MKV_VISUAL_SUITE = "TV593_ANDROID11_SYNTHETIC_MKV_VISUAL"
MEDIA_ABIS = ("arm64-v8a",)
MEDIA_ENVIRONMENT = "ANDROID11_X86_64_ARM_TRANSLATION"
MEDIA_CASES_ORDER = ("MEDIA_HOME", "MEDIA_HLS", "MEDIA_DASH", "MEDIA_MKV")
MEDIA_FAMILIES = ("HLS","DASH","MKV")
MEDIA_CASES = tuple("MEDIA_"+x for x in MEDIA_FAMILIES)
MEDIA_PHASES = {
    "REQUESTS": {"VERIFIED"},
    "POSITION": {"POSITION_ADVANCED","PLAYING_PAIR_ABSENT","TITLE_PAIR_UNCONFIRMED",
                 "POSITION_UNAVAILABLE","POSITION_MOVED_BACK","POSITION_NOT_CONFIRMED","SAMPLE_TIME_INVALID"},
    "PLAYBACK": {"VERIFIED"},
    "FOREGROUND": {"VERIFIED"},
    "SKIP": {"NOT_RUN_INPUTS","NOT_RUN_TIME"},
}
MEDIA_CONTROLS = ("AUDIO","TEXT","SUBTITLE_CUE")
MKV_TRANSPORT = ("PAUSE","RESUME")
MKV_TRACK_STEPS = ("AUDIO_SELECT","AUDIO_READBACK","TEXT_SELECT","TEXT_READBACK")
MKV_CUE_STEPS = ("CUE_TRACK","CUE_LEAD","CUE_ACTIVE","CUE_TAIL")
MEDIA_OBSERVATIONS = {
    **{f"{case}_{phase}":(case,vals) for case in MEDIA_CASES for phase,vals in MEDIA_PHASES.items()},
    **{f"MEDIA_MKV_{key}":("MEDIA_MKV",{"VERIFIED","NOT_RUN","ASSERTION_NOT_MET"})
       for key in MEDIA_CONTROLS + MKV_TRANSPORT + MKV_TRACK_STEPS + MKV_CUE_STEPS},
}
HLS_PUBLICATION_OUTCOMES = {
    "POSITION_RATE_UNUSABLE","POSITION_PUBLICATION_UNAVAILABLE","POSITION_PUBLICATION_STALE",
    "POSITION_PUBLICATION_INVALID","POSITION_SECOND_PUBLICATION_PENDING","POSITION_RATE_CHANGED",
    "POSITION_PROGRESS_TOO_SMALL","POSITION_JUMP_IMPLAUSIBLE",
}


def media_observation(version, name):
    case, choices = MEDIA_OBSERVATIONS[name]
    if version != MKV_TRANSPORT_VERSION and name in {"MEDIA_MKV_"+k for k in MKV_TRANSPORT}:
        choices = set()
    if version not in MKV_VERSIONS and name.removeprefix("MEDIA_MKV_") in MKV_TRACK_STEPS:
        choices = set()
    if version != MKV_VISUAL_VERSION and name.removeprefix("MEDIA_MKV_") in MKV_CUE_STEPS:
        choices = set()
    if version == HLS_VERSION and name == "MEDIA_HLS_POSITION":
        choices = choices | HLS_PUBLICATION_OUTCOMES
    return case, choices


PHASES = ("INITIAL", "RUNNER_READY", "AVD_READY", "ANDROID_READY")
CAUSES = set("""
HOSTED_LINUX_RUNNER_ONLY SYSTEMD_REQUIRED KVM_DEVICE_MISSING KVM_API KVM_PERMISSION_OR_UNAVAILABLE
LOOPBACK_ONLY_REQUIRED ISOLATION_LAUNCH_FAILED ISOLATION_PATH_UNSUPPORTED RUNNER_PREFLIGHT_REQUIRED
CI_SOURCE_MISMATCH PRIOR_STEP_FAILED JOB_CANCELLED RECEIPT_NOT_FINAL
ADB_NAMESPACE AVD_DISK_LOW SDK_REQUIRED SDK_LICENSE_REQUIRED
SDK_DOWNLOAD_FAILED AVD_CREATE_FAILED AVD_NOT_PREPARED APK_INPUT_REFUSED EMULATOR_EXITED_DURING_BOOT
ANDROID_BOOT_INCOMPLETE API30_ADB OFFICIAL_NATIVE_BRIDGE_REQUIRED HOST_INPUT_FAILED
ADB_PRECONDITION INSTALL_REFUSED CLEANUP_FAILED RUNTIME_FAILURE INCOMPLETE_BATCH ANDROID_RECEIPT_INCOMPLETE
MEDIA_APK_NOT_STAGED MEDIA_FIXTURES_NOT_STAGED RECEIPT_LANE_MISMATCH
MEDIA_STAGE_FIXTURE_FFMPEG_MISSING MEDIA_STAGE_FIXTURE_FFPROBE_MISSING MEDIA_STAGE_FIXTURE_BOTH_MISSING
MEDIA_STAGE_FIXTURE_TOOL_UNVERIFIED MEDIA_STAGE_FIXTURE_PACKAGE_DIGEST MEDIA_STAGE_FIXTURE_BUDGET
MEDIA_STAGE_FIXTURE_PIN_UNVERIFIED
MEDIA_STAGE_FIXTURE_APT_PLAN_REFUSED MEDIA_STAGE_FIXTURE_APT_DIRECTORIES MEDIA_STAGE_FIXTURE_APT_CLOSURE_REFUSED
""".split())
FINAL = ("INCOMPLETE", "NOT_RUN")

def version_for_mode(mode):
    return {"full": 1, "synthetic-media": MKV_TRANSPORT_VERSION, "synthetic-hls": HLS_VERSION, "synthetic-mkv": MKV_VISUAL_VERSION}[mode]


def expected_abis(version):
    return MEDIA_ABIS if version in (*MEDIA_SCHEMA_VERSIONS, *ARM64_TV_VERSIONS) else ABIS


def case_order(version):
    if version == ACCEPTANCE_VERSION:
        return ACCEPTANCE_CASES
    if version == GUIDE_SWEEP_VERSION:
        return GUIDE_SWEEP_CASES
    if version == FOLLOWUP_VERSION:
        return FOLLOWUP_CASES
    if version == NAVIGATION_VERSION:
        return NAVIGATION_CASES
    if version == COVERAGE_VERSION:
        return COVERAGE_CASES
    if version == PAGING_VERSION:
        return PAGING_CASES
    if version == NATURAL_VERSION:
        return NATURAL_CASES
    if version == LOCAL_LINES_VERSION:
        return LOCAL_LINES_CASES
    if version == LIVE_IMPORT_VERSION:
        return LIVE_IMPORT_CASES
    if version == LOCAL_SOURCES_VERSION:
        return LOCAL_SOURCES_CASES
    if version == EXTERNAL_SEARCH_VERSION:
        return EXTERNAL_SEARCH_CASES
    if version == EXTERNAL_SEARCH_TAIL_VERSION:
        return EXTERNAL_SEARCH_TAIL_CASES
    if version == EXTERNAL_RECENT_VERSION:
        return EXTERNAL_RECENT_CASES
    if version == V06_PROFILES_VERSION:
        return V06_PROFILES_CASES
    if version == V10_SKIP_AUTO_VERSION:
        return V10_SKIP_AUTO_CASES
    if version == V02_FILTERS_VERSION:
        return V02_FILTERS_CASES
    if version == P10_ONLY_VERSION:
        return P10_ONLY_CASES
    if version == A06_SETTINGS_VERSION:
        return A06_SETTINGS_CASES
    if version == SUBTITLE_OFFSET_VERSION:
        return SUBTITLE_OFFSET_CASES
    if version == PLAYBACK_PROOF_VERSION:
        return PLAYBACK_PROOF_CASES
    if version == COMMENTS_STORAGE_VERSION:
        return COMMENTS_STORAGE_CASES
    if version == SETTINGS_SUBTITLE_VERSION:
        return SETTINGS_SUBTITLE_CASES
    if version == VISUAL_FOLLOWUP_VERSION:
        return VISUAL_FOLLOWUP_CASES
    if version == LOCAL_REPLAY_VERSION:
        return LOCAL_REPLAY_CASES
    if version == FORMAT_EVIDENCE_VERSION:
        return FORMAT_EVIDENCE_CASES
    if version == CONTINUITY_VERSION:
        return CONTINUITY_CASES
    if version == AV1_CONTROL_VERSION:
        return AV1_CONTROL_CASES
    if version == STOCK_DETAIL_VERSION:
        return STOCK_DETAIL_CASES
    if version == AV1_AB_VERSION:
        return AV1_AB_CASES
    if version == STOCK_REMOTE_VERSION:
        return STOCK_REMOTE_CASES
    if version == RETURN_WITNESS_VERSION:
        return RETURN_WITNESS_CASES
    if version == POST_SWEEP_VERSION:
        return POST_SWEEP_CASES
    if version == ENGINE_VERSION:
        return ENGINE_CASES
    if version == HISTORY_VERSION:
        return HISTORY_CASES
    if version == RECOVERY_VERSION:
        return RECOVERY_CASES
    if version == LIFECYCLE_VERSION:
        return LIFECYCLE_CASES
    if version == CATALOG_FOCUS_VERSION:
        return ("A02", "VOD_DETAIL")
    if version in REGRESSION_VERSIONS:
        return (*REGRESSION_CASES, "VOD_DETAIL") if version == CATALOG_VERSION else REGRESSION_CASES
    if version in MKV_VERSIONS:
        return ("MEDIA_HOME", "MEDIA_MKV")
    return ("MEDIA_HOME", "MEDIA_HLS") if version == HLS_VERSION else MEDIA_CASES_ORDER if version in (MEDIA_VERSION, MKV_TRANSPORT_VERSION) else CASES


def completed_label(body):
    return {1: "VERIFIED_BATCH", REGRESSION_VERSION: "VERIFIED_TV_REGRESSION", CATALOG_VERSION: "VERIFIED_TV_CATALOG", CATALOG_FOCUS_VERSION: "VERIFIED_TV_CATALOG_ONLY", LIFECYCLE_VERSION: "VERIFIED_TV_LIFECYCLE_ONLY", RECOVERY_VERSION: "VERIFIED_TV_RECOVERY_ONLY", HISTORY_VERSION: "VERIFIED_TV_HISTORY_ONLY", ENGINE_VERSION: "VERIFIED_TV_ENGINE_ONLY", ACCEPTANCE_VERSION: "VERIFIED_TV_ARM64_ACCEPTANCE", FOLLOWUP_VERSION: "VERIFIED_TV_ARM64_KEEP_WIFI_FOLLOWUP", GUIDE_SWEEP_VERSION: "VERIFIED_TV_ARM64_GUIDE_SWEEP", POST_SWEEP_VERSION: "VERIFIED_TV_ARM64_POST_SWEEP_FOUR", RETURN_WITNESS_VERSION: "VERIFIED_TV_ARM64_RETURN_WITNESS", STOCK_REMOTE_VERSION: "VERIFIED_TV_ARM64_STOCK_REMOTE_RETURN", NAVIGATION_VERSION: "VERIFIED_TV_ARM64_STOCK_NAVIGATION", COVERAGE_VERSION: "VERIFIED_TV_ARM64_QUEUE_VIDEO_FORMATS", PAGING_VERSION: "VERIFIED_TV_ARM64_PAGING_AV1", NATURAL_VERSION: "VERIFIED_TV_ARM64_NATURAL_END", AV1_AB_VERSION: "VERIFIED_TV_ARM64_AV1_ENGINE_PAIR", STOCK_DETAIL_VERSION: "VERIFIED_TV_ARM64_DIRECT_KEEP_SPEED", AV1_CONTROL_VERSION: "VERIFIED_TV_ARM64_NEUTRAL_FORMAT_CONTROLS", CONTINUITY_VERSION: "VERIFIED_TV_ARM64_LINE_KEEP_SPEED", FORMAT_EVIDENCE_VERSION: "VERIFIED_TV_ARM64_FORMAT_EVIDENCE", LOCAL_REPLAY_VERSION: "VERIFIED_TV_ARM64_LOCAL_REPLAY", VISUAL_FOLLOWUP_VERSION: "VERIFIED_TV_ARM64_VISUAL_FOLLOWUP", SETTINGS_SUBTITLE_VERSION: "VERIFIED_TV_ARM64_SETTINGS_SUBTITLE", EXTERNAL_SEARCH_VERSION:"VERIFIED_TV_ARM64_EXTERNAL_SEARCH", EXTERNAL_SEARCH_TAIL_VERSION:"VERIFIED_TV_ARM64_EXTERNAL_SEARCH_TAIL", EXTERNAL_RECENT_VERSION:"VERIFIED_TV_ARM64_EXTERNAL_RECENT", A06_SETTINGS_VERSION:"VERIFIED_TV_ARM64_SETTINGS_PREFS", P10_ONLY_VERSION:"VERIFIED_TV_ARM64_EXTERNAL_PLAYER_ONLY", V02_FILTERS_VERSION:"VERIFIED_TV_ARM64_CATEGORY_FILTERS", V06_PROFILES_VERSION:"VERIFIED_TV_ARM64_VOD_PROFILES", V10_SKIP_AUTO_VERSION:"VERIFIED_TV_ARM64_VOD_AUTO_MARKERS", LOCAL_SOURCES_VERSION:"VERIFIED_TV_ARM64_LOCAL_SOURCES", LIVE_IMPORT_VERSION:"VERIFIED_TV_ARM64_LIVE_IMPORT", LOCAL_LINES_VERSION:"VERIFIED_TV_ARM64_LOCAL_LINES", SUBTITLE_OFFSET_VERSION: "VERIFIED_TV_ARM64_SUBTITLE_OFFSET", PLAYBACK_PROOF_VERSION: "VERIFIED_TV_ARM64_LINE_PLAYBACK_STABILITY", COMMENTS_STORAGE_VERSION: "VERIFIED_TV_ARM64_COMMENTS_STORAGE", MEDIA_VERSION: "VERIFIED_MEDIA", MKV_TRANSPORT_VERSION: "VERIFIED_MEDIA", HLS_VERSION: "VERIFIED_HLS", MKV_TRACK_VERSION: "VERIFIED_MKV_TRACKS", MKV_VISUAL_VERSION: "VERIFIED_MKV_VISUAL"}[body["v"]]
CASE_EVIDENCE = {"STARTED", "VERIFIED", "ASSERTION_NOT_MET", "APP_CRASH_OR_ANR"}

def require(ok, label):
    if not ok:
        raise ValueError(label)

def unique(items):
    out = {}
    for key, value in items:
        require(key not in out, "DUPLICATE")
        out[key] = value
    return out

def canonical(body):
    return json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")

def identity(env):
    out = {key: env.get(name, "") for key, name in
           (("run", "GITHUB_RUN_ID"), ("attempt", "GITHUB_RUN_ATTEMPT"),
            ("source", "GITHUB_SHA"), ("job", "GITHUB_JOB"))}
    exact_identity(out)
    return out

def exact_identity(out):
    require(type(out) is dict and set(out) == {"run", "attempt", "source", "job"} and out["job"] == JOB and
            all(isinstance(out[k], str) for k in out) and re.fullmatch("[1-9][0-9]{0,19}", out["run"]) and
            re.fullmatch("[1-9][0-9]{0,5}", out["attempt"]) and re.fullmatch("[a-f0-9]{40}", out["source"]),
            "CI_IDENTITY")

def complete(body):
    abis, order = expected_abis(body["v"]), case_order(body["v"])
    return body["phase"] == "ANDROID_READY" and set(body["tests"]) == set(abis) and all(
        row["install"] == "VERIFIED" and row["cases"] == dict.fromkeys(order, "VERIFIED")
        for row in body["tests"].values())

def suite_for(version):
    return {1: SUITE, REGRESSION_VERSION: REGRESSION_SUITE, CATALOG_VERSION: CATALOG_SUITE, CATALOG_FOCUS_VERSION: CATALOG_FOCUS_SUITE, LIFECYCLE_VERSION: LIFECYCLE_SUITE, RECOVERY_VERSION: RECOVERY_SUITE, HISTORY_VERSION: HISTORY_SUITE, ENGINE_VERSION: ENGINE_SUITE, ACCEPTANCE_VERSION: ACCEPTANCE_SUITE, FOLLOWUP_VERSION: FOLLOWUP_SUITE, GUIDE_SWEEP_VERSION: GUIDE_SWEEP_SUITE, POST_SWEEP_VERSION: POST_SWEEP_SUITE, RETURN_WITNESS_VERSION: RETURN_WITNESS_SUITE, STOCK_REMOTE_VERSION: STOCK_REMOTE_SUITE, NAVIGATION_VERSION: NAVIGATION_SUITE, COVERAGE_VERSION: COVERAGE_SUITE, PAGING_VERSION: PAGING_SUITE, NATURAL_VERSION: NATURAL_SUITE, AV1_AB_VERSION: AV1_AB_SUITE, STOCK_DETAIL_VERSION: STOCK_DETAIL_SUITE, AV1_CONTROL_VERSION: AV1_CONTROL_SUITE, CONTINUITY_VERSION: CONTINUITY_SUITE, FORMAT_EVIDENCE_VERSION: FORMAT_EVIDENCE_SUITE, LOCAL_REPLAY_VERSION: LOCAL_REPLAY_SUITE, VISUAL_FOLLOWUP_VERSION: VISUAL_FOLLOWUP_SUITE, SETTINGS_SUBTITLE_VERSION: SETTINGS_SUBTITLE_SUITE, EXTERNAL_SEARCH_VERSION: EXTERNAL_SEARCH_SUITE, EXTERNAL_SEARCH_TAIL_VERSION: EXTERNAL_SEARCH_TAIL_SUITE, EXTERNAL_RECENT_VERSION: EXTERNAL_RECENT_SUITE, A06_SETTINGS_VERSION:A06_SETTINGS_SUITE, P10_ONLY_VERSION:P10_ONLY_SUITE, V02_FILTERS_VERSION:V02_FILTERS_SUITE, V06_PROFILES_VERSION:V06_PROFILES_SUITE, V10_SKIP_AUTO_VERSION:V10_SKIP_AUTO_SUITE, LOCAL_SOURCES_VERSION: LOCAL_SOURCES_SUITE, LIVE_IMPORT_VERSION: LIVE_IMPORT_SUITE, LOCAL_LINES_VERSION: LOCAL_LINES_SUITE, SUBTITLE_OFFSET_VERSION: SUBTITLE_OFFSET_SUITE, PLAYBACK_PROOF_VERSION: PLAYBACK_PROOF_SUITE, COMMENTS_STORAGE_VERSION: COMMENTS_STORAGE_SUITE, HLS_VERSION: HLS_SUITE, MKV_TRACK_VERSION: MKV_TRACK_SUITE, MKV_VISUAL_VERSION: MKV_VISUAL_SUITE}.get(version, MEDIA_SUITE)

def check(body):
    keys = {"v","suite","identity","phase","cause","final","tests"}
    require(type(body) is dict and type(body.get("v")) is int and body["v"] in (1, *REGRESSION_VERSIONS, *MEDIA_SCHEMA_VERSIONS), "SCHEMA")
    media = body["v"] in MEDIA_SCHEMA_VERSIONS
    require(set(body) == (keys | {"environment"} if media else keys) and
            body["suite"] == suite_for(body["v"]) and
            (not media or body["environment"] == MEDIA_ENVIRONMENT), "SCHEMA")
    acceptance = body["v"] in ARM64_TV_VERSIONS
    abis, order = expected_abis(body["v"]), case_order(body["v"])
    row_keys = {"install","cases","observations"} if media else {"install","cases","apk_sha256"} if acceptance else {"install","cases"}
    return_witness = body["v"] in (RETURN_WITNESS_VERSION,STOCK_REMOTE_VERSION)
    if return_witness: row_keys.add("diagnostics")
    scoped_steps=SCOPED_STEPS.get(body["v"])
    if scoped_steps: row_keys.add("proof")
    evidence = CASE_EVIDENCE | {"NOT_RUN"} if media or body["v"] in REGRESSION_VERSIONS else CASE_EVIDENCE
    exact_identity(body["identity"])
    phase, cause, final, tests = (body[k] for k in ("phase","cause","final","tests"))
    require(phase in PHASES and (cause is None or (isinstance(cause,str) and cause in CAUSES)) and
            (final is None or final in FINAL or final == completed_label(body)) and type(tests) is dict and set(tests) == set(abis), "RUN_STATE")
    if cause == "MEDIA_STAGE_FIXTURE_PIN_UNVERIFIED":
        require(body["v"] in (MKV_TRANSPORT_VERSION, *MKV_VERSIONS) and phase == "RUNNER_READY" and final == "NOT_RUN",
                "PINNED_MEDIA_CAUSE_SCOPE")
    for rec in tests.values():
        require(type(rec) is dict and set(rec) == row_keys and
                rec["install"] in ("NOT_RUN","UNADVERTISED","STARTED","VERIFIED") and
                type(rec["cases"]) is dict and set(rec["cases"]) <= set(order) and
                all(isinstance(k,str) and k in evidence for k in rec["cases"].values()), "ABI_STATE")
        require(phase == "ANDROID_READY" or rec["install"] == "NOT_RUN", "ANDROID_NOT_VERIFIED")
        require(not rec["cases"] or rec["install"] == "VERIFIED", "APK_NOT_VERIFIED")
        if acceptance:
            pin = rec["apk_sha256"]
            witnessed = isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin)
            require(bool(witnessed) if rec["install"] == "VERIFIED" else pin is None, "APK_PROOF_MISMATCH")
        if scoped_steps:
            proof=rec["proof"]
            require(type(proof) is dict and set(proof)<=set(scoped_steps), "LOCAL_REPLAY_PROOF_SCOPE")
            for name, stages in scoped_steps.items():
                chain=proof.get(name,[])
                outcome=rec["cases"].get(name)
                require(type(chain) is list and len(chain)<=len(stages) and tuple(chain)==stages[:len(chain)]
                        and (not chain or outcome not in (None,"NOT_RUN"))
                        and (outcome!="VERIFIED" or len(chain)==len(stages)), "LOCAL_REPLAY_PROOF_ORDER")
        if return_witness:
            diag = rec["diagnostics"]
            require(type(diag) is dict and set(diag) <= set(RETURN_TRACE_OUTCOMES) and
                    all(rec["cases"].get(key) in ("STARTED","VERIFIED","ASSERTION_NOT_MET","APP_CRASH_OR_ANR")
                        and isinstance(value,str) and value in RETURN_TRACE_OUTCOMES[key] for key,value in diag.items()),
                    "RETURN_DIAGNOSTIC_BOUNDARY")
        if media:
            obs = rec["observations"]
            require(type(obs) is dict and set(obs) <= set(MEDIA_OBSERVATIONS) and
                    all(isinstance(v, str) and v in media_observation(body["v"], k)[1]
                        and media_observation(body["v"], k)[0] in rec["cases"] for k, v in obs.items()),
                    "MEDIA_OBSERVATION_BOUNDARY")
            tracks_only = body["v"] in MKV_VERSIONS
            visual = body["v"] == MKV_VISUAL_VERSION
            controls = (("AUDIO","TEXT") + MKV_TRACK_STEPS + (MKV_CUE_STEPS+("SUBTITLE_CUE",) if visual else ()) if tracks_only else
                        MEDIA_CONTROLS + (MKV_TRANSPORT if body["v"] == MKV_TRANSPORT_VERSION else ()))
            attempted_controls = {"VERIFIED"} if body["v"] == MEDIA_VERSION else {"VERIFIED", "ASSERTION_NOT_MET"}
            if tracks_only:
                if rec["cases"].get("MEDIA_MKV") == "NOT_RUN":
                    require(not any(obs.get("MEDIA_MKV_"+key) in attempted_controls for key in controls),
                            "MKV_UNRUN_CASE_HAS_TRACK_ATTEMPT")
                if not visual:
                    require(obs.get("MEDIA_MKV_SUBTITLE_CUE", "NOT_RUN") == "NOT_RUN", "MKV_CUE_OUT_OF_SCOPE")
                attempted = {"VERIFIED", "ASSERTION_NOT_MET"}
                for kind in ("AUDIO", "TEXT"):
                    selection_status = obs.get(f"MEDIA_MKV_{kind}_SELECT")
                    readback_status = obs.get(f"MEDIA_MKV_{kind}_READBACK")
                    selected = selection_status == "VERIFIED"
                    require(readback_status not in attempted or selected, "MKV_READBACK_BEFORE_SELECTION")
                    track_status = obs.get(f"MEDIA_MKV_{kind}")
                    require(track_status != "NOT_RUN" or not (selection_status in attempted or readback_status in attempted),
                            "MKV_UNRUN_TRACK_HAS_ATTEMPT")
                    require(track_status != "VERIFIED" or (selected and readback_status == "VERIFIED"),
                            "MKV_TRACK_NOT_WITNESSED")
                if visual:
                    previous=obs.get("MEDIA_MKV_AUDIO")==obs.get("MEDIA_MKV_TEXT")=="VERIFIED"
                    for key in MKV_CUE_STEPS:
                        value=obs.get("MEDIA_MKV_"+key)
                        require(value is None or previous,"CUE_CHAIN_OUT_OF_ORDER")
                        previous=value=="VERIFIED"
                    require(obs.get("MEDIA_MKV_SUBTITLE_CUE")!="VERIFIED" or previous,"CUE_PIXELS_NOT_WITNESSED")
                else:
                    require(rec["cases"].get("MEDIA_MKV") != "VERIFIED" or
                            obs.get("MEDIA_MKV_SUBTITLE_CUE") == "NOT_RUN", "MKV_CUE_NOT_DECLARED")
            for case in MEDIA_CASES:
                if body["v"] != MEDIA_VERSION:  # Keep the historical v4 decoder compatible.
                    if case+"_SKIP" in obs:
                        require(rec["cases"].get(case) in ("STARTED", "NOT_RUN") and
                                sum(key.startswith(case+"_") for key in obs) == 1, "MEDIA_SKIP_CONTRADICTORY")
                    require(case+"_REQUESTS" not in obs or obs.get(case+"_FOREGROUND") == "VERIFIED",
                            "MEDIA_REQUESTS_BEFORE_FOREGROUND")
                    require(case+"_POSITION" not in obs or obs.get(case+"_REQUESTS") == "VERIFIED",
                            "MEDIA_POSITION_BEFORE_REQUESTS")
                played = obs.get(case+"_PLAYBACK") == "VERIFIED"
                if body["v"] != MEDIA_VERSION and case != "MEDIA_MKV":
                    require(not played or rec["cases"].get(case) != "NOT_RUN", "MEDIA_UNRUN_CASE_HAS_PLAYBACK")
                if played:
                    require(obs.get(case+"_REQUESTS") == "VERIFIED" and obs.get(case+"_FOREGROUND") == "VERIFIED"
                            and obs.get(case+"_POSITION") == "POSITION_ADVANCED"
                            and case+"_SKIP" not in obs, "MEDIA_PLAYBACK_EVIDENCE")
                if rec["cases"].get(case) == "VERIFIED":
                    require(played and (case != "MEDIA_MKV" or all(
                        obs.get(case+"_"+key) == "VERIFIED" for key in controls)),
                        "MEDIA_CASE_NOT_WITNESSED")
            if any(obs.get("MEDIA_MKV_"+key) in attempted_controls for key in controls):
                require(obs.get("MEDIA_MKV_PLAYBACK") == "VERIFIED", "MEDIA_CONTROL_BEFORE_PLAYBACK")
            if obs.get("MEDIA_MKV_RESUME") in attempted_controls:
                require(obs.get("MEDIA_MKV_PAUSE") == "VERIFIED", "MEDIA_RESUME_BEFORE_PAUSE")
            if obs.get("MEDIA_MKV_SUBTITLE_CUE") == "VERIFIED":
                require(obs.get("MEDIA_MKV_TEXT") == "VERIFIED", "MEDIA_CUE_BEFORE_TRACK")
            require(not (set(rec["cases"]) & set(MEDIA_CASES)) or
                    rec["cases"].get("MEDIA_HOME") == "VERIFIED", "MEDIA_HOME_REQUIRED")
        visible = [k for k in order if k in rec["cases"]]
        # The two import cases share an exact HTTP/reverse lease, so their
        # verdicts stay uncommitted until that lease is removed. Only a fully
        # witnessed basic journey may hand an in-progress lease to the tail.
        shared_import = body["v"]==LIVE_IMPORT_VERSION and visible==list(LIVE_IMPORT_CASES) and (
            rec["cases"].get("L04_BLANK_UPDATE")=="STARTED" and
            tuple(rec["proof"].get("L04_IMPORT",()))==LIVE_IMPORT_STEPS["L04_IMPORT"])
        require(visible == list(order[:len(visible)]) and
                (shared_import or all(rec["cases"][k] != "STARTED" for k in visible[:-1])), "CASE_ORDER")
    require(final != completed_label(body) or (cause is None and complete(body)), "FALSE_COMPLETE")
    require(final != "NOT_RUN" or phase != "ANDROID_READY", "FALSE_NOT_RUN")
    require((cause is None or final in ("NOT_RUN","INCOMPLETE")) and
            (final != "INCOMPLETE" or phase == "ANDROID_READY"), "FINAL_STATE")
    return body

def encode(body):
    check(body)
    blob = canonical(body)
    raw = canonical({"checkpoint": body, "sha256":hashlib.sha256(blob).hexdigest()}) + b"\n"
    require(len(raw) <= BOUND,"SIZE")
    return raw

def decode(raw, expected):
    require(type(raw) is bytes and 2 <= len(raw) <= BOUND, "SIZE")
    box = json.loads(raw.decode("ascii"), object_pairs_hook=unique)
    require(type(box) is dict and set(box) == {"checkpoint","sha256"}, "ENVELOPE")
    body = check(box["checkpoint"])
    require(expected == body["identity"] and encode(body) == raw, "WRONG_RUN_OR_CHECKSUM")
    return body

def exact_dir(folder):
    info = folder.lstat()
    require(folder.resolve() == folder and stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and
            stat.S_IMODE(info.st_mode) == 0o700, "RECEIPT_FOLDER")

def read_fixed(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s = os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and
                stat.S_IMODE(s.st_mode) == 0o600 and s.st_nlink == 1 and s.st_size <= limit, "RECEIPT_FILE")
        data = f.read(limit+1)
    require(len(data) <= limit, "SIZE")
    return data

def write(folder, raw):
    exact_dir(folder)
    with tempfile.NamedTemporaryFile(dir=folder, mode="wb", prefix=".checkpoint-", delete=False) as f:
        name = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            os.replace(name, folder/"receipt.json")
            d = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
            try:
                os.fsync(d)
            finally:
                os.close(d)
        finally:
            name.unlink(missing_ok=True)

class Receipt:
    def __init__(self, folder, who):
        self.folder, self.who = Path(folder), who
        exact_identity(who)

    def start(self, *, media=False, hls_only=False, mkv_only=False, mkv_visual=False, regression=False, catalog=False, catalog_focus=False, lifecycle=False, recovery=False, history=False, engine=False, acceptance=False, followup=False, guide_sweep=False, post_sweep=False, return_witness=False, stock_remote=False, navigation=False, coverage=False, paging=False, natural=False, av1_ab=False, stock_detail=False, av1_control=False, continuity=False, format_evidence=False, local_replay=False, visual_followup=False, settings_subtitle=False, comments_storage=False, playback_proof=False, subtitle_offset=False, external_search=False, external_search_tail=False, external_recent=False, p10_only=False, a06_settings=False, v02_filters=False, v06_profiles=False, v10_skip_auto=False, local_sources=False, live_import=False, local_lines=False):
        require(not (hls_only and mkv_only) and (media or not (hls_only or mkv_only)) and
                (mkv_only or not mkv_visual) and not (regression and media) and (not catalog or regression)
                and sum((bool(catalog),bool(catalog_focus),bool(lifecycle),bool(recovery),bool(history),bool(engine),bool(acceptance),bool(followup),bool(guide_sweep),bool(post_sweep),bool(return_witness),bool(stock_remote),bool(navigation),bool(coverage),bool(paging),bool(natural),bool(av1_ab),bool(stock_detail),bool(av1_control),bool(continuity),bool(format_evidence),bool(local_replay),bool(visual_followup),bool(settings_subtitle),bool(comments_storage),bool(playback_proof),bool(subtitle_offset),bool(external_search),bool(external_search_tail),bool(external_recent),bool(p10_only),bool(a06_settings),bool(v02_filters),bool(v06_profiles),bool(v10_skip_auto),bool(local_sources),bool(live_import),bool(local_lines)))<=1
                and (not (catalog_focus or lifecycle or recovery or history or engine or acceptance or followup or guide_sweep or post_sweep or return_witness or stock_remote or navigation or coverage or paging or natural or av1_ab or stock_detail or av1_control or continuity or format_evidence or local_replay or visual_followup or settings_subtitle or comments_storage or playback_proof or subtitle_offset or external_search or external_search_tail or external_recent or p10_only or a06_settings or v02_filters or v06_profiles or v10_skip_auto or local_sources or live_import or local_lines) or regression), "RECEIPT_LANE_MISMATCH")
        self.folder.mkdir(mode=0o700)
        version = (MKV_VISUAL_VERSION if mkv_visual else MKV_TRACK_VERSION) if mkv_only else HLS_VERSION if hls_only else MKV_TRANSPORT_VERSION if media else FOLLOWUP_VERSION if followup else LOCAL_LINES_VERSION if local_lines else LIVE_IMPORT_VERSION if live_import else LOCAL_SOURCES_VERSION if local_sources else V10_SKIP_AUTO_VERSION if v10_skip_auto else V06_PROFILES_VERSION if v06_profiles else V02_FILTERS_VERSION if v02_filters else P10_ONLY_VERSION if p10_only else A06_SETTINGS_VERSION if a06_settings else EXTERNAL_RECENT_VERSION if external_recent else EXTERNAL_SEARCH_TAIL_VERSION if external_search_tail else EXTERNAL_SEARCH_VERSION if external_search else SUBTITLE_OFFSET_VERSION if subtitle_offset else PLAYBACK_PROOF_VERSION if playback_proof else COMMENTS_STORAGE_VERSION if comments_storage else SETTINGS_SUBTITLE_VERSION if settings_subtitle else VISUAL_FOLLOWUP_VERSION if visual_followup else LOCAL_REPLAY_VERSION if local_replay else FORMAT_EVIDENCE_VERSION if format_evidence else CONTINUITY_VERSION if continuity else AV1_CONTROL_VERSION if av1_control else STOCK_DETAIL_VERSION if stock_detail else AV1_AB_VERSION if av1_ab else NATURAL_VERSION if natural else PAGING_VERSION if paging else COVERAGE_VERSION if coverage else NAVIGATION_VERSION if navigation else STOCK_REMOTE_VERSION if stock_remote else RETURN_WITNESS_VERSION if return_witness else POST_SWEEP_VERSION if post_sweep else GUIDE_SWEEP_VERSION if guide_sweep else ACCEPTANCE_VERSION if acceptance else ENGINE_VERSION if engine else HISTORY_VERSION if history else RECOVERY_VERSION if recovery else LIFECYCLE_VERSION if lifecycle else CATALOG_FOCUS_VERSION if catalog_focus else CATALOG_VERSION if catalog else REGRESSION_VERSION if regression else 1
        body = dict(v=version,suite=suite_for(version),
                    identity=self.who, phase="INITIAL", cause=None, final=None,
                    tests={a:dict(install="NOT_RUN",cases={}) for a in expected_abis(version)})
        if version in ARM64_TV_VERSIONS:
            for row in body["tests"].values():row["apk_sha256"] = None
        if version in SCOPED_STEPS:
            for row in body["tests"].values():row["proof"] = {}
        if version in (RETURN_WITNESS_VERSION,STOCK_REMOTE_VERSION):
            for row in body["tests"].values():row["diagnostics"] = {}
        if media:
            body["environment"] = MEDIA_ENVIRONMENT
            for row in body["tests"].values():
                row["observations"] = {}
        write(self.folder, encode(body))

    def load(self):
        exact_dir(self.folder)
        return decode(read_fixed(self.folder/"receipt.json", BOUND), self.who)

    def edit(self, update):
        # Only one writer is ever active: outer process waits for the isolated child.
        body = self.load()
        require(body["final"] is None, "RECEIPT_CLOSED")
        update(body)
        write(self.folder, encode(body))

    def advance(self, phase):
        def update(body):
            require(PHASES.index(phase) == PHASES.index(body["phase"])+1, "PHASE_ORDER")
            body["phase"] = phase
        self.edit(update)

    def install(self, abi, state, *, apk_sha256=None):
        def update(body):
            row = body["tests"][abi]
            require(body["phase"] == "ANDROID_READY" and (row["install"],state) in
                    (("NOT_RUN","STARTED"),("STARTED","VERIFIED"),("NOT_RUN","UNADVERTISED")), "INSTALL_ORDER")
            if body["v"] in ARM64_TV_VERSIONS and state == "VERIFIED":
                require(isinstance(apk_sha256,str) and re.fullmatch("[a-f0-9]{64}",apk_sha256), "APK_PROOF_MISMATCH")
                row["apk_sha256"] = apk_sha256
            else:
                require(apk_sha256 is None,"APK_PROOF_MISMATCH")
            row["install"] = state
        self.edit(update)

    def case(self, abi, key, outcome):
        def update(body):
            row = body["tests"][abi]
            prev = row["cases"].get(key)
            require(row["install"] == "VERIFIED" and (prev,outcome) in
                    ((None,"STARTED"),("STARTED","VERIFIED"),("STARTED","ASSERTION_NOT_MET"),
                     ("STARTED","APP_CRASH_OR_ANR"), ("STARTED","NOT_RUN")), "CASE_TRANSITION")
            row["cases"][key] = outcome
        self.edit(update)

    def observe(self, abi, name, outcome):
        def update(body):
            require(body["v"] in MEDIA_SCHEMA_VERSIONS and name in MEDIA_OBSERVATIONS, "MEDIA_OBSERVATION_NAME")
            row = body["tests"][abi]
            case, choices = media_observation(body["v"], name)
            require(row["cases"].get(case) == "STARTED" and outcome in choices and
                    name not in row["observations"], "MEDIA_OBSERVATION_ORDER")
            row["observations"][name] = outcome
        self.edit(update)

    def local_phase(self, abi, case, stage):
        def update(body):
            steps=SCOPED_STEPS.get(body["v"],{})
            require(case in steps,
                    "LOCAL_REPLAY_PROOF_SCOPE")
            row=body["tests"][abi]
            require(row["cases"].get(case)=="STARTED","LOCAL_REPLAY_PROOF_SCOPE")
            chain=row["proof"].setdefault(case,[])
            stages=steps[case]
            require(len(chain)<len(stages) and stage==stages[len(chain)],"LOCAL_REPLAY_PROOF_ORDER")
            chain.append(stage)
        self.edit(update)

    def return_trace(self, abi, case, outcome):
        def update(body):
            require(body["v"] in (RETURN_WITNESS_VERSION,STOCK_REMOTE_VERSION) and case in RETURN_TRACE_OUTCOMES,
                    "RETURN_DIAGNOSTIC_BOUNDARY")
            row = body["tests"][abi]
            require(row["cases"].get(case) == "STARTED" and outcome in RETURN_TRACE_OUTCOMES[case]
                    and case not in row["diagnostics"], "RETURN_DIAGNOSTIC_BOUNDARY")
            row["diagnostics"][case] = outcome
        self.edit(update)

    def finish(self, refusal=None):
        body = self.load()
        if body["final"] is not None:
            return
        def update(body):
            body["cause"] = refusal
            body["final"] = ("NOT_RUN" if body["phase"] != "ANDROID_READY" else
                             completed_label(body) if refusal is None and complete(body) else "INCOMPLETE")
        self.edit(update)

    def export(self, dest, job_status):
        # The workflow supplies the status of the primary job before this best-effort step.
        # If a prior step was fatal after the child recorded evidence, retain the cases
        # but never export a verified completion for a failed/cancelled primary job.
        causes = {"success": "RECEIPT_NOT_FINAL", "failure": "PRIOR_STEP_FAILED", "cancelled": "JOB_CANCELLED"}
        require(job_status in causes, "CI_JOB_STATUS")
        body = self.load()
        if body["final"] is None or (body["final"] == completed_label(body) and job_status != "success"):
            body["final"] = "INCOMPLETE" if body["phase"] == "ANDROID_READY" else "NOT_RUN"
            body["cause"] = causes[job_status]
        raw = encode(body)
        dest.mkdir(mode=0o700)
        write(dest, raw)
        return body

def signed_pair(pair, who, *, media=False):
    exact_identity(who)
    if media:
        exact_dir(pair)
    data = json.loads(read_fixed(pair/"signed-pair.json", 512).decode("ascii"), object_pairs_hook=unique)
    require(type(data) is dict and set(data) == {"identity", "sha256"} and data["identity"] == who,
            "APK_INPUT_REFUSED")
    hashes = data["sha256"]
    require(type(hashes) is dict and set(hashes) == set(MEDIA_ABIS if media else ABIS) and
            all(isinstance(v,str) and re.fullmatch("[a-f0-9]{64}",v) for v in hashes.values()),
            "APK_INPUT_REFUSED")
    return hashes

def staged_media(pair, who, *, hls_only=False):
    # Verify the actual bounded files before cleaning the inputs or launching
    # Android; an otherwise valid same-job JSON alone is not a package.
    pins = signed_pair(pair, who, media=True)
    abi, = MEDIA_ABIS
    apk = pair / (abi + ".apk")
    entries = {p.name for p in pair.iterdir()}
    product = {"signed-pair.json", apk.name}
    helper = {"media-helper.apk", "media-helper.json"}
    require(entries == product or (not hls_only and entries == product | helper), "APK_INPUT_REFUSED")
    data = read_fixed(apk, 192 * 1024**2)
    require(data.startswith(b"PK\x03\x04") and hashlib.sha256(data).hexdigest() == pins[abi], "APK_INPUT_REFUSED")
    if entries != product:
        info = json.loads(read_fixed(pair / "media-helper.json", 512).decode("ascii"), object_pairs_hook=unique)
        require(type(info) is dict and set(info) == {"identity","size","sha256"} and info["identity"] == who
                and type(info["size"]) is int and 0 < info["size"] <= 128 * 1024, "APK_INPUT_REFUSED")
        data = read_fixed(pair / "media-helper.apk", info["size"])
        require(data.startswith(b"PK\x03\x04") and len(data) == info["size"]
                and hashlib.sha256(data).hexdigest() == info["sha256"], "APK_INPUT_REFUSED")
    return apk, pins[abi]


def failure(label):
    if label in CAUSES:
        return label
    if label.startswith(("SDK_LICENSE","EMULATOR_LICENSE","API30_IMAGE_LICENSE")):
        return "SDK_LICENSE_REQUIRED"
    if label.endswith("_DOWNLOAD_FAILED") or label.endswith("_DOWNLOAD_TIMEOUT"):
        return "SDK_DOWNLOAD_FAILED"
    if label.startswith(("KVM_ACCEL",)):
        return "KVM_PERMISSION_OR_UNAVAILABLE"
    if label.startswith(("SDK","ADB_MISSING","API30_IMAGE","EMULATOR_MISSING")):
        return "SDK_REQUIRED"
    if label.startswith(("AVD_DISK",)):
        return "AVD_DISK_LOW"
    if label.startswith(("AVD_CREATE","LIST_AVD","AVD_PATH")):
        return "AVD_CREATE_FAILED"
    if label.startswith(("ISOLATED_",)):
        return "ISOLATION_LAUNCH_FAILED"
    if label.startswith(("ADB_","HARDWARE_IME","ANDROID_KEY")):
        return "ADB_PRECONDITION"
    if label.startswith(("INSTALLED_","INSTALL_","PACKAGE_","BASE_PATH","EXISTING_INSTALL","BOOT_PERMISSION")):
        return "INSTALL_REFUSED"
    if label in ("TEST_UNINSTALL_FAILED","FIXTURE_UNINSTALL_FAILED","MEDIA_HELPER_UNINSTALL"):
        return "CLEANUP_FAILED"
    if label.startswith(("MISSING_","PAIR_TEMP_PATH")):
        return "APK_INPUT_REFUSED"
    return "RUNTIME_FAILURE"
