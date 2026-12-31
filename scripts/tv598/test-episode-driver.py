#!/usr/bin/env python3
"""Real driver's strict UI/metadata boundary, inert fixtures only."""
from pathlib import Path
import runpy,xml.etree.ElementTree as ET
from types import SimpleNamespace as N
from collections import namedtuple
m=runpy.run_path(str(Path(__file__).with_name('android-episode-ui.py')))
D=namedtuple('Detail','order direction focus shape');p='com.fongmi.android.tv.tv598test'
d=D(('one','two','three'),'→',None,(1,2,3));v={'Detail':D,'bounds':lambda n:(0,0,100,100) if n.get('bounds')=='valid' else None}
def node(**extra):return ET.Element('node',{'package':p,'focused':'true','enabled':'true','resource-id':p+':id/video','bounds':'valid',**extra})
assert m['preview_focus'](v,[node()],d,p).focus==('video','',(0,0,100,100))
for rows in ([],[node(),node()],[node(package='other')],[node(focused='false')],[node(enabled='false')],[node(**{'resource-id':p+':id/other'})],[node(bounds='bad')]):assert m['preview_focus'](v,rows,d,p)==d
assert m['preview_focus'](v,[node()],None,p) is None
withfocus=d._replace(focus=('episode','one',(0,0,1,1)))
assert m['preview_focus'](v,[node()],withfocus,p)==withfocus
labels=('one','two','three');match=m['episode_label']
for sample,want in [(None,False),(N(state=3,label='Series, two'),True),(N(state=3,label='Series, two, null'),True),(N(state=2,label='Series, two'),False),(N(state=3,label='Other, two'),False),(N(state=3,label='Series, one'),False),(N(state=3,label='Series, one, two'),False),(N(state=3,label='Series, twosome'),False),(N(state=3,label='two, Series'),False)]:assert match(sample,'Series','two',labels)==want
print('TV598_EPISODE_DRIVER 19 PASS_INERT_ONLY_NOT_ANDROID')
