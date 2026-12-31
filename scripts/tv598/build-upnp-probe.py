#!/usr/bin/env python3
"""Build a test-only socket client, no APK modification or private Android APIs."""
import hashlib,json,os,re,subprocess as sp,sys
from pathlib import Path
sdk=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(exist_ok=False)
src=Path(__file__).with_name('Tv598UpnpProbe.java');classes=out/'classes';classes.mkdir();dex=out/'dex';dex.mkdir()
builds=sorted((sdk/'build-tools').iterdir(),key=lambda p:tuple(int(v) for v in re.findall(r'\d+',p.name)))
platforms=sorted((p for p in (sdk/'platforms').glob('android-*') if re.fullmatch(r'android-[0-9]+',p.name)),key=lambda p:int(p.name.split('-')[-1]));assert builds and platforms and int(platforms[-1].name.split('-')[-1])>=30
java=Path(os.environ['JAVA_HOME'])/'bin'
sp.run([str(java/'javac'),'--release','8','-d',str(classes),str(src)],check=True)
sp.run([str(builds[-1]/'d8'),'--min-api','30','--lib',str(platforms[-1]/'android.jar'),'--output',str(dex),*[str(p) for p in classes.glob('*.class')]],check=True)
assert (dex/'classes.dex').is_file()
(out/'INPUT.json').write_text(json.dumps({'purpose':'Disposable emulator-owned network client; ordinary SSDP/HTTP SOAP only, never product internals','java_source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'dex_sha256':hashlib.sha256((dex/'classes.dex').read_bytes()).hexdigest(),'build_tools':builds[-1].name},indent=2)+'\n')
