"""Create media and a throwaway server certificate only in an empty private folder."""
import hashlib
from pathlib import Path
import subprocess as sp

def cmd(*a):
    p=sp.run(a,check=False,stdout=sp.PIPE,stderr=sp.PIPE,stdin=sp.DEVNULL,timeout=12,
             env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
    if p.returncode!=0:raise ValueError("N02_LOCAL_GENERATION")
def create(folder):
    d=Path(folder)
    need=d.is_dir() and not d.is_symlink() and d.resolve()==d.absolute() and (d.stat().st_mode&0o077)==0
    if not need or any(d.iterdir()):raise ValueError("N02_PRIVATE_FIXTURE_FOLDER")
    cert=d/"server.pem"; key=d/"server.key"; media=d/"atlas-synthetic.mp4"
    cmd("/usr/bin/openssl","req","-new","-newkey","rsa:2048","-x509","-nodes","-days","1",
        "-subj","/CN=Atlas synthetic TV TLS fixture",
        "-addext","basicConstraints=critical,CA:FALSE",
        "-addext","extendedKeyUsage=serverAuth","-addext","subjectAltName=IP:127.0.0.1",
        "-keyout",str(key),"-out",str(cert))
    if (key.stat().st_mode & 0o077)!=0:raise ValueError("N02_LOCAL_KEY_SCOPE")
    cmd("/usr/bin/ffmpeg","-nostdin","-v","error","-n","-f","lavfi","-i",
        "color=c=navy:s=160x88:r=8:d=3","-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-movflags","+faststart",str(media))
    data=media.read_bytes()
    if not 300<=len(data)<=1_048_576 or data[4:8]!=b"ftyp":raise ValueError("N02_SYNTHETIC_MEDIA_SHAPE")
    return cert,key,data,hashlib.sha256(data).hexdigest()
