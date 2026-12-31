#!/usr/bin/env python3
"""Actual initial-selection readback driver gate, not Android track proof."""
from pathlib import Path
import runpy
select=runpy.run_path(str(Path(__file__).with_name('android-track-ui.py')))['selected_index']
for flags,expected in [([True,False],0),([False,True],1),([False,False],None),([True,True],None),([True],None),([True,False,False],None)]:
 rows=[({'selected':str(v).lower()},'generated') for v in flags]
 try:actual=select(rows)
 except AssertionError:assert expected is None
 else:assert actual==expected and 1-actual!=actual
driver=Path(__file__).with_name('android-track-ui.py').read_text()
assert "return open_action(old,package,pid,'audio',lambda:rows(old,package))" in driver
assert "rect[2]-rect[0]<600" in driver and "rect[3]-rect[1]<180" in driver
print('TV598_TRACK_DRIVER 8 PASS_INERT_ONLY_NOT_ANDROID')
