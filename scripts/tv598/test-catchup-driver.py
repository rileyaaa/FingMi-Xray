#!/usr/bin/env python3
"""Inert test-driver guards, not Android acceptance."""
from pathlib import Path
import copy,runpy,xml.etree.ElementTree as ET
D=runpy.run_path(str(Path(__file__).with_name('android-catchup-ui.py')));P='example.test';checks=0

def check(v):
 global checks
 assert v;checks+=1

def fixture():
 p=ET.Element('node',{'package':P,'resource-id':P+':id/epgData','bounds':'[0,0][600,300]'})
 for i,label in enumerate(('Past','Current')):
  r=ET.SubElement(p,'node',{'clickable':'true','focusable':'true','enabled':'true','bounds':f'[0,{i*100}][600,{i*100+90}]'})
  ET.SubElement(r,'node',{'resource-id':P+':id/title','text':'Replay 1 '+label})
 return p
p=fixture();check(D['programme']([p],P,'1','Past') is p[0]);check(D['programme']([p],P,'1','Current') is p[1]);check(D['programme']([p],P,'0','Past') is None)
for mutate in [lambda p:p[0].set('enabled','false'),lambda p:p[0].set('bounds','[0,0][900,900]'),lambda p:p[0][0].set('text','Replay 0 Past'),lambda p:p.append(copy.deepcopy(p[0])),lambda p:p.set('package','other')]:
 p=fixture();mutate(p);check(D['programme']([p],P,'1','Past') is None)
p=fixture();check(D['programme']([p,p],P,'1','Past') is None)
print('TV598_CATCHUP_DRIVER',checks,'PASS_INERT_ONLY_NOT_ANDROID')
