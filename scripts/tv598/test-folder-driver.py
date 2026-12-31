#!/usr/bin/env python3
from pathlib import Path
import json,runpy
from urllib.parse import urlencode
p=Path(__file__).with_name('android-folder-ui.py');d=runpy.run_path(str(p));route=d['route'];o='http://127.0.0.1:12345';poster=b'owned'
assert route(o,'/source.json',poster)[0]=='config'
h=json.loads(route(o,'/api.json',poster)[2]);assert h['class'][0]['type_flag']=='1' and len(h['filters']['1'][0]['value'])==3
for tid,child in [('1','branch1'),('branch1','branch2'),('branch2','leaf')]:
 for choice in ('','a','empty'):
  q={'ac':'detail','t':tid,'pg':'1'}
  if choice:q['f']=json.dumps({'kind':choice})
  r=route(o,'/api.json?'+urlencode(q),poster);assert r[0]=='category:'+tid+':'+choice
  rows=json.loads(r[2])['list'];assert (not rows) if choice=='empty' else rows[0]['vod_id']==child and rows[0]['vod_tag']=='folder'
for path in ['/api.json?ac=detail&t=other&pg=1','/api.json?ac=detail&t=1&pg=2','/api.json?ac=detail&t=1&pg=1&f=%7B%22bad%22%3A1%7D','/api.json?ac=detail&t=1&pg=1&pg=1','http://example.invalid/api.json','/secret']:
 assert route(o,path,poster) is None
s=p.read_text();assert 'sqlite' not in s and 'jdwp' not in s and 'setAccessible' not in s
assert "selection(VALUES[2])" in s and 'FOLDER_EMPTY_FILTER_REOPEN' in s and "responded('category:1:a',gate)" in s
print('TV598_FOLDER_DRIVER 18 synthetic routing/entry guards; not Android acceptance')
