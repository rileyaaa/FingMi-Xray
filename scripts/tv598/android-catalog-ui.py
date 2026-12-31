#!/usr/bin/env python3
"""Exact historical synthetic V09 normal UI journey against the current test app.

Application ID/window matching and bounded fixture hold adapt to this runner. No activity shortcut, test-only
product endpoint, real media source, credentials, Core or personal device.
"""
from pathlib import Path
import hashlib,re,runpy,tempfile,time

PINS={
 'v09-local/recent-tail.py':'bbf112d57bd3c89939a093ad0a325c460a3aa61656fef615fa6aa334417057d4',
 'tv-ci-vod.py':'e914d20ec3815639d9fb2e3dcc5f9ee82880823f2010a2fad8c7622c1cce5b62',
 'v09-local/normal.py':'e607e066f93e6ebfed32b508716a1b0bd16933bb7134eddf8d295aea37701f5d',
 'v09-local/fixture.py':'c0c85184374ec2305b6157a142b927b0d1e821e6a8b4020613bf51341e802e1c'}

def stage(reference,folder,package,details_only=False):
 assert package=='com.fongmi.android.tv.tv598test'
 for name,pin in PINS.items():
  raw=(reference/'scripts/media-source'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin
  text=raw.decode()
  if name in ('tv-ci-vod.py','v09-local/normal.py'):
   before='PKG="com.fongmi.android.tv"';assert text.count(before)==1;text=text.replace(before,'PKG="'+package+'"')
   if name=='tv-ci-vod.py':
    before='+re.escape(PKG)+r"/(?:(?:"+re.escape(PKG)'
    assert text.count(before)==1;text=text.replace(before,'+re.escape(PKG)+r"/(?:(?:"+re.escape("com.fongmi.android.tv")')
   else:
    before=r'r"com\.fongmi\.android\.tv/(?:com\.fongmi\.android\.tv)?"'
    after=r'r"com\.fongmi\.android\.tv\.tv598test/(?:com\.fongmi\.android\.tv)?"'
    assert text.count(before)==1;text=text.replace(before,after)
  if name=='v09-local/normal.py' and details_only:
   before='    late_search(d,j,report,initial="A",previous=allwin)'
   after='''    _,search=d.until(lambda:(t if (t:=d.token()) and t[0]=="SearchActivity" else None),"V09_SEARCH_BACK")
    d.key("SearchActivity",search,"BACK")
    d.until(lambda:(t if (t:=d.token()) and t[0]=="HomeActivity" else None),"V09_HOME_BACK")'''
   assert text.count(before)==1;text=text.replace(before,after)
  if name=='v09-local/fixture.py':
   # The full remote B->C path exceeded the old 25s fixture lifetime.
   # Keep all request identity, body ordering and two-screen witnesses.
   # This changes only synthetic server patience, not product timeouts.
   assert text.count('hold=25.')==2 and text.count('hold<=25.')==1
   text=text.replace('hold=25.','hold=120.').replace('hold<=25.','hold<=120.')
  p=folder/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)

def run(old,reference,package,result,save):
 assert result['abi']=='arm64-v8a'
 rows=result['catalog_ui_cases']=[]
 with tempfile.TemporaryDirectory(prefix='tv598-v09-') as folder:
  folder=Path(folder);stage(reference,folder,package,details_only=True)
  vod=runpy.run_path(str(folder/'tv-ci-vod.py'));normal=runpy.run_path(str(folder/'v09-local/normal.py'))
  recent=runpy.run_path(str(folder/'v09-local/recent-tail.py'))
  specs=[('DETAIL_OWNERS',normal['run'],'V09',normal['FROZEN'][:3]+normal['FROZEN'][4:]),
         ('RECENT_SEARCH_OWNERS',recent['run'],'V09_RECENT_TAIL',normal['FROZEN'][3:])]
  for label,runner,scope,expected in specs:
   row={'id':label,'state':'STARTED','phases':[],'scope':'synthetic normal remote input and actual delayed HTTP bodies; no media or native Core'};rows.append(row);save()
   try:
    # Separate normal journeys avoid an obsolete search connection expiring
    # while dozens of keyboard focus confirmations run. No product timer changes.
    assert old['shell']('pm','clear',package)=='Success','CATALOG_TEST_APP_RESET'
    old['start']()
    def phase(value):
     index=len(row['phases']);assert index<len(expected) and value==expected[index],'CATALOG_PHASE_ORDER'
     row['phases'].append(value);save();print('TV598_CATALOG_PHASE',label,value,flush=True)
    assert runner(old,vod,(scope,'arm64-v8a',30,'1',True,True),phase,deadline=time.monotonic()+700) is True
    assert tuple(row['phases'])==expected,'CATALOG_PHASE_INCOMPLETE'
    row['state']='PASS'
   except Exception as error:
    row.update(state='FAIL',failure=str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__)
   finally:old['shell']('am','force-stop',package,check=False);save()
   print('TV598_CATALOG_CASE',label,row['state'],row.get('failure',''),flush=True)
 assert len(rows)==2 and all(r['state']=='PASS' for r in rows),'CATALOG_ACCEPTANCE_INCOMPLETE'
