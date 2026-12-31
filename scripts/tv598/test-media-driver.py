#!/usr/bin/env python3
"""No-device contract for the driver, not a product or playback acceptance."""
import ast
from pathlib import Path
from types import SimpleNamespace

source=Path(__file__).with_name('android-media-test.py')
module=ast.parse(source.read_text())
node=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='engine')
scope={'time':SimpleNamespace(sleep=lambda _:None)}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),scope)
count=0
for selected,wanted,focused,touch_activates in [('EXO','MPV',True,True),('MPV','EXO',True,True),
        ('EXO','MPV',False,False),('EXO','MPV',False,True),('MPV','MPV',True,True)]:
    state={'selected':selected,'focused':focused,'toggles':0}
    def require(ok,label):
        if not ok:raise AssertionError(label)
    def toggle():
        state['selected']='MPV' if state['selected']=='EXO' else 'EXO';state['toggles']+=1
    def tap(_):
        if state['focused'] or touch_activates:toggle()
        state['focused']=True
    def key(value):
        if value=='DPAD_CENTER':
            require(state['focused'],'FOCUS');toggle()
    def ident(name,*_):
        return {'text':state['selected']} if name=='engineText' else {'focused':str(state['focused']).lower()}
    fake={'start':lambda:None,'settings':lambda:None,'open_option':lambda name:require(name=='player','NAVIGATION_ONLY'),
          'wait':lambda fn,label:require(fn(),label),'focus':lambda name:True,'ident':ident,
          'require':require,'key':key,'tap':tap}
    scope['engine'](fake,wanted)
    require(state['selected']==wanted and state['toggles']==int(selected!=wanted),'SINGLE_ENGINE_TOGGLE')
    count+=1
print('TV598_MEDIA_DRIVER_CONTRACT',count,'NO_ANDROID_NO_PLAYBACK')
node=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='output_mode')
exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),scope)
count=0
for selected in ('Surface','Texture'):
 for force in (False,True):
  for focused,touch_activates in [(True,True),(False,False),(False,True)]:
   state={'selected':selected,'focused':focused,'toggles':0}
   def toggle():
    state['selected']='Texture' if state['selected']=='Surface' else 'Surface';state['toggles']+=1
   def ident(name,*_):
    return {'text':state['selected']} if name=='renderText' else {'focused':str(state['focused']).lower()}
   fake={'start':lambda:None,'settings':lambda:None,'open_option':lambda name:require(name in ('player','output'),'NAVIGATION_ONLY'),
         'wait':lambda fn,label:require(fn(),label),'focus':lambda name:True,'ident':ident,'require':require,'key':key,'tap':tap}
   actual=scope['output_mode'](fake,force_texture=force)
   require(actual==('Texture' if force else selected),'ACTUAL_OUTPUT_LABEL')
   require(state['toggles']==int(force and selected!='Texture'),'NO_UNREQUESTED_OUTPUT_CHANGE')
   count+=1
print('TV598_OUTPUT_DRIVER_CONTRACT',count,'NO_ANDROID_NO_PLAYBACK')
