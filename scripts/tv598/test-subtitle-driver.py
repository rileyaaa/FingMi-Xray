#!/usr/bin/env python3
"""Actual small action versus same-ID fullscreen view; inert only."""
from pathlib import Path
import runpy
D=runpy.run_path(str(Path(__file__).with_name('android-subtitle-ui.py')));T=D['T'];P='com.fongmi.android.tv.tv598test'
def node(name,bounds='[100,650][180,700]',**kw):
 return dict({'resource-id':P+':id/'+name,'bounds':bounds,'focused':'true','enabled':'true','clickable':'true'},**kw)
assert T['focused_action']([node('text')],P)==['text']
assert T['focused_action']([node('video')],P)==['video']
assert T['focused_action']([node('video','[0,0][1280,720]')],P)==[]
assert T['focused_action']([node('text',focused='false')],P)==[]
assert T['focused_action']([node('text',enabled='false')],P)==[]
assert T['focused_action']([node('text',clickable='false')],P)==[]
assert T['focused_action']([node('text')],P+'wrong')==[]
assert T['focused_action']([node('text','[-20,650][50,700]')],P)==[]
assert T['focused_action']([node('text','[1250,650][1350,700]')],P)==[]
print('TV598_SUBTITLE_ACTION 9 SMALL_ACTION_IDENTITY_GUARDS_PASS_NOT_ANDROID')
