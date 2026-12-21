"""Create media and a throwaway server certificate only in an empty private folder."""
import hashlib
import os
import stat
from pathlib import Path
import subprocess as sp

OPENSSL="/usr/bin/openssl"
ASSET=Path(__file__).resolve().parent.parent/"a07-local/local-a07-test.mp4"
SIZE=11949
PIN="31efd920ec8163b3f23b1c63235ba4bb031d5ff68fcfcb09716f2a3afa84bb13"

def media(path=ASSET):
    p=Path(path)
    if p.absolute()!=p.resolve() or p.is_symlink():
        raise ValueError("N02_SEALED_CLIP_SCOPE")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_size!=SIZE:
            raise ValueError("N02_SEALED_CLIP_SIZE")
        with os.fdopen(fd,"rb",closefd=False) as f:
            data=f.read(SIZE+1)
    finally:
        os.close(fd)
    if len(data)!=SIZE or data[4:8]!=b"ftyp" or hashlib.sha256(data).hexdigest()!=PIN:
        raise ValueError("N02_SEALED_CLIP_DIGEST")
    return data

def cmd(*a):
    p=sp.run(a,check=False,stdout=sp.PIPE,stderr=sp.PIPE,stdin=sp.DEVNULL,timeout=12,
             env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
    if p.returncode!=0:raise ValueError("N02_LOCAL_GENERATION")
def create(folder):
    d=Path(folder)
    need=d.is_dir() and not d.is_symlink() and d.resolve()==d.absolute() and (d.stat().st_mode&0o077)==0
    if not need or any(d.iterdir()):raise ValueError("N02_PRIVATE_FIXTURE_FOLDER")
    data=media()
    cert=d/"server.pem"; key=d/"server.key"
    cmd(OPENSSL,"req","-new","-newkey","rsa:2048","-x509","-nodes","-days","1",
        "-subj","/CN=Atlas synthetic TV TLS fixture",
        "-addext","basicConstraints=critical,CA:FALSE",
        "-addext","extendedKeyUsage=serverAuth","-addext","subjectAltName=IP:127.0.0.1",
        "-keyout",str(key),"-out",str(cert))
    if (key.stat().st_mode & 0o077)!=0:raise ValueError("N02_LOCAL_KEY_SCOPE")
    return cert,key,data,PIN
