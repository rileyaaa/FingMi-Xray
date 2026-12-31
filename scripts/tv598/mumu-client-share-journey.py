#!/usr/bin/env python3
"""Original TV editor offline checks for synthetic client share formats only.
No current iOS export, Internet connection, private node or implicit save claim.
"""
import base64,json,re,time,urllib.parse

def run(old,package,record,save):
 identity='11111111-2222-4333-8444-555555555555';host='share-fixture.invalid'
 encoded=lambda b:base64.urlsafe_b64encode(b).decode().rstrip('=')
 vmess={'v':2,'ps':'synthetic','add':host,'port':443,'id':identity,'aid':0,'scy':'auto','net':'xhttp','type':'stream-one','host':'ws.share-fixture.invalid','path':'/media','tls':'tls','sni':'tls.share-fixture.invalid'}
 cases=[('V2RAYN_JSON_XHTTP','vmess://'+base64.b64encode(json.dumps(vmess,separators=(',',':')).encode()).decode()),
        ('SHADOWROCKET_LEGACY_WS','vmess://'+encoded(('aes-128-gcm:'+identity+'@'+host+':443').encode())+'?remarks=synthetic&obfs=websocket&obfsParam=ws.share-fixture.invalid&path=%2Fmedia%3Fq%3D1%2B2&tls=1&peer=tls.share-fixture.invalid'),
        ('SIP002_WEBSOCKET_PLUGIN','ss://'+encoded(b'aes-128-gcm:synthetic')+'@'+host+':443?plugin='+urllib.parse.quote('v2ray-plugin;mode=websocket;host=ws.share-fixture.invalid;path=/media;tls;mux=0;',safe=''))]
 report={'state':'STARTED','scope':'Fresh exact original APK editor and offline native check; synthetic v2rayN-shaped JSON, legacy Shadowrocket-shaped VMess and SIP002 plugin. Explicit no-save readback; no current iOS export or network connection.','cases':[]};record['client_share_formats']=report;save()
 for name,link in cases:
  row={'id':name,'state':'STARTED'};report['cases'].append(row);save()
  try:
   assert old['shell']('pm','clear',package)=='Success','CLIENT_SHARE_APP_RESET'
   old['shell']('cmd','appops','set',package,'MANAGE_EXTERNAL_STORAGE','allow')
   assert re.search(r'MANAGE_EXTERNAL_STORAGE: allow\b',old['shell']('cmd','appops','get',package,'MANAGE_EXTERNAL_STORAGE')),'CLIENT_SHARE_STORAGE_PERMISSION'
   old['start']();old['settings']();old['editor']();old['field'](0,link)
   before=old['shell']('pidof',package)
   old['draft_result'](before,'OFFLINE',old['text']('OFFLINE_CHECK','離線檢查草稿（不儲存）',4),'OFFLINE_VALID','草稿格式有效；沒有儲存或連線。',4)
   old['tap'](old['text']('CLOSE','關閉'));old['editor']()
   old['text']('VERIFY_NOT_SAVED','尚未儲存設定。',5)
   old['tap'](old['text']('CLOSE','關閉'));old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'CLIENT_SHARE_RETURN_HOME')
   row.update(state='PASS',offline_native_check=True,closed_without_save=True,reopened_store_empty=True)
  except Exception as error:row.update(state='FAIL',failure=str(error)if re.fullmatch('[A-Z0-9_]{1,120}',str(error))else type(error).__name__)
  finally:
   row['cleanup']=old['shell']('am','force-stop',package,check=False).returncode==0;save()
   print('MUMU_CLIENT_SHARE',record['abi'],name,row['state'],row.get('failure',''),flush=True)
 report['state']='PASS'if len(report['cases'])==3 and all(c['state']=='PASS'and c['cleanup']for c in report['cases'])else'INCOMPLETE';save()
