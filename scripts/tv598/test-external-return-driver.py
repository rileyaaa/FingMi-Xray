#!/usr/bin/env python3
from pathlib import Path
import runpy
p=Path(__file__).with_name('android-external-return-ui.py');d=runpy.run_path(str(p));f=d['caller_status'];P=d['CALLER'];n=lambda t,package=P:{'package':package,'text':t}
for t in ['READY','WAITING','RETURN_FAILED','RETURNED 15000 user']:assert f([n(t)])==t
for v in [[],[n('RETURNED -1 user')],[n('RETURNED 15000 user','other')],[n('READY'),n('WAITING')],[n('RETURNED 1 completion')]]:assert f(v) is None
s=p.read_text();assert 'returned-paused' in s and "['state']='PASS'" in s and 'changed>500' in s
j=Path(__file__).with_name('ExternalCaller.java').read_text();assert 'startActivityForResult(request,7)' in j and 'onActivityResult' in j and 'setResult(' not in j and 'getUserInfo()!=null' in j
xml='<hierarchy><node package="test.product"/><node package="'+P+'"/><node package="other.app"/></hierarchy>'
assert len(d['allowed_nodes'](xml,'test.product'))==2 and d['allowed_nodes']('not XML','test.product')==[]
assert "external_ui(old,package)" in p.read_text() and "caller_status(old['ui']())" not in p.read_text()
assert 'setAllCaps(false)' in j and 'TV598 open authored clip' in j and "n.get('content-desc')=='TV598 open authored clip'" in s
assert "if str(pending) not in ('BACKGROUND_SESSION_UNPARSEABLE','BACKGROUND_SNAPSHOT_TIMING_MISSING'):raise" in s
print('TV598_EXTERNAL_CALLER_DRIVER 16 result/owner guards, not Android acceptance')
