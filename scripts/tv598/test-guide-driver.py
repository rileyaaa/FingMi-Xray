#!/usr/bin/env python3
"""Inert guard controls only, not an EPG/Android product acceptance."""
import copy,runpy,xml.etree.ElementTree as ET
from pathlib import Path
D=runpy.run_path(str(Path(__file__).with_name('android-guide-ui.py')));P='example.test';times=('Today 10:00 ~ 12:00','Today 11:00 ~ 13:00');variants=(times,('今天 10:00 ~ 12:00','今天 11:00 ~ 13:00'));passed=0

def fixture(station='0'):
 pane=ET.Element('node',{'package':P,'resource-id':P+':id/epgData','bounds':'[0,0][600,300]'})
 name='One' if station=='0' else 'Two'
 for i in range(2):
  row=ET.SubElement(pane,'node',{'package':P,'focusable':'true','clickable':'true','enabled':'true','selected':'true' if i==0 else 'false','bounds':f'[0,{i*100}][600,{i*100+90}]'})
  ET.SubElement(row,'node',{'package':P,'resource-id':P+':id/title','text':'Atlas '+name+(' Current' if i==0 else ' Next'),'bounds':f'[5,{i*100+5}][300,{i*100+35}]'})
  ET.SubElement(row,'node',{'package':P,'resource-id':P+':id/time','text':times[i],'bounds':f'[5,{i*100+40}][300,{i*100+70}]'})
 return pane

def check(value):
 global passed
 assert value;passed+=1
for station in ('0','1'):check(D['snapshot']([fixture(station)],P,station,variants) is not None)
for mutate in [lambda p:p[0].set('selected','false'),lambda p:p[1].set('selected','true'),lambda p:p[0][0].set('text','Atlas Two Current'),lambda p:p[0][1].set('text','12:00 ~ 13:00'),lambda p:p[0].set('bounds','[0,0][700,100]'),lambda p:p[1].set('bounds','[0,50][600,150]'),lambda p:p[0].set('clickable','false'),lambda p:p.set('package','alien'),lambda p:p.append(copy.deepcopy(p[0]))]:
 p=fixture();mutate(p);check(D['snapshot']([p],P,'0',variants) is None)
check(D['snapshot']([fixture(),fixture()],P,'0',variants) is None)
pane=ET.Element('node',{'resource-id':P+':id/channel'})
row=ET.SubElement(pane,'node',{'package':P,'focused':'true','enabled':'true'})
ET.SubElement(row,'node',{'resource-id':P+':id/name','text':'Fixture0'})
check(D['channel_ready']([pane],P,'0'));check(not D['channel_ready']([pane],P,'1'))
row.set('focused','false');check(not D['channel_ready']([pane],P,'0'))
print('TV598_GUIDE_DRIVER',passed,'PASS_INERT_ONLY_NOT_ANDROID')

p=fixture();p[0][1].set('text','10:00 ~ 12:00');check(D['snapshot']([p],P,'0',variants) is None)
p=fixture();p[0][1].set('text',variants[1][0]);check(D['snapshot']([p],P,'0',variants) is None)
p[1][1].set('text',variants[1][1]);check(D['snapshot']([p],P,'0',variants) is not None)
from datetime import datetime,timezone
for start,stop,today,want in [('20261230100000','20261230120000','2026-12-30','Today 10:00 ~ 12:00'),('20261229230000','20261230010000','2026-12-30','Yesterday 23:00 ~ Today 01:00'),('20261231230000','20270101010000','2027-01-01','2026-12-31 23:00 ~ 2027-01-01 01:00')]:
 xml=('<tv>'+f'<programme start="{start} +0000" stop="{stop} +0000"/>'*4+'</tv>').encode()
 epoch=int(datetime.fromisoformat(today).replace(tzinfo=timezone.utc).timestamp())
 check(D['expected_times'](xml,epoch,0)[0]==(want,want))
print('TV598_GUIDE_DRIVER_WITH_FULL_DATE',passed,'PASS_INERT_ONLY_NOT_ANDROID')
