#!/usr/bin/env python3
"""Current QR transfer with real NanoHTTPD messages and fake sockets, no handset."""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile,urllib.request

ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
URL='https://repo.maven.apache.org/maven2/org/nanohttpd/nanohttpd/2.3.1/nanohttpd-2.3.1.jar'
raw=urllib.request.urlopen(URL,timeout=30).read(51212)
assert len(raw)==51211 and hashlib.sha256(raw).hexdigest()=='de864c47818157141a24c9acb36df0c47d7bf15b7ff48c90610f3eb4e5df0e58'
source=ROOT/'tv/overrides'
files=sorted((source/'tv-extension/src/main/java/com/fingmi593/policy').glob('*.java'))
files+=[source/'app/src/leanback/java/com/fongmi/android/tv/ui/dialog'/f'{n}.java' for n in ['PhonePage','PhoneTransfer']]
files+=[REF/'scripts/settings-trust-save-check/PhoneTransferWitness.java']
with tempfile.TemporaryDirectory(prefix='tv598-phone-') as name:
    root=Path(name);jar=root/'nanohttpd.jar';jar.write_bytes(raw);out=root/'classes';out.mkdir()
    sp.run(['javac','--release','17','-encoding','UTF-8','-proc:none','-cp',str(jar),'-d',str(out),*map(str,files)],check=True,timeout=40)
    sp.run(['java','-cp',str(out)+os.pathsep+str(jar),'com.fongmi.android.tv.ui.dialog.PhoneTransferWitness'],check=True,timeout=60)
