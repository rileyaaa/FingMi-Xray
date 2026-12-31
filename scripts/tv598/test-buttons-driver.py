#!/usr/bin/env python3
"""Inert UI selection guards only, never an Android success."""
from pathlib import Path
import runpy,xml.etree.ElementTree as E
f=runpy.run_path(str(Path(__file__).with_name('android-buttons-ui.py')));p='com.fongmi.android.tv.tv598test'
def sample(**extra):
 d={'package':p,'text':'FixturePause','enabled':'true','clickable':'true','focusable':'true','bounds':'[5,5][300,60]'};d.update(extra);return E.Element('node',d)
n=sample();assert f['clickable_label']([n],p,'FixturePause') is n
for xs in [[],[n,sample()],[sample(package='other')],[sample(enabled='false')],[sample(bounds='[0,0][2000,2000]')],[sample(clickable='false')]]:assert f['clickable_label'](xs,p,'FixturePause') is None
n=sample(**{'resource-id':p+':id/title'});assert f['field']([n],p,'title') is n
assert f['field']([n,n],p,'title') is None
print('TV598_BUTTON_DRIVER 9 inert selection guards PASS; not Android evidence')

source=Path(__file__).with_name('android-buttons-ui.py').read_text()
assert 'BUTTONS_EXACT_TYPED_VALUE' in source and 'BUTTONS_SAVED_VALUE_CHANGED' in source
assert "value.replace(' ','%s')" in source and 'KEYCODE_CLEAR' not in source
assert 'initial_form_accessibility' in source
print('TV598_BUTTON_HINT_GUARDS retained exact typed/saved values; no clearing to conceal prior content')
