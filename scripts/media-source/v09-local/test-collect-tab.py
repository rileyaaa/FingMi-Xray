"""Stock result UI contract projection; no Android or network."""
from pathlib import Path
import argparse
import runpy
import unittest
import xml.etree.ElementTree as ET

here=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--baseline',type=Path)
a=parser.parse_args()
N=runpy.run_path(str(a.baseline or here/'normal.py'))
F=N['F']; P=N['PKG']


def element(parent,rid,text='',b='[1,1][300,80]',**flags):
    words={'package':P,'resource-id':P+':id/'+rid if rid else '',
           'text':text,'bounds':b,'enabled':'true'}
    words.update({k.replace('_','-'):str(v).lower() for k,v in flags.items()})
    return ET.SubElement(parent,'node',words)


def snapshot(*,clickable=True,focus='ALL',case='',localized=False):
    root=ET.Element('node',{'package':P,'bounds':'[1,1][700,600]'})
    result='「A」的搜尋結果' if localized else 'Search results for A'
    element(root,'result',result,b='[10,10][300,50]')
    header=element(root,'recycler',b='[10,60][600,110]')
    pager=element(root,'pager',b='[10,120][600,570]')
    if case=='duplicate_header':header=element(header,'recycler',b='[10,60][600,110]')
    if case=='wrong_header':header.set('resource-id',P+':id/unrelated')
    if case=='composite_header':header=element(header,'',b='[20,65][105,105]',focusable=True,focused=True)
    if case=='pager_all':header=pager
    if case=='outside_bands':header.set('bounds','[10,60][600,130]')
    element(header,'text','全部' if localized else 'All',b='[20,65][105,105]',
            focusable=True,focused=focus=='ALL' and case!='composite_header',clickable=clickable)
    grid=element(pager,'recycler',b='[30,150][560,500]')
    for i,s in enumerate(F['SITES']):
        if case=='missing_card' and i==1:continue
        x=35+180*i
        c=element(grid,'',b=f'[{x},160][{x+140},430]',focusable=True,clickable=True,focused=focus==s)
        element(c,'site',s,b=f'[{x},170][{x+80},196]')
        element(c,'name',F['SAME_TITLE'],b=f'[{x},370][{x+140},410]')
    if case=='foreign':header.set('package','android')
    return tuple(root.iter('node'))


def probe(deck):
    d=N['Normal']({},None,321,0.)
    d.snap=lambda activity:('beef',deck) if activity=='CollectActivity' else None
    return d.collect('A',F['SAME_TITLE'])


if a.baseline:
    assert probe(snapshot(clickable=True)) is None
    assert probe(snapshot(clickable=False))[2]=='ALL'
    print('BASELINE false negative: real API30 clickable=true All rejected; two unchanged owned cards are present')
    raise SystemExit


class Header(unittest.TestCase):
    def test_android_11_nonlistener_flag_regression(self):
        for on,loc in ((True,False),(False,False),(True,True)):
            with self.subTest(clickable=on,localized=loc):
                self.assertEqual(probe(snapshot(clickable=on,localized=loc))[:3],
                                 ('beef',tuple((s,F['SAME_TITLE']) for s in F['SITES']),'ALL'))

    def test_forged_or_unconfirmed_all_focus_is_not_a_navigation_owner(self):
        for case in ('duplicate_header','wrong_header','composite_header','pager_all','outside_bands','foreign','missing_card'):
            with self.subTest(case=case): self.assertIsNone(probe(snapshot(case=case)))
        self.assertIsNone(probe(snapshot(focus='none')))

    def test_real_focused_card_needs_no_header_inference(self):
        self.assertEqual(probe(snapshot(focus=F['SITES'][1],case='wrong_header'))[2],F['SITES'][1])

    def test_all_uses_down_on_header_and_center_only_on_the_verified_card(self):
        north,south=F['SITES']; focus=['ALL']; sent=[]
        d=N['Normal']({},None,2,0.)
        d.snap=lambda _:('beef',snapshot(focus=focus[0]))
        def until(f,label,*_):
            q=f(); self.assertTrue(q,label); return q
        d.until=until
        d.token=lambda:('VideoActivity','faded')
        def send(activity,window,key):
            self.assertEqual((activity,window),('CollectActivity','beef'))
            sent.append((focus[0],key))
            if key=='DPAD_DOWN':focus[0]=north
            if key=='DPAD_RIGHT':focus[0]=south
        d.key=send
        self.assertEqual(d.select_card(south),'faded')
        self.assertEqual(sent,[('ALL','DPAD_DOWN'),(north,'DPAD_RIGHT'),(south,'DPAD_CENTER')])

    def test_no_down_or_center_on_bad_header(self):
        d=N['Normal']({},None,2,0.)
        d.snap=lambda _:('beef',snapshot(case='wrong_header'))
        d.until=lambda f,label,*_: f() or N['need'](False,label)
        d.key=lambda *_:self.fail('wrong owner sent a key')
        with self.assertRaisesRegex(ValueError,'V09_CARD_LIST_NOT_WITNESSED'):
            d.select_card(F['SITES'][0])


if __name__=='__main__':
    unittest.main(verbosity=2)
