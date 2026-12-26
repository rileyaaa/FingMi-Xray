"""Run only on loopback. Verify the TV transport against a fixed RTSP fixture, never a forwarding proxy."""
from pathlib import Path
import runpy,socketserver,subprocess,tempfile,threading

base=Path(__file__).resolve().parent
fixture=runpy.run_path(str(base/"tv-ci-rtsp-fixture.py"))
tv=base.parents[1]/"app/src/leanback/java/com/fingmi593/tv"

class LocalStream(fixture["Client"]):
    def handle(self):
        expected=(b"CONNECT media.invalid:8554 HTTP/1.1\r\nHost: media.invalid:8554\r\n"
                  b"Proxy-Authorization: Basic dHY6dHY=\r\n\r\n")
        if self.rfile.read(len(expected))!=expected:return
        self.connection.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        super().handle()

def frames(body):
    result=subprocess.run(fixture["FFMPEG"]+["-f","h264","-i","pipe:0","-map","0:v:0","-an",
        "-frames:v","24","-f","framemd5","pipe:1"],input=body,check=True,capture_output=True,timeout=12,env=fixture["ENV"])
    return tuple(line.split(b",")[-1] for line in result.stdout.splitlines() if not line.startswith(b"#"))

with tempfile.TemporaryDirectory() as dest:
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
        "-Xlint:-options","-d",dest,tv/"TvRtspLease.java",base/"TvRtspStreamCheck.java"],check=True,timeout=30)
    raw=fixture["clip"]()
    reference=frames(raw)
    assert len(set(reference))==len(reference)==24
    for scheme in ("rtsp","rtspt"):
        with socketserver.TCPServer(("127.0.0.1",0),LocalStream) as server:
            server.origin="rtsp://media.invalid:8554"
            server.access,sps,pps=fixture["units"](raw)
            server.parameter_sets=(sps,pps)
            j=server.journal=fixture["Journal"]()
            thread=threading.Thread(target=server.handle_request,daemon=True)
            server.timeout=5
            thread.start()
            capture=subprocess.run(["java","-cp",dest,"com.fingmi593.tv.TvRtspStreamCheck",
                                    str(server.server_address[1]),scheme],stdout=subprocess.PIPE,timeout=15,check=True)
            thread.join(4)
            assert not thread.is_alive() and (j.setup,j.played,j.playback_closed,j.refused_udp)==(1,1,1,0)
            assert frames(capture.stdout)==reference
            print(scheme,"TV_LEASE_DECODED 24/24 closed during stream; loopback, no Android or Xray")
