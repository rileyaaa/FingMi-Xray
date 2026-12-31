#!/usr/bin/env python3
"""Real Android public web-control HTTP and MediaSession, not a phone DOM claim."""
import json,re,runpy,time,urllib.error,urllib.parse,urllib.request
from pathlib import Path

def validate(body):
 assert isinstance(body,dict) and type(body.get('active')) is bool,'REMOTE_RESPONSE_SHAPE'
 if not body['active']:return body
 assert re.fullmatch(r'[0-9a-f]{32}',body.get('mediaKey','')),'REMOTE_KEY_SHAPE'
 for key in ('position','duration'):
  assert type(body.get(key)) is int and body[key]>=0,'REMOTE_TIME_SHAPE'
 for key in ('canSeek','canSetSpeed','playWhenReady','live','repeatOne'):
  assert type(body.get(key)) is bool,'REMOTE_BOOL_SHAPE'
 assert body.get('state') in (1,2,3,6) and type(body.get('speed')) in (int,float),'REMOTE_STATE_SHAPE'
 return body

def run(old,a,case,package):
 pid=old['shell']('pidof',package);assert pid.isdecimal() and old['media_state']()[0]==2,'REMOTE_INITIAL_OWNER'
 media=runpy.run_path(str(Path(__file__).with_name('android-media-test.py')))
 output=a.root/'media-results'/a.abi
 row=case['remote_ui']={'state':'STARTED','checks':[],'scope':'real packaged Android web endpoint, status, play/pause/seek/speed and retired-item command rejection; not phone browser rendering, QR, discovery, external-network or delayed JS fetch test'}
 port=old['adb']('forward','tcp:0','tcp:9978').strip();assert port.isdecimal() and 1024<int(port)<65536,'REMOTE_FORWARD_PORT'
 base='http://127.0.0.1:'+port
 def owned():assert old['focus']('VideoActivity') and old['shell']('pidof',package)==pid,'REMOTE_OWNER'
 def request(params=None,expected=200,path='/remote'):
  data=urllib.parse.urlencode(params).encode() if params is not None else None
  req=urllib.request.Request(base+path,data=data,headers={'Origin':base,'Content-Type':'application/x-www-form-urlencoded'} if data is not None else {})
  try:response=urllib.request.urlopen(req,timeout=8)
  except urllib.error.HTTPError as error:response=error
  with response:
   assert response.status==expected and response.geturl()==base+path,'REMOTE_HTTP_RESULT'
   raw=response.read(65537);assert len(raw)<=65536,'REMOTE_HTTP_BOUND'
   assert response.headers.get('Cache-Control')=='no-store','REMOTE_CACHE_POLICY'
   if expected in (200,409):return json.loads(raw)
 def read():owned();return validate(request())
 def command(kind,key,expected=200,**extra):owned();return validate(request(dict(type=kind,key=key,**extra),expected))
 def mark(name):row['checks'].append(name);print('TV598_REMOTE_PHASE',a.abi,case['engine_setting'],name,flush=True)
 try:
  info=request(path='/remote/info');assert info['versionCode']==598 and info['version']=='5.9.8-tv-test','REMOTE_WRONG_APP'
  state=read();key=state['mediaKey'];assert state['active'] and not state['live'] and state['canSeek'] and state['canSetSpeed'] and state['state']==2 and not state['playWhenReady'],'REMOTE_PAUSED_STATUS'
  assert abs(state['position']-old['media_state']()[1])<1500,'REMOTE_STATUS_POSITION'
  mark('PAUSED_STATUS_MATCHES_ANDROID')
  command('play',key);old['wait'](lambda:old['media_state']()[0]==3 and read()['playWhenReady'],'REMOTE_PLAY',12)
  first=read()['position'];anchor1=list(old['media_state']());early=media['picture'](a.sdk,output,case['engine_setting']+'-remote-resume-early')
  time.sleep(3);later=read();second=later['position'];anchor2=list(old['media_state']());late=media['picture'](a.sdk,output,case['engine_setting']+'-remote-resume-late')
  changed=sum(abs(x-y)>=12 for x,y in zip(early,late));row.update(played_position_ms=[first,second],media_session_anchor_samples=[anchor1,anchor2],resume_changed_sample_bytes=changed)
  assert later['mediaKey']==key and later['playWhenReady'] and anchor1[0]==anchor2[0]==3 and second>first+700 and changed>500,'REMOTE_PLAY_PROGRESS';mark('PLAY_ADVANCES')
  command('pause',key);old['wait'](lambda:old['media_state']()[0]==2 and not read()['playWhenReady'],'REMOTE_PAUSE',12)
  paused=read()['position'];time.sleep(2);assert abs(read()['position']-paused)<600 and old['media_state']()[0]==2,'REMOTE_PAUSE_PROGRESS';mark('PAUSE_STABLE')
  command('seek',key,position=5000)
  old['wait'](lambda:abs(old['media_state']()[1]-5000)<1500 and abs(read()['position']-5000)<1500,'REMOTE_SEEK',15);mark('SEEK_MATCHES_ANDROID')
  command('speed',key,speed=1.5);old['wait'](lambda:abs(read()['speed']-1.5)<.001,'REMOTE_SPEED',10)
  command('speed',key,speed=1.0);old['wait'](lambda:abs(read()['speed']-1.0)<.001,'REMOTE_SPEED_RESET',10);mark('SPEED_SET_AND_RESET')
  wrong='0'*32;assert wrong!=key
  rejected=command('play',wrong,409);assert rejected['mediaKey']==key
  time.sleep(1);assert old['media_state']()[0]==2,'REMOTE_WRONG_KEY_CHANGED_PLAYBACK';mark('WRONG_KEY_REJECTED')
  # Normal exit then a genuinely distinct public VIEW item. No history,
  # preference, session-key or lifecycle injection into the product.
  old['exit_player'](a.abi,'remote_old_item')
  old['shell']('am','start','-W','-a','android.intent.action.VIEW','-d',a.remote_next_url,'-t','video/mp4','-n',package+'/com.fongmi.android.tv.ui.activity.ExternalActivity',timeout=50)
  old['wait'](lambda:old['focus']('VideoActivity') and '/remote-next.mp4' in a.remote_hits and old['media_state']()[0]==3,'REMOTE_NEXT_PLAYBACK',45)
  nextkey=read()['mediaKey'];assert nextkey!=key,'REMOTE_NEW_ITEM_SAME_ID';mark('NEW_ITEM_HAS_NEW_KEY')
  command('pause',nextkey);old['wait'](lambda:old['media_state']()[0]==2,'REMOTE_NEXT_PAUSE',12)
  before=read()['position']
  rejected=command('seek',key,409,position=45000);assert rejected['mediaKey']==nextkey
  rejected=command('play',key,409);assert rejected['mediaKey']==nextkey
  time.sleep(2);after=read()['position'];assert old['media_state']()[0]==2 and abs(after-before)<600,'REMOTE_RETIRED_KEY_CHANGED_NEW_ITEM';mark('RETIRED_KEY_CANNOT_CHANGE_NEW_ITEM')
  command('play',nextkey);old['wait'](lambda:old['media_state']()[0]==3,'REMOTE_NEW_KEY_PLAY',12)
  first=read()['position'];time.sleep(3);second=read()['position'];assert second>first+700 and old['media_state']()[0]==3,'REMOTE_NEW_ITEM_PROGRESS'
  row['new_item_position_ms']=[first,second];mark('CURRENT_KEY_STILL_WORKS')
  command('pause',nextkey);old['wait'](lambda:old['media_state']()[0]==2,'REMOTE_FINAL_PAUSE',12)
  row['state']='PASS';owned()
 finally:
  result=old['adb']('forward','--remove','tcp:'+port,check=False);row['forward_cleanup']=result.returncode==0
