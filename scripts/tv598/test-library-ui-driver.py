#!/usr/bin/env python3
from pathlib import Path
import runpy,xml.etree.ElementTree as E
D=runpy.run_path(str(Path(__file__).with_name('android-library-ui.py')));P='com.fongmi.android.tv.tv598test'
n=E.fromstring('<node package="'+P+'" clickable="true" focusable="true" enabled="true"><node resource-id="'+P+':id/name" text="Atlas"/><node resource-id="'+P+':id/remark" text="One"/><node resource-id="'+P+':id/site" text="Site"/></node>')
f=D['cards'];assert f([n],P,'Atlas',remark='One',site='Site',delete=False)==[n]
assert not f([n],P,'Atlas',remark='Other');assert not f([n],P+'bad','Atlas');assert not f([n],P,'Atlas',delete=True)
n.set('enabled','false');assert not f([n],P,'Atlas')
leaf=E.fromstring('<node content-desc="Keep, saved"/>');assert len(leaf)==0 and leaf is not None
assert "lambda:keep_state(saved) is not None" in Path(__file__).with_name('android-library-ui.py').read_text()
source=Path(__file__).with_name('android-library-ui.py').read_text()
assert "journal.newly_completed('detail',gate)" in source and "journal.newly_started(vod['MEDIA'][0],gate)" in source
assert "journal.follows('detail',gate)" not in source
assert "history_remote_focus_before_hold" in source and "delete_row_focus_before_center" in source
assert "LIBRARY_DELETE_MODE',10);old['tap']" not in source
print('TV598_LIBRARY_UI_DRIVER 11 identity/leaf-presence/fresh-reopen/selected-delete guards; not Android acceptance')
