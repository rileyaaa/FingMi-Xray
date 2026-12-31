"""Build/read the synthetic media fixture set, bound to a single Actions run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess as sp
from xml.etree import ElementTree as ET

CI = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-receipt.py")))
require = CI["require"]
HLS = {f"s{i:02}.ts" for i in range(8)} | {"index.m3u8"}
DASH = {"i0.m4s","i1.m4s","manifest.mpd"} | {f"m{j}-{i:02d}.m4s" for j in range(2) for i in range(1,9)}
MKV = {"tracks.mkv"}
SOURCES = {"HLS":HLS,"DASH":DASH,"MKV":MKV}
FILES = HLS | DASH | MKV
META = "inputs.json"
TOTAL = 8 * 1024 * 1024

def digest(data):
    return hashlib.sha256(data).hexdigest()

def references(files, *, hls_only=False, mkv_only=False):
    require(not (hls_only and mkv_only), "MEDIA_FILE_SET")
    if mkv_only:
        require(set(files) == MKV and files["tracks.mkv"].startswith(bytes.fromhex("1a45dfa3")), "MEDIA_MKV_SCOPE")
        return
    hls=files["index.m3u8"].decode("ascii")
    require([x for x in hls.splitlines() if x and not x.startswith("#")] ==
            [f"s{i:02}.ts" for i in range(8)] and
            not re.search(r"URI=|https?:|file:|\.\./",hls,re.I), "MEDIA_LOCAL_REFERENCES")
    if hls_only:
        return
    dash=files["manifest.mpd"].decode("ascii")
    require(not re.search(r"<!",dash), "MEDIA_LOCAL_REFERENCES")
    xml=ET.fromstring(dash)
    require(xml.get("type")=="static","DASH_NOT_STATIC")
    ns="{urn:mpeg:dash:schema:mpd:2011}"
    allowed={ns+x for x in ("MPD","ProgramInformation","ServiceDescription","Period","AdaptationSet",
                             "Representation","AudioChannelConfiguration","SegmentTemplate","SegmentTimeline","S")}
    require(all(x.tag in allowed and not any(k.endswith("}href") for k in x.attrib) for x in xml.iter()),
            "DASH_LOCAL_ELEMENTS")
    templates=xml.findall(".//"+ns+"SegmentTemplate")
    require(len(templates)==2 and all(x.get("initialization")=="i$RepresentationID$.m4s" and
        x.get("media")=="m$RepresentationID$-$Number%02d$.m4s" for x in templates),"DASH_LOCAL_TEMPLATES")


def load_assets(folder, who, *, hls_only=False, mkv_only=False):
    require(not (hls_only and mkv_only), "MEDIA_FILE_SET")
    expected = MKV if mkv_only else HLS if hls_only else FILES
    CI["exact_dir"](folder)
    require({x.name for x in folder.iterdir()}==expected|{META},"MEDIA_FILE_SET")
    raw=CI["read_fixed"](folder/META,8192)
    doc=json.loads(raw.decode("ascii"),object_pairs_hook=CI["unique"])
    require(type(doc) is dict and set(doc)=={"identity","files"} and doc["identity"]==who and
            type(doc["files"]) is dict and set(doc["files"])==expected,"MEDIA_IDENTITY")
    files={}; total=0
    for n in sorted(expected):
        pin=doc["files"][n]
        cap=5*1024*1024 if n=="tracks.mkv" else 1024*1024
        require(type(pin) is list and len(pin)==2 and type(pin[0]) is int and 0<pin[0]<=cap and
                isinstance(pin[1],str) and re.fullmatch("[a-f0-9]{64}",pin[1]),"MEDIA_PIN_SHAPE")
        body=CI["read_fixed"](folder/n,pin[0])
        require(len(body)==pin[0] and digest(body)==pin[1],"MEDIA_PIN_MISMATCH")
        files[n]=body;total+=len(body)
    require(total<=TOTAL,"MEDIA_TOTAL")
    references(files, hls_only=hls_only, mkv_only=mkv_only)
    return {kind:{"/"+n:files[n] for n in names} for kind,names in SOURCES.items() if names <= expected}

def build(folder, who, *, hls_only=False):
    expected = HLS if hls_only else FILES
    os.umask(0o077)
    if hls_only:
        runpy.run_path(str(Path(__file__).resolve().parent/"hls-picture/make-hls.py"))["compile_fixture"](folder)
    else:
        folder.mkdir(mode=0o700)
    def run(args):
        sp.run(["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-f","lavfi","-i","testsrc2=s=320x180:r=12",
                "-f","lavfi","-i","sine=frequency=431:sample_rate=44100",*args],
               cwd=folder,check=True,timeout=60)
    common=["-map","0:v","-map","1:a","-c:v","libx264","-preset","veryfast","-threads","2",
            "-g","36","-keyint_min","36","-sc_threshold","0","-c:a","aac","-b:a","64k","-map_metadata","-1"]
    if not hls_only:
        run([*common,"-t","22","-f","hls","-hls_time","3","-hls_playlist_type","vod",
             "-hls_segment_filename","s%02d.ts","index.m3u8"])
        run([*common,"-t","22","-f","dash","-seg_duration","3","-init_seg_name","i$RepresentationID$.m4s",
             "-media_seg_name","m$RepresentationID$-$Number%02d$.m4s","manifest.mpd"])
        cue=folder/"cue.srt"
        cue.write_text("1\n00:00:00,500 --> 00:01:05,000\nAtlas593\n",encoding="ascii")
        try:
            run(["-f","lavfi","-i","sine=frequency=719:sample_rate=44100","-i","cue.srt",*common,
                 "-map","2:a","-map","3:s","-c:s","srt","-metadata:s:a:0","language=eng",
                 "-metadata:s:a:1","language=fra","-metadata:s:s:0","language=eng",
                 "-disposition:a:0","default","-disposition:a:1","0","-disposition:s:0","0",
                 "-t","66","tracks.mkv"])
        finally:
            cue.unlink()
    require({x.name for x in folder.iterdir()}==expected,"MEDIA_FILE_SET")
    raw={n:CI["read_fixed"](folder/n,5*1024*1024 if n=="tracks.mkv" else 1024*1024) for n in expected}
    references(raw, hls_only=hls_only)
    doc=dict(identity=who,files={n:[len(v),digest(v)] for n,v in raw.items()})
    (folder/META).write_bytes(CI["canonical"](doc))
    load_assets(folder,who,hls_only=hls_only)
    print("TV_SYNTHETIC_MEDIA_PINNED",len(raw),sum(map(len,raw.values())),digest((folder/META).read_bytes()))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--hls-only", action="store_true")
    mode.add_argument("--checkout-fixtures", action="store_true")
    mode.add_argument("--checkout-mkv-only", action="store_true")
    args=parser.parse_args()
    tmp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    require(args.output==tmp/"tv-synth-media","MEDIA_BUILD_PATH")
    who = CI["identity"](os.environ)
    if args.checkout_fixtures or args.checkout_mkv_only:
        expected = "synthetic-mkv" if args.checkout_mkv_only else "synthetic-media"
        require(runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-lane.py")))["select_mode"](
                Path(__file__).resolve().parents[2]) == expected, "TV_TEST_MODE_REQUIRED")
        runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-pinned-media.py")))["stage_assets"](
            args.output, who, mkv_only=args.checkout_mkv_only)
    else:
        build(args.output, who, hls_only=args.hls_only)
