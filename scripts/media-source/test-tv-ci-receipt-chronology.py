# SPDX-License-Identifier: GPL-3.0-only
"""Receipt writer and reader contract without an Android run, real input or network."""
import argparse
import contextlib
from copy import deepcopy
from pathlib import Path
import os
import runpy
import tempfile

WHO = dict(run="681", job="android-test", source="c"*40, attempt="1")
ABI = "arm64-v8a"
FORM = {"HLS":"synthetic-hls","DASH":"synthetic-media","MKV":"synthetic-mkv"}
PASSED = {"HLS":"VERIFIED_HLS","MKV":"VERIFIED_MKV_TRACKS"}
TYPES = ("FOREGROUND","REQUESTS","POSITION","PLAYBACK")
STAGES = ("VERIFIED","VERIFIED","POSITION_ADVANCED","VERIFIED")

@contextlib.contextmanager
def trial(C,family,*,broad=False):
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory).resolve()
        receipt=C["Receipt"](root/"record",WHO)
        mode="synthetic-media" if broad else FORM[family]
        receipt.start(media=True,hls_only=mode=="synthetic-hls",mkv_only=mode=="synthetic-mkv")
        for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
            receipt.advance(step)
        for state in ("STARTED","VERIFIED"):
            receipt.install(ABI,state)
        receipt.case(ABI,"MEDIA_HOME","STARTED")
        receipt.case(ABI,"MEDIA_HOME","VERIFIED")
        body=receipt.load()
        target="MEDIA_"+family
        for key in C["case_order"](body["v"])[1:]:
            receipt.case(ABI,key,"STARTED")
            if key==target:
                break
            receipt.observe(ABI,key+"_SKIP","NOT_RUN_INPUTS")
            receipt.case(ABI,key,"NOT_RUN")
        def observe(field,value):
            receipt.observe(ABI,target+"_"+field,value)
        yield root,receipt,observe

def motion(observe,n=4):
    for field,value in list(zip(TYPES,STAGES))[:n]:
        observe(field,value)

def steps(observe):
    for track in ("AUDIO","TEXT"):
        observe(track+"_SELECT","VERIFIED")
        observe(track+"_READBACK","VERIFIED")
        observe(track,"VERIFIED")
    observe("SUBTITLE_CUE","NOT_RUN")

def expect_error(rejected, label):
    try:
        rejected()
    except ValueError as err:
        assert str(err)==label,(label,str(err))
        return True
    return False

def check(C):
    results=[]
    def case(label,action):
        try:
            yes=bool(action())
        except (ValueError, AssertionError) as e:
            print("FAIL",label,str(e))
            results.append(False)
            return
        results.append(yes)
        print("PASS" if yes else "FAIL",label)

    def blocked(family, prepared, next_field, expect, *, broad=False):
        with trial(C,family,broad=broad) as (_,receipt,observe):
            prepared(observe)
            before=receipt.load()
            was_blocked=expect_error(lambda:observe(*next_field),expect)
            return was_blocked and before==receipt.load()
    for family in FORM:
        case(family+"_GET_WITHOUT_FOREGROUND",lambda:
             blocked(family,lambda _:None,("REQUESTS","VERIFIED"),"MEDIA_REQUESTS_BEFORE_FOREGROUND"))
        case(family+"_FAILED_PUBLICATION_WITHOUT_MEDIA_BODY",lambda:
             blocked(family,lambda o:motion(o,1),("POSITION","PLAYING_PAIR_ABSENT"),"MEDIA_POSITION_BEFORE_REQUESTS"))
        case(family+"_SKIP_THEN_DEVICE_DATA",lambda:
             blocked(family,lambda o:o("SKIP","NOT_RUN_TIME"),("FOREGROUND","VERIFIED"),"MEDIA_SKIP_CONTRADICTORY"))
        case(family+"_DEVICE_DATA_THEN_SKIP",lambda:
             blocked(family,lambda o:motion(o,1),("SKIP","NOT_RUN_TIME"),"MEDIA_SKIP_CONTRADICTORY"))

    def wrong_terminal_after_skip(status):
        with trial(C,"HLS") as (_,receipt,observe):
            observe("SKIP","NOT_RUN_TIME")
            before=receipt.load()
            return expect_error(lambda:receipt.case(ABI,"MEDIA_HLS",status),"MEDIA_SKIP_CONTRADICTORY") and before==receipt.load()
    for status in ("ASSERTION_NOT_MET","APP_CRASH_OR_ANR"):
        case("SKIP_THEN_"+status,lambda:wrong_terminal_after_skip(status))
    case("MKV_CONTROL_ATTEMPT_AFTER_MISSING_PLAYBACK",lambda:
         blocked("MKV",lambda o:motion(o,2),("AUDIO","ASSERTION_NOT_MET"),"MEDIA_CONTROL_BEFORE_PLAYBACK"))
    case("BROAD_MKV_RESUME_ATTEMPT_AFTER_MISSING_PLAYBACK",lambda:
         blocked("MKV",lambda o:motion(o,2),("RESUME","ASSERTION_NOT_MET"),"MEDIA_CONTROL_BEFORE_PLAYBACK",broad=True))
    case("MKV_READBACK_FAILURE_WITHOUT_SELECT",lambda:
         blocked("MKV",motion,("TEXT_READBACK","ASSERTION_NOT_MET"),"MKV_READBACK_BEFORE_SELECTION"))
    case("MKV_READBACK_FAILURE_AFTER_REFUSED_SELECT",lambda:
         blocked("MKV",lambda o:(motion(o),o("TEXT_SELECT","ASSERTION_NOT_MET")),
                 ("TEXT_READBACK","ASSERTION_NOT_MET"),"MKV_READBACK_BEFORE_SELECTION"))
    case("MKV_NOT_RUN_CANNOT_ERASE_CONFIRMED_SELECTION",lambda:
         blocked("MKV",lambda o:(motion(o),o("AUDIO_SELECT","VERIFIED")),
                 ("AUDIO","NOT_RUN"),"MKV_UNRUN_TRACK_HAS_ATTEMPT"))
    case("MKV_NOT_RUN_CANNOT_ERASE_REFUSED_SELECTION",lambda:
         blocked("MKV",lambda o:(motion(o),o("AUDIO_SELECT","ASSERTION_NOT_MET")),
                 ("AUDIO","NOT_RUN"),"MKV_UNRUN_TRACK_HAS_ATTEMPT"))

    case("BROAD_MKV_RESUME_FAILURE_NEEDS_SUCCESSFUL_PAUSE",lambda:
         blocked("MKV",lambda o:(motion(o),o("PAUSE","ASSERTION_NOT_MET")),
                 ("RESUME","ASSERTION_NOT_MET"),"MEDIA_RESUME_BEFORE_PAUSE",broad=True))

    def blocked_terminal(family,prepare,label):
        with trial(C,family) as (_,receipt,observe):
            prepare(observe)
            before=receipt.load()
            blocked=expect_error(lambda:receipt.case(ABI,"MEDIA_"+family,"NOT_RUN"),label)
            return blocked and before==receipt.load()

    for family in ("HLS","DASH"):
        case(family+"_VERIFIED_PLAYBACK_CANNOT_END_UNRUN",lambda:
             blocked_terminal(family,motion,"MEDIA_UNRUN_CASE_HAS_PLAYBACK"))
    case("V7_REAL_SELECT_CANNOT_END_UNRUN",lambda:
         blocked_terminal("MKV",lambda o:(motion(o),o("AUDIO_SELECT","VERIFIED")),
                          "MKV_UNRUN_CASE_HAS_TRACK_ATTEMPT"))
    case("V7_OPEN_ATTEMPT_WITHOUT_SELECTION_CANNOT_END_UNRUN",lambda:
         blocked_terminal("MKV",lambda o:(motion(o),o("TEXT","ASSERTION_NOT_MET")),
                          "MKV_UNRUN_CASE_HAS_TRACK_ATTEMPT"))

    def proper(family, action, next_case, wanted, *, broad=False, export_status="success"):
        with trial(C,family,broad=broad) as (root,receipt,observe):
            action(observe)
            key="MEDIA_"+family
            receipt.case(ABI,key,next_case)
            receipt.finish()
            data=receipt.export(root/"published",export_status)
            raw=(root/"published/receipt.json").read_bytes()
            return (data["final"]==wanted and C["decode"](raw,WHO)==data and len(raw)<=8192
                    and list((root/"published").iterdir())==[root/"published/receipt.json"])

    case("REAL_HLS_ORDER_AND_EXPORT", lambda:proper("HLS",motion,"VERIFIED",PASSED["HLS"]))
    case("HLS_PRIMARY_FAILURE_PRESERVES_PLAYBACK_BUT_NOT_COMPLETION",lambda:
         proper("HLS",motion,"VERIFIED","INCOMPLETE",export_status="failure"))
    case("DASH_PARTIAL_PROVIDER_BYTES_AND_POSITION_FAILURE",lambda:
         proper("DASH",lambda o:(motion(o,2),o("POSITION","PLAYING_PAIR_ABSENT")),"ASSERTION_NOT_MET","INCOMPLETE"))
    case("FOREGROUND_ONLY_WITHOUT_INVENTED_REQUESTS",lambda:
         proper("HLS",lambda o:motion(o,1),"ASSERTION_NOT_MET","INCOMPLETE"))
    case("REAL_PREEXECUTION_SKIP",lambda:
         proper("HLS",lambda o:o("SKIP","NOT_RUN_TIME"),"NOT_RUN","INCOMPLETE"))
    case("MKV_PICK_READBACK_AND_EXPLICITLY_UNRUN_CUE",lambda:
         proper("MKV",lambda o:(motion(o),steps(o)),"VERIFIED",PASSED["MKV"]))
    case("MKV_PLAYED_BUT_TRACKS_WERE_NOT_RUN_WITHOUT_SKIP_FLAG",lambda:
         proper("MKV",lambda o:(motion(o),o("SUBTITLE_CUE","NOT_RUN"),
                 o("AUDIO","NOT_RUN"),o("TEXT","NOT_RUN")),"NOT_RUN","INCOMPLETE"))
    case("MKV_CLICK_READBACK_SUCCESS_BUT_CLOSE_FAILED",lambda:
         proper("MKV",lambda o:(motion(o),o("AUDIO_SELECT","VERIFIED"),o("AUDIO_READBACK","VERIFIED"),
                 o("AUDIO","ASSERTION_NOT_MET")),"ASSERTION_NOT_MET","INCOMPLETE"))
    case("MKV_READBACK_FAILED_AFTER_REAL_SELECT",lambda:
         proper("MKV",lambda o:(motion(o),o("TEXT_SELECT","VERIFIED"),o("TEXT_READBACK","ASSERTION_NOT_MET"),
                 o("TEXT","ASSERTION_NOT_MET")),"ASSERTION_NOT_MET","INCOMPLETE"))
    case("BROAD_MKV_PAUSE_PROOF_ONLY_AFTER_PLAYBACK",lambda:
         proper("MKV",lambda o:(motion(o),o("PAUSE","VERIFIED"),o("RESUME","ASSERTION_NOT_MET")),
                "ASSERTION_NOT_MET","INCOMPLETE",broad=True))
    case("BROAD_MKV_TRACKS_OBSERVED_WHILE_VISUAL_CUE_UNRUN",lambda:
         proper("MKV",lambda o:(motion(o),o("PAUSE","VERIFIED"),o("RESUME","VERIFIED"),
                 o("AUDIO","VERIFIED"),o("TEXT","VERIFIED"),o("SUBTITLE_CUE","NOT_RUN")),
                "NOT_RUN","INCOMPLETE",broad=True))
    case("BROAD_MKV_FAILED_PAUSE_KEEPS_RESUME_UNRUN",lambda:
         proper("MKV",lambda o:(motion(o),o("PAUSE","ASSERTION_NOT_MET"),o("RESUME","NOT_RUN")),
                "ASSERTION_NOT_MET","INCOMPLETE",broad=True))
    def interrupted_skip():
        with trial(C,"HLS") as (root,receipt,observe):
            observe("SKIP","NOT_RUN_TIME")
            receipt.finish("JOB_CANCELLED")
            body=receipt.export(root/"published","cancelled")
            return (body["final"]=="INCOMPLETE" and body["cause"]=="JOB_CANCELLED"
                    and body["tests"][ABI]["cases"]["MEDIA_HLS"]=="STARTED")
    case("INTERRUPTION_BETWEEN_SKIP_AND_TERMINAL_RETAINS_VALID_PARTIAL",interrupted_skip)
    def previously_supported():
        with trial(C,"DASH") as (_,rec,observe):
            observe("FOREGROUND","VERIFIED")
            body=deepcopy(rec.load())
            body["v"]=4
            obs=body["tests"][ABI]["observations"]
            obs["MEDIA_DASH_POSITION"]="POSITION_UNAVAILABLE"
            return C["check"](body) is body  # historical v4 reader behavior explicitly unchanged
    case("HISTORICAL_V4_DECODE_REMAINS_SCHEMA_COMPATIBLE",previously_supported)
    print(f"ANDROID11_TV_RECEIPT_CAUSAL_ORDER {sum(results)}/{len(results)}; PURE FIXTURES, NOT DEVICE EVIDENCE")
    return all(results)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[2])
    opts=p.parse_args()
    os.umask(0o077)
    C=runpy.run_path(str(opts.project/"scripts/media-source/tv-ci-receipt.py"))
    raise SystemExit(0 if check(C) else 1)
