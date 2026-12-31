#!/usr/bin/env python3
"""Current replay parser, URL resolver and template class with inert providers.

The optional real HTTP request is restricted by the pinned fixture to its own
127.0.0.1 server. No remote stream or actual Android player is involved.
"""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
raw=(REF/'scripts/live-catalog-ownership-check/check-catchup-template.py').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='6228502332a65f55f0c2cfae8191454158d77abf53d18ac98fb51e4efdcc671f'
s=raw.decode()
def replace(before,after):
 global s
 assert s.count(before)==1,before;s=s.replace(before,after)
# Extend only unexercised RTSP facade and Android log shim for newer APIs.
replace('    static final class Source {','    static final class RtspMediaSource {static String formatClockRange(long a,long b){throw new AssertionError("RTSP outside this HTTP fixture");}}\n    static final class Source {')
replace('        void setTimeshift(Object ignored)', '        void setRtspRange(String value){throw new AssertionError("RTSP outside this HTTP fixture");}\n        void setTimeshift(Object ignored)')
replace('        String getRealUrl(){return url;}', '        Object getHeldRemoteStrm(){return null;} void setHeldCatchup(Object ignored){throw new AssertionError("protected pointer outside ordinary fixture");}\n        String getRealUrl(){return url;}')
replace('        stubs = {', '        stubs = {\n            "com/fingmi593/tv/ProtectedCatchup": "public class ProtectedCatchup {public static Object capture(Object a,Object b){throw new AssertionError();}}",')
replace('        stubs = {','        stubs = {\n            "android/util/Log": "public class Log {public static int w(String tag,String message){return 0;}}",')
with tempfile.TemporaryDirectory(prefix='tv598-catchup-') as folder:
 stage=Path(folder)
 for name in ('api/parser/LiveParser','api/LiveApi','bean/Catchup','bean/EpgData','utils/Formatters'):
  relative='app/src/main/java/com/fongmi/android/tv/'+name+'.java';source=ROOT/'tv/overrides'/relative
  if not source.exists():source=ROOT/relative
  target=stage/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
 runner=stage/'check.py';runner.write_text(s)
 sp.run(['python3','-I','-B',str(runner),'--root',str(stage),'--loopback'],check=True,timeout=90)
print('TV598_CURRENT_CATCHUP_TEMPLATE_PARSER_RESOLVER_HOST_ONLY')
