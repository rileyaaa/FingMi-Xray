#!/usr/bin/env python3
"""Shape/routing checks for a driver, not Android product acceptance."""
from pathlib import Path
import runpy,xml.etree.ElementTree as E
m=runpy.run_path(str(Path(__file__).with_name('android-keyboard-ui.py')));P='com.fongmi.android.tv.tv598test';count=0

def ok(v):
 global count
 assert v;count+=1

def fixture(zh=False):
 root=E.Element('hierarchy');edit=E.SubElement(root,'node',{'resource-id':P+':id/keyword','bounds':'[0,0][1280,80]','text':'','focused':'true'})
 k=E.SubElement(root,'node',{'resource-id':P+':id/keyboard','bounds':'[0,90][1280,700]'})
 for i in range(7):E.SubElement(k,'node',{'resource-id':P+':id/icon','bounds':f'[{i*100},100][{i*100+90},170]','enabled':'true','focusable':'true','clickable':'true','focused':'false'})
 for i,c in enumerate('ㄅㄆㄇㄈㄉㄊㄋㄌㄍㄎㄏㄐㄑㄒㄓㄔㄕㄖㄗㄘㄙㄧㄨㄩ' if zh else 'ABCDEFGHIJKLMNOPQRSTUVWX'):
  x=(i%7)*100;y=200+(i//7)*100
  E.SubElement(k,'node',{'resource-id':P+':id/text','bounds':f'[{x},{y}][{x+90},{y+70}]','enabled':'true','focusable':'true','clickable':'true','text':c,'focused':'false'})
 return root,edit,k
r,e,k=fixture();s=m['shape'](list(r.iter('node')),P);ok(s[0]=='' and s[1]=='EDIT' and 'KEY_A'in s[2]);ok(m['direction'](s[2],'EDIT','KEY_A')==('DPAD_DOWN','ICONS'));ok(m['direction'](s[2],'ICON0','KEY_A')==('DPAD_DOWN','KEY_A'));ok(m['direction'](s[2],'KEY_A','KEY_C')==('DPAD_RIGHT','KEY_B'));ok(m['direction'](s[2],'KEY_A','ICON1')==('DPAD_UP','ICON0'))
e.set('text','A'*20);ok(m['shape'](list(r.iter('node')),P)[0]=='A'*20)
e.set('focused','false');k[0].set('focused','true');ok(m['shape'](list(r.iter('node')),P)[1]=='ICON0');k[1].set('focused','true');ok(m['shape'](list(r.iter('node')),P)is None)
r,e,k=fixture(True);s=m['shape'](list(r.iter('node')),P);ok('KEY_ㄅ'in s[2] and 'KEY_A'not in s[2]);k[0].set('enabled','false');ok(m['shape'](list(r.iter('node')),P)is None)
print('TV598_KEYBOARD_DRIVER',count,'shape/route checks; not Android')
