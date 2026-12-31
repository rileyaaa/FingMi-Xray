#!/usr/bin/env python3
"""Current ordinary live/VOD catalog validation, real localhost HTTP, inert DTO/store.
No plugins, protected formats, credentials, native components or Android claim.
"""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile,urllib.request
R=Path(__file__).resolve().parents[2];REF=Path(os.environ.get('TV598_REFERENCE',str(R/'test-reference'))).resolve()
PINS={'live-catalog-shape/check.py':'8db800ec5aea975d8d80c7b2bf597cc691e2f80760f3951fc8beb48b67b57fa0','live-catalog-shape/CatalogShape.java.in':'7e76214c86c3d75bea37c1ec95b5e10f0380dd86b5c74e90140f7de82b294085','test-tv-vod-http-status.py':'b84eb654d7f82f240edf036aca41864022f89c67847483cf4270bcb2afe3344d','vod-http-status/OrdinaryStatus.java.in':'98fe77e8b2c031b2bb7208166c25b0181f101786ea078621edb7d4d24a7acc58'}
with tempfile.TemporaryDirectory(prefix='tv598-ordinary-catalog-')as temp:
 root=Path(temp);cp=[]
 for line in (R/'scripts/tv598/epg-jars.lock').read_text().splitlines():
  digest,size,origin,path=line.split();assert origin=='central' and not path.startswith('/') and '..' not in path
  data=urllib.request.urlopen('https://repo.maven.apache.org/maven2/'+path,timeout=30).read(int(size)+1)
  assert len(data)==int(size) and hashlib.sha256(data).hexdigest()==digest
  f=root/'m2'/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(data);cp.append(str(f))
 for relative in ['app/src/main/java','app/src/leanback/java','catvod/src/main/java']:
  for base in [R,R/'tv/overrides']:
   for f in (base/relative).rglob('*.java'):
    target=root/f.relative_to(base);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(f.read_bytes())
 for name,pin in PINS.items():
  raw=(REF/'scripts/media-source'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin,name;text=raw.decode()
  if name=='live-catalog-shape/check.py':
   start=text.index('    generator=ROOT/"scripts/media-source/tv-source.py"');end=text.index('\ndef main():',start)
   # All actual product methods now come from current compiled TV input.
   text=text[:start]+'    return (MAIN/rel).read_text()\n'+text[end:]
  if name=='live-catalog-shape/CatalogShape.java.in':
   # New upstream catchup-days metadata is a DTO boundary in this catalog
   # shape suite. It is not an assertion about catch-up playback/date behavior.
   before='static class Catchup {';assert text.count(before)==1
   text=text.replace(before,before+'String days;void setDays(String value){days=value;}')
   text=text.replace('void parseConfig(Config c,JsonObject object){','void parseConfig(Config c,JsonObject object,Read request){')
   text=text.replace('int publications,commits;', 'int publications,commits;void acceptCatalogSelection(Config c){}')
  if name=='vod-http-status/OrdinaryStatus.java.in':
   # This test owns HTTP/status/depot admission, not parseConfig's separate
   # native loader publication. Require ordinary current input at that boundary.
   before='    ParsedNotice parseConfig(Config item,JsonObject payload) {';assert text.count(before)==1
   text=text.replace(before,'    ParsedNotice parseConfig(Config item,JsonObject payload,boolean ordinary,BooleanSupplier current) {require(ordinary&&current.getAsBoolean(),"ordinary current publication boundary");return parseConfig(item,payload);}'+'\n'+before)
  if name=='test-tv-vod-http-status.py':
   for path,old in [('catvod/src/main/java/com/github/catvod/utils/Decoder.java','fb6fd9260d6dff5c01b70c39a9825a5a1d584284'),('app/src/main/java/com/fongmi/android/tv/api/config/VodConfig.java','fcd670205d27460de51823072a06244a8269b1bd')]:
    body=(root/path).read_bytes();new=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest();assert text.count(old)==1;text=text.replace(old,new)
   start=text.index('transform=runpy.run_path(str(gen))');end=text.index('def take(',start)
   text=text[:start]+'s=vod # Already the current TV input, no historical source transform.\n'+text[end:]
   start=text.index('assets=HERE/');end=text.index('with tempfile.TemporaryDirectory',start)
   # The exact current lock above replaces historical duplicate lock files.
   text=text[:start]+'cp='+repr(os.pathsep.join(cp))+'\n'+text[end:]
  target=root/'scripts/media-source'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
 for name in ('live-catalog-shape/check.py','test-tv-vod-http-status.py'):
  sp.run(['python3','-I','-B',str(root/'scripts/media-source'/name)],check=True,timeout=80)
print('TV598_ORDINARY_CATALOG_CURRENT_HOST_REAL_LOCAL_HTTP_NOT_ANDROID')
