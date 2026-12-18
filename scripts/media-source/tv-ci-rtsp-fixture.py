"""Standards-only synthetic H.264 playback fixture. No arbitrary targets, credentials or proxies."""
from base64 import b64encode
from contextlib import contextmanager
from dataclasses import dataclass, field
import re
import socketserver
import struct
import subprocess
import threading
import time

HOST = "127.0.0.1"
FPS = 12
FRAMES = 216
PATH = "/atlas-rtsp"
TRACK = "/trackID=0"
SSRC = 0x593FA001
METHODS = "OPTIONS, DESCRIBE, SETUP, PLAY, GET_PARAMETER, TEARDOWN"
FFMPEG = ["/usr/bin/ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}


def clip():
    return subprocess.run(FFMPEG + ["-f", "lavfi", "-i", "testsrc2=size=176x96:rate=12",
        "-frames:v", str(FRAMES), "-c:v", "libx264", "-threads", "1", "-profile:v", "baseline",
        "-x264-params", "aud=1:repeat-headers=1:keyint=12:min-keyint=12:scenecut=0",
        "-f", "h264", "pipe:1"], check=True, timeout=15, capture_output=True, env=ENV).stdout


def units(blob):
    items = re.split(b"\x00\x00(?:\x00)?\x01", blob)
    if items[0] or not all(items[1:]):
        raise ValueError("SYNTHETIC_ANNEXB")
    out = []
    for item in items[1:]:
        if item[0] & 31 == 9:
            out.append([])
        if not out:
            raise ValueError("SYNTHETIC_ACCESS_UNIT")
        out[-1].append(item)
    if len(out) != FRAMES or any(sum((i[0] & 31) in (1, 5) for i in group) != 1 for group in out):
        raise ValueError("SYNTHETIC_FRAME_COUNT")
    sps, pps = (next(i for i in out[0] if i[0] & 31 == t) for t in (7, 8))
    return out, sps, pps


def packetize(nal):
    if len(nal) <= 1100:
        return [nal]
    pieces = [nal[i:i+1098] for i in range(1, len(nal), 1098)]
    head = bytes([(nal[0] & 0xE0) | 28])
    return [head + bytes([(nal[0] & 31) | (0x80 if not i else 0) |
                          (0x40 if i == len(pieces) - 1 else 0)]) + body for i, body in enumerate(pieces)]


@dataclass
class Journal:
    lock: object = field(default_factory=threading.Lock)
    accepted_tcp: int = 0
    options_replied: int = 0
    describe_seen: int = 0
    described: int = 0
    setup: int = 0
    played: int = 0
    refused_udp: int = 0
    frames: int = 0
    closed: int = 0
    playback_closed: int = 0

    def bump(self, key):
        with self.lock:
            setattr(self, key, getattr(self, key) + 1)


class Client(socketserver.StreamRequestHandler):
    timeout = 22
    def handle(self):
        journal = self.server.journal
        journal.bump("accepted_tcp")
        origin = self.server.origin + PATH
        io = threading.Lock()
        finish = threading.Event()
        worker = None
        selected = None
        setup = False
        played = False

        def respond(seq, code="200 OK", fields=(), payload=b""):
            headers = [f"RTSP/1.0 {code}", f"CSeq: {seq}"] + list(fields)
            if payload:
                headers.append(f"Content-Length: {len(payload)}")
            with io:
                self.connection.sendall(("\r\n".join(headers) + "\r\n\r\n").encode("ascii") + payload)

        def stream():
            number = 1024
            started = time.monotonic()
            for n, group in enumerate(self.server.access):
                if finish.wait(max(0, started + n/FPS - time.monotonic())):
                    break
                payloads = [part for nal in group for part in packetize(nal)]
                try:
                    for i, body in enumerate(payloads):
                        packet = struct.pack("!BBHII", 0x80, 96 | (0x80 if i == len(payloads)-1 else 0),
                                             number, 90000 + n * (90000//FPS), SSRC) + body
                        number = (number + 1) & 65535
                        with io:
                            self.connection.sendall(struct.pack("!BBH",36,selected,len(packet))+packet)
                    journal.bump("frames")
                except OSError:
                    return

        try:
            for _ in range(32):
                raw = self.rfile.read(1)
                if not raw:
                    return
                if raw == b"$":
                    header = self.rfile.read(3)
                    if len(header) != 3 or (length := int.from_bytes(header[1:], "big")) > 1400:
                        return
                    if len(self.rfile.read(length)) != length:
                        return
                    continue
                line = (raw + self.rfile.readline(511)).decode("ascii").strip().split(" ")
                if len(line) != 3 or line[2] != "RTSP/1.0":
                    return
                method, uri, _ = line
                headers = {}
                for _ in range(20):
                    token = self.rfile.readline(1024).decode("ascii").strip()
                    if not token:
                        break
                    key, value = token.split(":", 1)
                    headers[key.lower()] = value.strip()
                seq = headers.get("cseq", "")
                if not re.fullmatch(r"[0-9]{1,8}", seq) or headers.get("content-length", "0") != "0":
                    return
                if method == "DESCRIBE":
                    journal.bump("describe_seen")
                if method == "OPTIONS":
                    respond(seq, fields=("Public: " + METHODS,))
                    journal.bump("options_replied")
                elif method == "DESCRIBE" and uri.rstrip("/") == origin:
                    sps, pps = self.server.parameter_sets
                    parameters = b",".join(map(b64encode, (sps, pps))).decode("ascii")
                    sdp = ("v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=Atlas RTSP Fixture\r\n"
                           "c=IN IP4 127.0.0.1\r\nt=0 0\r\na=control:*\r\n"
                           "a=range:npt=0.000-18.000\r\nm=video 0 RTP/AVP 96\r\n"
                           "a=rtpmap:96 H264/90000\r\n"
                           f"a=fmtp:96 packetization-mode=1;profile-level-id={sps[1:4].hex()};sprop-parameter-sets={parameters}\r\n"
                           "a=control:trackID=0\r\n").encode("ascii")
                    respond(seq, fields=("Content-Type: application/sdp", "Content-Base: " + origin + "/"), payload=sdp)
                    journal.bump("described")
                elif method == "SETUP" and uri == origin + TRACK and not setup:
                    proposed = headers.get("transport", "")
                    tcp = re.fullmatch(r"RTP/AVP/TCP;unicast;interleaved=([0-9]{1,2})-([0-9]{1,2})", proposed, re.I)
                    datagrams = re.fullmatch(r"RTP/AVP(?:/UDP)?;unicast;client_port=([0-9]{4,5})-([0-9]{4,5})", proposed, re.I)
                    if tcp and int(tcp[2])==int(tcp[1])+1:
                        selected=int(tcp[1])
                        accepted=f"RTP/AVP/TCP;unicast;interleaved={selected}-{selected+1}"
                    else:
                        if datagrams:journal.bump("refused_udp")
                        respond(seq,"461 Unsupported Transport")
                        continue
                    setup = True
                    journal.bump("setup")
                    respond(seq, fields=("Session: 593001;timeout=15", "Transport: " + accepted))
                elif method == "PLAY" and uri.rstrip("/") == origin and setup and not played and headers.get("session") == "593001":
                    played = True
                    journal.bump("played")
                    respond(seq, fields=("Session: 593001", "Range: npt=0.000-18.000",
                                        "RTP-Info: url=" + origin + TRACK + ";seq=1024;rtptime=90000"))
                    worker = threading.Thread(target=stream, daemon=True)
                    worker.start()
                elif method == "GET_PARAMETER" and setup and headers.get("session") == "593001":
                    respond(seq, fields=("Session: 593001",))
                elif method == "TEARDOWN" and setup and headers.get("session") == "593001":
                    respond(seq, fields=("Session: 593001",))
                    return
                else:
                    respond(seq, "404 Not Found")
        except (OSError, ValueError):
            pass
        finally:
            finish.set()
            if worker is not None:
                worker.join(1)
            with journal.lock:
                journal.closed += 1
                if played:
                    journal.playback_closed += 1


@contextmanager
def serve(blob, transports):
    if transports != ("tcp",):
        raise ValueError("FIXTURE_TRANSPORT_SCOPE")
    access, sps, pps = units(blob)
    with socketserver.TCPServer((HOST, 0), Client) as server:
        server.origin = f"rtsp://{HOST}:{server.server_address[1]}"
        server.access, server.parameter_sets = access, (sps, pps)
        server.journal = Journal()
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
        thread.start()
        try:
            yield server.origin, server.journal
        finally:
            server.shutdown()
            thread.join(2)
