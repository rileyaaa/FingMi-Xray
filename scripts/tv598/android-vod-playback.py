#!/usr/bin/env python3
"""Current APK normal settings -> home catalog -> detail -> real playback.

Uses only our generated test pattern/tone, exact pinned historical navigation,
and disposable test app. Detail controls and explicit episode choice remain
separate from collection/history, automatic episode advance and proxy claims.
"""
import argparse,ast,http.server,json,os,re,runpy,socket,subprocess as sp,tempfile,threading,time
from pathlib import Path
M=runpy.run_path(str(Path(__file__).with_name('android-media-test.py')))
E=M['ENTRY'];P=M['PACKAGE'];C=runpy.run_path(str(Path(__file__).with_name('android-catalog-ui.py')))

def live_navigation(old,package,pid,station="0"):
 # Leaving touch mode is a normal keyboard action, not a hidden channel hook.
 # Never prime focus with a channel key: exactly one DPAD_DOWN follows later.
 def snapshot():
  assert old['focus']('LiveActivity') and old['shell']('pidof',package)==pid,'LIVE_NAV_OWNER_CHANGED'
  nodes=old['ui']()
  owned=[n for n in nodes if n.get('package')==package]
  assert not any(n.get('resource-id') in [package+':id/'+i for i in ('control','recycler','channel')] for n in owned),'LIVE_NAV_PANELS_VISIBLE'
  videos=[n for n in owned if n.get('resource-id')==package+':id/video']
  assert len(videos)==1 and old['bounds'](videos[0])==[0,0,1280,720],'LIVE_NAV_NOT_FULLSCREEN'
  focused=[n for n in owned if n.get('focused')=='true' and n.get('enabled')=='true']
  return [(n.get('resource-id'),n.get('class'),n.get('bounds')) for n in focused]
 snapshot();old['key']('TAB')
 first=snapshot();second=snapshot()
 assert len(first)==1 and first==second,'LIVE_NAV_FOCUS_NOT_STABLE'
 assert (sample:=old['d07_session']()) is not None and sample[:2]==(station,3),'LIVE_NAV_STATION_CHANGED'
 return {'state':'PASS','scope':'ordinary TAB leaves touch mode; same fullscreen owner and stable input focus; no channel key used'}

def live_case(old,a,images,clip,engine,case,phase):
 # Reuse only two inspected ordinary helpers from the already hash-pinned driver.
 tree=ast.parse((a.reference/'scripts/media-source/tv-emulator-test.py').read_text())
 definitions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'select_playlist','d07_session'}]
 assert len(definitions)==2
 exec(compile(ast.Module(body=definitions,type_ignores=[]),'pinned-live-navigation','exec'),old)
 class GuideMedia(M['Media']):
  def send_header(self,key,value):
   if key.lower()=='content-type' and a.journey=='catchup' and self.path.startswith('/clip'):value='video/mp4'
   if key.lower()=='content-type':value={'.xml':'application/xml','.png':'image/png'}.get(Path(self.path).suffix,value)
   super().send_header(key,value)
  def serve(self,body):
   if self.path=='/bad-http.txt' and a.journey=='live-source':
    payload=self.server.files[self.path];self.send_response(503);self.send_header('Content-Length',str(len(payload)));self.end_headers()
    if body:self.wfile.write(payload);self.wfile.flush();self.server.rejected_bodies.add(self.path)
    return
   if body and self.path=='/atlas-guide.xml':self.server.guide_requests+=1
   super().serve(body)
   if body and a.journey=='live-source' and self.path in self.server.rejected_paths and self.path in self.server.hits:self.server.rejected_bodies.add(self.path)
   if body and self.headers.get('Range') is None and self.path in self.server.hits:
    self.server.guide_bodies.add(self.path)
 with http.server.ThreadingHTTPServer(('127.0.0.1',0),GuideMedia) as server:
  origin='http://127.0.0.1:'+str(server.server_port)
  server.files={'/clip0.mp4':clip,'/clip1.mp4':clip}
  server.files['/live.m3u']=('#EXTM3U\n'+''.join(f'#EXTINF:-1 group-title="Lab",Fixture{i}\n{origin}/clip{i}.mp4\n' for i in range(2))).encode()
  server.guide_requests=0;server.guide_bodies=set()
  if a.journey=='live-library':
   server.files=runpy.run_path(str(Path(__file__).with_name('android-live-library-ui.py')))['fixture'](origin,clip)
  if a.journey=='live-source':
   failures=runpy.run_path(str(Path(__file__).with_name('android-live-source-ui.py')))['rejected_sources']()
   server.files.update(failures);server.rejected_paths=set(failures);server.rejected_bodies=set()
  if a.journey=='catchup':
   catchup=runpy.run_path(str(Path(__file__).with_name('android-catchup-ui.py')))
   server.files,catchup_expected=catchup['assets'](a.reference,old,origin,clip)
  if a.journey=='guide':
   guide=runpy.run_path(str(Path(__file__).with_name('android-guide-ui.py')))
   server.files,intervals=guide['assets'](a.reference,old,origin,clip)
  server.hits=set();port='tcp:'+str(server.server_port);old['adb']('reverse','--no-rebind',port,port)
  threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   old['select_playlist'](origin,server);phase('NORMAL_LIVE_IMPORT')
   pid=old['shell']('pidof',P);assert pid.isdecimal(),'LIVE_PROCESS_UNVERIFIED'
   def owner():return old['focus']('LiveActivity') and old['shell']('pidof',P)==pid
   case['stations']=[]
   for number in ('0','1'):
    if number=='1':
     assert owner(),'LIVE_ACTIVITY_LOST'
     case['navigation']=live_navigation(old,P,pid)
     server.hits.clear()
     answer=old['shell']('input','dpad','keyevent','KEYCODE_DPAD_DOWN',check=False,timeout=6)
     assert answer.returncode==0 and not answer.stdout.strip(),'LIVE_CHANNEL_KEY_REFUSED'
    path=catchup_expected['live'][number] if a.journey=='catchup' else '/clip'+number+'.mp4'
    def playing():
     sample=old['d07_session']()
     case['last_station_observation']={'expected':number,'sample':list(sample) if sample is not None else None,'requests':[p for p in ('/clip0.mp4','/clip1.mp4') if p in server.hits],'owner_current':owner()}
     return owner() and path in server.hits and sample is not None and sample[:2]==(number,3)
    old['wait'](playing,'LIVE_STATION_NOT_PLAYING',35)
    # Let the ordinary transient channel/control overlay fade; no product hook.
    time.sleep(7)
    first=old['d07_session']();assert first is not None and first[:2]==(number,3),'LIVE_SESSION_OWNER'
    p1=M['picture'](a.sdk,images,engine+'-live'+number+'-early');time.sleep(3)
    def progressing():
     return owner() and (n:=old['d07_session']()) is not None and n[:2]==(number,3) and n[2]>first[2]+1000
    old['wait'](progressing,'LIVE_PROGRESS_NOT_WITNESSED',12)
    last=old['d07_session']();p2=M['picture'](a.sdk,images,engine+'-live'+number+'-late')
    changed=sum(abs(x-y)>=12 for x,y in zip(p1,p2));assert changed>500,'LIVE_FRAMES_NOT_CHANGING'
    case['stations'].append({'number':number,'path':path,'position_ms':[first[2],last[2]],'changed_sample_bytes':changed})
    phase('FIRST_CHANNEL_PLAYING' if number=='0' else 'REMOTE_SWITCH_PLAYING')
    if a.journey=='guide':
     witness={'state':'STARTED','station':number};case.setdefault('guides',[]).append(witness)
     guide['run'](old,P,pid,number,intervals,server,live_navigation,witness);phase('ORDINARY_GUIDE_ROWS_AND_REOPEN')
   if a.journey=='live-library':
    runpy.run_path(str(Path(__file__).with_name('android-live-library-ui.py')))['run'](old,a,P,server,case,phase,images,M['picture'])
   if a.journey=='live-source':
    runpy.run_path(str(Path(__file__).with_name('android-live-source-ui.py')))['run'](old,a,P,server,origin,case,phase,images,M['picture'])
   if a.journey=='catchup':
    catchup['run'](old,a,P,pid,server,catchup_expected,live_navigation,case,images,M['picture']);phase('NORMAL_PROGRAMME_REPLAY_AND_RETURN')
   old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'LIVE_PAUSE',10)
   paused=old['media_state']()[1];time.sleep(2);assert abs(old['media_state']()[1]-paused)<600,'LIVE_PAUSED_PROGRESS_MOVED'
   old['key']('MEDIA_PLAY');old['wait'](lambda:old['media_state']()[0]==3,'LIVE_RESUME',10)
   old['exit_player'](a.abi,engine+'_NORMAL_LIVE');phase('NORMAL_LIVE_EXIT')
   return {'state':'PASS','scope':'normal M3U import and Home Live; two matching station titles/real requests/changing frames/advancing time, one actual D-pad channel switch, pause/resume/exit; separate catchup_ui evidence when present, otherwise no catch-up claim; no rapid switching, proxy or physical TV claim'}
  finally:server.shutdown();old['adb']('reverse','--remove',port,check=False)


def run(a):
 assert os.getuid()!=0 and Path('/dev/kvm').is_char_device()
 env=json.loads((a.root/'environment.json').read_text())
 assert os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
 old=M['helpers'](a.reference);old['sdk_tools'](a.root,a.sdk)
 receipt=json.loads((a.pair/'APK_MANIFEST.json').read_text())
 assert receipt['source_commit']==a.source and receipt['package']==P
 inputs=json.loads((a.root/'MEDIA_INPUTS.json').read_text());clips=[]
 for name in ('clip.mp4','tracks.mkv'):
  p=a.root/'synthetic-media'/name;stamp=inputs['files'][name]
  assert p.stat().st_size==stamp['size'] and M['digest'](p)==stamp['sha256'];clips.append(p.read_bytes())
 output=a.root/(a.journey+'-results');output.mkdir(exist_ok=False)
 report={'source_commit':a.source,'package':P,'environment':'API30 translated, not physical TV','results':[]}
 def save():(output/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
 proc=None;caller_owned=False;live_driver_owned=False;save()
 try:
  old['adb']('start-server');assert old['adb']('devices').strip()=='List of devices attached'
  with (output/'emulator.log').open('w') as log:
   proc=sp.Popen([str(a.sdk/'emulator/emulator'),'-avd',env.get('avd',M['AVD']),'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
  old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240)
  report['observed_device']=E['verify_device'](old,30,a.reference);save()
  if a.journey=='live-library':
   helper=a.root/'live-library-automation/automation.apk';stamp=json.loads(helper.with_name('INPUT.json').read_text())
   assert stamp['package']=='org.fingmi.tv598liveautomation' and M['digest'](helper)==stamp['sha256'],'LIVE_DRIVER_IDENTITY'
   assert old['shell']('pm','path',stamp['package'],check=False).stdout.strip()=='','LIVE_DRIVER_ALREADY_PRESENT'
   assert 'Success' in old['adb']('install','-t',str(helper)),'LIVE_DRIVER_INSTALL'
   live_driver_owned=True;report['live_driver']=stamp;save()
  if a.journey=='external-return':
   caller=a.root/'external-caller/caller.apk';stamp=json.loads(caller.with_name('INPUT.json').read_text())
   assert stamp['package']=='org.fingmi.tv598caller' and M['digest'](caller)==stamp['sha256'],'EXTERNAL_CALLER_IDENTITY'
   assert old['shell']('pm','path',stamp['package'],check=False).stdout.strip()=='','EXTERNAL_CALLER_ALREADY_PRESENT'
   assert 'Success' in old['adb']('install','-t',str(caller)),'EXTERNAL_CALLER_INSTALL'
   caller_owned=True;report['caller']=stamp;save()
  old['shell']('settings','put','secure','show_ime_with_hard_keyboard','0')
  with tempfile.TemporaryDirectory(prefix='tv598-vod-') as folder:
   C['stage'](a.reference,Path(folder),P);vod=runpy.run_path(str(Path(folder)/'tv-ci-vod.py'))
   for record in receipt['apks']:
    a.abi=record['abi'];row={'abi':a.abi,'cases':[]};report['results'].append(row);save();owned=False
    images=output/a.abi;images.mkdir()
    try:
     E['installed'](old,a.pair/record['file'],record);owned=True
     for engine in (('EXO',) if a.journey in ('guide','library','live-library','live-source') else ('EXO','MPV')):
      # Only the isolated, digest-verified test package is reset between engines.
      assert old['shell']('pm','clear',P)=='Success','VOD_TEST_APP_RESET'
      with vod['catalog_server'](old,*clips) as (origin,journal):
       case={'id':'NORMAL_'+a.journey.upper()+'_PLAYBACK','engine_setting':engine,'state':'STARTED','phases':[]};row['cases'].append(case);save()
       def phase(name):
        assert re.fullmatch('[A-Z_]{1,50}',name)
        case['phases'].append(name);save();print('TV598_'+a.journey.upper()+'_PHASE',a.abi,engine,name,flush=True)
       try:
        M['engine'](old,engine);case['output_setting']=M['output_mode'](old)
        if a.journey=='external-return':case.update(runpy.run_path(str(Path(__file__).with_name('android-external-return-ui.py')))['run'](old,a,P,clips[0],case,phase,images,M))
        elif a.journey in ('live','guide','live-library','live-source','catchup'):case.update(live_case(old,a,images,clips[0],engine,case,phase))
        else:
         owner=vod['show_catalog'](old,origin,journal,phase)
         # Normal detail auto-start, never an explicit component or helper endpoint.
         owner.verify(old,'VOD_DETAIL_OWNER_CHANGED')
         old['wait'](lambda:journal.has(vod['MEDIA'][0]) and old['media_state']()[0]==3,'VOD_FIRST_EPISODE_NOT_PLAYING',45)
         owner.verify(old,'VOD_DETAIL_OWNER_CHANGED')
         old['services']()
         if a.journey=='library':
          case.update(runpy.run_path(str(Path(__file__).with_name('android-library-ui.py')))['run'](old,vod,owner,journal,P,case,phase))
          print('TV598_LIBRARY_CASE',a.abi,case['state'],flush=True);save();continue
         if a.journey=='autonext':
          runpy.run_path(str(Path(__file__).with_name('android-autonext-ui.py')))['run'](old,a,owner,vod,journal,P,case,phase)
          case.update(M['observe_playback'](old,a,images,'NORMAL_AUTONEXT_MKV',engine,case,lambda:[p for p in vod['MEDIA'] if journal.has(p)]))
          case['scope']='Normal first episode natural completion, actual correct second MKV title/request/progress/frames and pause/resume/exit; not canceled preload, changed source or reversed autoadvance.'
          save();continue
         episode=runpy.run_path(str(Path(__file__).with_name('android-episode-ui.py')))
         media=runpy.run_path(str(Path(__file__).with_name('android-background-ui.py')))['media']
         episode['run'](old,vod,owner,journal,P,case,phase,media)
         case.update(M['observe_playback'](old,a,images,'NORMAL_VOD_EPISODE_MKV',engine,case,lambda:[p for p in vod['MEDIA'] if journal.has(p)]))
         case['scope']='normal config, Home catalog, category/card, detail, four order/direction transitions and explicit episode-two MKV selection, actual requests/title/moving frames/time/pause/resume/exit; no automatic next episode, collection/history, proxy or physical TV claim'
       except Exception as error:
        if a.journey=='live-library':
         try:runpy.run_path(str(Path(__file__).with_name('android-live-library-ui.py')))['diagnose'](old,a,case,P,images)
         except Exception as diagnostic:case['failure_diagnostic']=type(diagnostic).__name__
        if a.journey=='library':
         try:runpy.run_path(str(Path(__file__).with_name('android-library-ui.py')))['diagnose'](old,a,case,P,images)
         except Exception as diagnostic:case['failure_diagnostic']=type(diagnostic).__name__
        case.update(state='FAIL',failure=str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__)
        old['shell']('am','force-stop',P,check=False);old['start']()
       print('TV598_'+a.journey.upper()+'_CASE',a.abi,engine,case['state'],case.get('failure',''),flush=True);save()
    except Exception as error:
     row['failure']=str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__;save()
    finally:
     if owned:row['cleanup']=old['adb']('uninstall',P,check=False).returncode==0
     save()
  assert len(report['results'])==2 and all(r.get('cleanup') and len(r['cases'])==(1 if a.journey in ('guide','library','live-library','live-source') else 2) and all(c['state']=='PASS' for c in r['cases']) for r in report['results']),'VOD_ACCEPTANCE_INCOMPLETE'
 finally:
  if live_driver_owned:report['live_driver_cleanup']=old['adb']('uninstall','org.fingmi.tv598liveautomation',check=False).returncode==0
  if caller_owned:report['caller_cleanup']=old['adb']('uninstall','org.fingmi.tv598caller',check=False).returncode==0
  if proc is not None:
   old['adb']('emu','kill',check=False)
   try:proc.wait(timeout=20)
   except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
  old['adb']('kill-server',check=False);save()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--sdk',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);p.add_argument('--pair',type=Path,required=True);p.add_argument('--source',required=True);p.add_argument('--journey',choices=['vod','live','guide','library','autonext','live-library','live-source','external-return','catchup'],default='vod');run(p.parse_args())
