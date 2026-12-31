#!/usr/bin/env python3
"""Public external VIEW -> normal TV playback -> actual Activity result.
The separate caller never supplies a result to the TV or calls its internals.
"""
import http.server,threading,time,re,runpy,xml.etree.ElementTree as ET
from pathlib import Path
CALLER='org.fingmi.tv598caller'

def caller_status(nodes):
 values=[n.get('text','') for n in nodes if n.get('package')==CALLER and re.fullmatch(r'READY|WAITING|RETURN_FAILED|RETURNED [0-9]{1,10} user',n.get('text',''))]
 return values[0] if len(values)==1 else None

def allowed_nodes(xml,package):
 begin,end=xml.find('<hierarchy'),xml.find('</hierarchy>')
 if not 0<=begin<end:return []
 tree=ET.fromstring(xml[begin:end+len('</hierarchy>')])
 return [n for n in tree.iter('node') if n.get('package') in (package,CALLER)]

def external_ui(old,package):
 # The historical ui() intentionally returns only the TV package. This
 # roundtrip also owns a separate permissionless caller, never other apps.
 for _ in range(3):
  path='/data/local/tmp/tv598-caller-'+str(time.monotonic_ns())+'.xml'
  try:
   old['shell']('uiautomator','dump',path,timeout=20,check=False)
   result=old['shell']('cat',path,check=False).stdout
  finally:old['shell']('rm','-f',path,check=False)
  nodes=allowed_nodes(result,package)
  if nodes:return nodes
  time.sleep(.6)
 raise AssertionError('EXTERNAL_OWNED_UI_UNAVAILABLE')

def run(old,a,package,clip,case,phase,images,M):
 report=case['external_return']={'state':'STARTED','requests':[],'scope':'two different ordinary external VIEW/result requests, real TV frames/progress and normal Back returns observed position; not outbound third-party player, forced late callback or process-death acceptance'}
 media=runpy.run_path(str(Path(__file__).with_name('android-background-ui.py')))['media']
 with http.server.ThreadingHTTPServer(('127.0.0.1',0),M['Media']) as server:
  server.files={'/caller-one.mp4':clip,'/caller-two.mp4':clip};server.hits=set();port='tcp:'+str(server.server_port);origin='http://127.0.0.1:'+str(server.server_port)
  old['adb']('reverse','--no-rebind',port,port);threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   for number,start in [('one',12000),('two',24000)]:
    row={'id':number,'state':'STARTED','stage':'CALLER_READY'};report['requests'].append(row)
    old['shell']('am','force-stop',CALLER)
    old['shell']('am','start','-W','-n',CALLER+'/.ExternalCaller','-d',origin+'/caller-'+number+'.mp4')
    old['wait'](lambda:caller_status(external_ui(old,package))=='READY','EXTERNAL_CALLER_READY',10)
    nodes=[n for n in external_ui(old,package) if n.get('package')==CALLER and n.get('content-desc')=='TV598 open authored clip' and n.get('class')=='android.widget.Button' and n.get('enabled')=='true' and n.get('clickable')=='true']
    row['caller_button_count']=len(nodes);assert len(nodes)==1,'EXTERNAL_CALLER_BUTTON'
    row['stage']='TV_PLAYBACK';old['tap'](nodes[0]);title='Authored Caller '+number.title();path='/caller-'+number+'.mp4'
    def playing():
     if not old['focus']('VideoActivity') or path not in server.hits:return False
     try:m=media(old,package)
     except AssertionError as pending:
      if str(pending) not in ('BACKGROUND_SESSION_UNPARSEABLE','BACKGROUND_SNAPSHOT_TIMING_MISSING'):raise
      row['readiness_pending']=str(pending);return False
     return m is not None and m.state==3 and m.position>=start and m.label.split(',')[0].strip()==title
    old['wait'](playing,'EXTERNAL_CORRECT_MEDIA',35);pid=old['shell']('pidof',package);assert pid.isdecimal(),'EXTERNAL_PRODUCT_PID'
    time.sleep(6);before=media(old,package);p=M['picture'](a.sdk,images,case['engine_setting']+'-caller-'+number+'-early');time.sleep(3)
    after=media(old,package);q=M['picture'](a.sdk,images,case['engine_setting']+'-caller-'+number+'-late');changed=sum(abs(x-y)>=12 for x,y in zip(p,q));assert changed>500 and after.position>before.position+1000,'EXTERNAL_REAL_PROGRESS'
    old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'EXTERNAL_PAUSE',10);paused=old['media_state']()[1]
    row['playing']={'input_position_ms':start,'observed_positions_ms':[before.position,after.position],'paused_ms':paused,'changed_sample_bytes':changed,'title':title,'path':path}
    row['stage']='NORMAL_RETURN'
    for _ in range(4):
     status=caller_status(external_ui(old,package))
     if status is not None and status.startswith('RETURNED '):break
     assert old['focus']('VideoActivity'),'EXTERNAL_RETURN_SCREEN_OWNER';old['key']('BACK');time.sleep(1)
    else:raise AssertionError('EXTERNAL_RETURN_NOT_DELIVERED')
    match=re.fullmatch(r'RETURNED ([0-9]{1,10}) user',status);assert match is not None,'EXTERNAL_RETURN_BAD_RESULT';returned=int(match[1]);assert abs(returned-paused)<=2000 and returned>=start,'EXTERNAL_RETURN_WRONG_POSITION'
    assert old['shell']('pidof',package)==pid,'EXTERNAL_RETURN_PRODUCT_RESTARTED'
    row.update(state='PASS',returned_position_ms=returned,normal_user_exit=True);phase('FIRST_EXTERNAL_RETURN' if number=='one' else 'SECOND_EXTERNAL_RETURN')
   report['state']='PASS';return {'state':'PASS','scope':report['scope']}
  finally:server.shutdown();old['adb']('reverse','--remove',port,check=False)
