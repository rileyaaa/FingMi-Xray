from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import runpy
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

here=Path(__file__).resolve().parent
S=runpy.run_path(str(here/"tv-ci-subtitle-sidecar.py"))
BASE=here
V=runpy.run_path(str(BASE/"tv-ci-vod.py"))
OLD=here/"fixtures/synthetic-cue-v2.mkv"
MP=((here/"fixtures/synthetic-sidecar-intro.mp4").read_bytes(),(here/"fixtures/synthetic-sidecar-neutral.mp4").read_bytes())
MEDIA,SRT=S["MEDIA"],S["SRT"]
OPENER=build_opener(ProxyHandler({}))


@contextmanager
def wire():
    handler,bind=S["owned_handler"](V)
    gate=S["EpisodeGate"]()
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
        origin=f"http://127.0.0.1:{server.server_port}"
        catalog=S["Fixture"](V,origin,*MP,OLD.read_bytes())
        bind(server,catalog,gate)
        worker=Thread(target=server.serve_forever,args=(.02,),daemon=True)
        worker.start()
        try:
            yield catalog,gate
        finally:
            server.shutdown()
            worker.join(1)
            if worker.is_alive():
                raise RuntimeError("LOCAL_HTTP_NOT_CLOSED")


def address(catalog,n):
    return catalog.origin+catalog.api+"?"+urlencode({"play":catalog.origin+MEDIA[n-1],"flag":"AtlasFixture"})


def request(url,*,method="GET",range_=None):
    with OPENER.open(Request(url,method=method,headers={} if range_ is None else {"Range":range_}),timeout=2) as r:
        return r.status,r.headers["Content-Type"],r.read()


def eventually(predicate):
    end=time.monotonic()+.6
    while time.monotonic()<end:
        if predicate():return True
        time.sleep(.02)
    return False


class Proof(unittest.TestCase):
    def test_genuine_type4_loopback_wiring(self):
        with wire() as (catalog,gate):
            config=json.loads(request(catalog.origin+catalog.config)[2])
            self.assertEqual(config["sites"][0]["type"],4)
            for params,key in (({"filter":"true"},"class"),
                               ({"ac":"detail","t":"1","pg":"1","ext":"e30="},"class"),
                               ({"ac":"detail","ids":"atlas-series"},"list")):
                self.assertIn(key,json.loads(request(catalog.origin+catalog.api+"?"+urlencode(params))[2]))
            detail=json.loads(request(catalog.origin+catalog.api+"?ac=detail&ids=atlas-series")[2])["list"][0]
            self.assertEqual(detail["vod_play_url"].split("#"),[t+"$"+catalog.origin+p for t,p in zip(S["TITLE"],(*MEDIA,S["UNOPENED"]))])
            for n in range(1,3):
                response=json.loads(request(address(catalog,n))[2])
                self.assertEqual(response["url"],catalog.origin+MEDIA[n-1])
                self.assertEqual(len(response["subs"]),1)
                s=response["subs"][0]
                self.assertEqual(s["url"],catalog.origin+SRT[n-1])
                self.assertEqual(s["format"],S["MIME"])
                self.assertEqual(request(s["url"]),(200,S["MIME"],S["cue"](n-1)))
                self.assertEqual(request(response["url"]),(200,"video/mp4",MP[n-1]))
                if n==1:
                    self.assertTrue(eventually(gate.warm_first))
                    self.assertTrue(gate.arm(True,True,preload_off=True))
                    self.assertTrue(gate.key_ack(True))
            self.assertTrue(eventually(gate.delivered_second))
            self.assertTrue(gate.final(title_advance=True,lead=True,active=True,tail=True,normal_release=True))
            for key in ("title_advance","lead","active","tail","normal_release"):
                params=dict(title_advance=True,lead=True,active=True,tail=True,normal_release=True)
                params[key]=False
                self.assertFalse(gate.final(**params))

    def test_head_partial_other_media_and_bad_order_are_not_complete(self):
        with wire() as (catalog,gate):
            request(address(catalog,1))
            request(catalog.origin+SRT[0],method="HEAD")
            request(catalog.origin+MEDIA[0],range_="bytes=0-250")
            self.assertFalse(gate.arm(True,True,preload_off=True))
            request(catalog.origin+SRT[0])
            request(catalog.origin+MEDIA[0])
            self.assertTrue(eventually(gate.warm_first))
            self.assertTrue(gate.arm(True,True,preload_off=True))
            self.assertTrue(gate.key_ack(True))
            request(catalog.origin+SRT[1])
            request(address(catalog,2))
            request(catalog.origin+MEDIA[1])
            self.assertFalse(gate.final(title_advance=True,lead=True,active=True,tail=True,normal_release=True))
        with wire() as (catalog,gate):
            request(address(catalog,1))
            request(catalog.origin+SRT[0])
            request(catalog.origin+MEDIA[0])
            request(address(catalog,2),method="HEAD")
            self.assertTrue(eventually(gate.warm_first))
            self.assertTrue(gate.arm(True,True,preload_off=True))
            for p in (catalog.api+"?play=episode&flag=other",MEDIA[1]+"?quality=unavailable", "/unrelated-media"):
                with self.assertRaises(HTTPError) as error:
                    request(catalog.origin+p)
                self.assertEqual(error.exception.code,404)
            request(address(catalog,2))
            request(catalog.origin+SRT[1],range_="bytes=0-")
            request(catalog.origin+MEDIA[1],range_="bytes=0-250")
            self.assertFalse(gate.final(title_advance=True,lead=True,active=True,tail=True,normal_release=True))
            self.assertTrue(gate.key_ack(True))
            request(catalog.origin+MEDIA[1],range_="bytes=252-")
            self.assertFalse(gate.delivered_second())  # one byte remains unacknowledged
            request(catalog.origin+MEDIA[1],range_="bytes=250-252")
            self.assertTrue(eventually(gate.delivered_second))
            self.assertTrue(gate.final(title_advance=True,lead=True,active=True,tail=True,normal_release=True))

    def test_attestation_and_early_or_late_media_fail_closed(self):
        self.assertEqual(S["attest_video"](MP[1],1),MP[1])
        b=MP[1]
        for bad in (b[:-1],b[:-1]+bytes((b[-1]^1,)),MP[0],b"not mp4"):
            with self.assertRaises(ValueError):
                S["attest_video"](bad,1)
        for accidental in ("play2",MEDIA[1],SRT[1]):
            gate=S["EpisodeGate"]()
            def do(k):
                gate.completed(gate.started(k),full=True)
            for k in ("play1",MEDIA[0],SRT[0],accidental):do(k)
            self.assertFalse(gate.arm(True,True,preload_off=True))
        gate=S["EpisodeGate"]()
        for k in ("play1",MEDIA[0],SRT[0]):
            gate.completed(gate.started(k),full=True)
        old=gate.started(SRT[0])
        self.assertTrue(eventually(gate.warm_first))
        self.assertFalse(gate.arm(True,True,preload_off=False))
        self.assertTrue(gate.arm(True,True,preload_off=True))
        self.assertTrue(gate.key_ack(True))
        gate.completed(old,full=True)
        for k in ("play2",MEDIA[1],SRT[1]):
            gate.completed(gate.started(k),full=True)
        self.assertFalse(gate.final(title_advance=True,lead=True,active=True,tail=True,normal_release=True))


class Raster(unittest.TestCase):
    def test_ffmpeg_real_external_file(self):
        with TemporaryDirectory(prefix="tv593-sidecar-pixels-") as path:
            work=Path(path)
            (work/"subtitle-neutral.mp4").write_bytes(MP[1])
            src=here/"media-proof-helper"
            (work/"TestHostCue.java").write_bytes((src/"TestHostSidecarCue.fixture").read_bytes())
            subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d","classes",
                            str(src/"CuePixels.java"),"TestHostCue.java"],
                           cwd=work,check=True,timeout=20)
            raw=subprocess.check_output(["ffprobe","-v","error","-show_entries","stream=codec_type,codec_name","-of","json","subtitle-neutral.mp4"],cwd=work,timeout=8)
            self.assertEqual(json.loads(raw)["streams"],[{"codec_name":"h264","codec_type":"video"}])
            for n in (0,1):
                (work/("caption"+str(n+1)+".srt")).write_bytes(S["cue"](n))
            samples=(("caption2.srt",20,"EMPTY"),("caption2.srt",54,"OVERLAY"),
                     ("caption2.srt",76,"EMPTY"),("caption1.srt",54,"EMPTY"),
                     ("caption1.srt",20,"OVERLAY"),
                     (None,54,"EMPTY"))
            for path,position,expect in samples:
                argv=["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-filter_threads","1",
                      "-threads","1","-i","subtitle-neutral.mp4"]
                if path is not None:
                    argv+=["-vf","scale=640:360,subtitles="+path+
                           ":force_style='FontName=DejaVu Sans,FontSize=24,Alignment=2,MarginV=14,Outline=1,Shadow=0'"]
                else:
                    argv+=["-vf","scale=640:360"]
                raw=subprocess.check_output(argv+["-ss",str(position),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],cwd=work,timeout=12)
                self.assertEqual(len(raw),640*360*3)
                result=subprocess.check_output(["java","-cp","classes","org.fingmi593.wholeproof.TestHostCue"],input=raw,cwd=work,timeout=5)
                self.assertEqual(result.decode().strip(),expect)


if __name__=="__main__":
    wire_only=sys.argv[1:]==["--wire-only"]
    if wire_only:sys.argv[:]=[sys.argv[0],"Proof"]
    unittest.main(verbosity=2)
