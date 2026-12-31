#!/usr/bin/env python3
"""Test only bounded CLI agreement matching, without network or SDK actions."""
from pathlib import Path
import runpy,hashlib
from xml.sax.saxutils import escape

driver=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')))
match=driver['formatted_dbt_prompt']
published='A synthetic agreement.\n2019-01-16, exact clause.'
prompt='License android-sdk-arm-dbt-license:\n----------\nA synthetic\n  agreement. 2019-01-16, exact clause.\n----------\nAccept? (y/N):'
assert match(prompt,published)
for wrong in [prompt.replace('exact','different'),prompt.replace('2019','2020'),
              prompt.replace('sdk-arm-dbt','sdk-new'),prompt+' extra',prompt+'\nAccept? (y/N):',
              'Accept? (y/N):\n'+prompt,prompt.replace('agreement.','agreement!')]:
    assert not match(wrong,published)
quoted=prompt.replace('exact','“exact”');terms=published.replace('exact','“exact”')
assert match(quoted,terms)
assert not match(quoted.replace('“','?').replace('”','?'),terms)
original={'HOME':'/owned/home','PATH':'/usr/bin:/bin'}
utf8=driver['sdk_utf8_env'](original)
assert utf8==dict(original,LANG='C.UTF-8',LC_ALL='C.UTF-8') and 'LANG' not in original
package=lambda text:f'<repository><license id="android-sdk-arm-dbt-license">{escape(text)}</license><localPackage path="system-images;android-28;google_apis;x86"><uses-license ref="android-sdk-arm-dbt-license"/></localPackage></repository>'
gethash=driver['installed_dbt_hash']
args=(terms,'system-images;android-28;google_apis;x86','android-sdk-arm-dbt-license')
wrapped=terms.replace('synthetic agreement','synthetic\n   agreement')
assert gethash(package(wrapped),*args)==hashlib.sha1(wrapped.encode()).hexdigest()
for wrong in [package(wrapped.replace('exact','different')),package(wrapped).replace('android-28','android-29'),
              package(wrapped).replace('ref="android-sdk-arm-dbt-license"','ref="other"'),
              package(wrapped).replace('</repository>','<license id="other">extra</license></repository>')]:
    try:gethash(wrong,*args)
    except AssertionError:pass
    else:raise AssertionError('Unsafe installed receipt accepted')
print('TV598_DBT_FORMAT_ONLY_CONTRACT 16 NO_NETWORK_NO_SDK_NO_ASSENT')
# Inert property source for the same guard used by entry and media lanes.
import os
ref=Path(os.environ.get('TV598_REFERENCE',str(Path(__file__).resolve().parents[2]/'test-reference')))
base={'ro.build.version.sdk':'30','sys.boot_completed':'1','ro.product.cpu.abi':'x86_64','ro.product.cpu.abilist':'x86_64,x86,arm64-v8a,armeabi-v7a','ro.dalvik.vm.native.bridge':'libndk_translation.so','machine':'x86_64'}
def observed(api,changes):
 props=dict(base);props.update(changes)
 def require(ok,label):
  if not ok:raise AssertionError(label)
 fake={'shell':lambda command,name:props[name] if command=='getprop' else props['machine'],'require':require}
 return driver['verify_device'](fake,api,ref)
assert observed(30,{})['sdk']=='30'
a9={'ro.build.version.sdk':'28','ro.product.cpu.abi':'x86','ro.product.cpu.abilist':'x86,armeabi-v7a,armeabi','ro.dalvik.vm.native.bridge':'libndk_translation.so','machine':'i686'}
assert observed(28,a9)['sdk']=='28'
for api,changes in [(30,{'ro.build.version.sdk':'28'}),(30,{'ro.dalvik.vm.native.bridge':'0'}),(30,{'ro.product.cpu.abilist':'x86_64'}),
 (28,dict(a9,**{'ro.product.cpu.abilist':'x86,armeabi-v7a,arm64-v8a'})),(28,dict(a9,**{'sys.boot_completed':'0'})),(28,dict(a9,**{'ro.dalvik.vm.native.bridge':'0'}))]:
 try:observed(api,changes)
 except (ValueError,AssertionError):pass
 else:raise AssertionError('Invalid virtual device admitted')
print('TV598_DEVICE_GATE_CONTRACT 8 INERT_PROPERTIES_NOT_ANDROID')
