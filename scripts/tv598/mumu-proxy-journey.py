#!/usr/bin/env python3
"""Actual original-APK live proxy journey with an isolated, owned loopback node.
The test server cannot forward to the Internet. Its one synthetic public-IP
label maps only to our loopback authored clip; all other destinations drop.
No production node, secret, TLS exception or Android core substitution.
"""
import ast,contextlib,hashlib,http.server,json,os,re,runpy,socket,subprocess as sp,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
M=runpy.run_path(str(Path(__file__).with_name('android-media-test.py')))
V=runpy.run_path(str(Path(__file__).with_name('android-vod-playback.py')))
P=M['PACKAGE'];LABEL='93.184.216.34';UUID='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'

def fixture_config(node_port,media_port):
 assert type(node_port) is type(media_port) is int and 1024<=node_port<=65535 and 1024<=media_port<=65535 and node_port!=media_port
 return {'log':{'loglevel':'warning'},'inbounds':[{'tag':'owned-node','listen':'127.0.0.1','port':node_port,'protocol':'vless','settings':{'clients':[{'id':UUID}],'decryption':'none'},'streamSettings':{'network':'raw','security':'none'}}],
  'outbounds':[{'tag':'drop','protocol':'blackhole'},{'tag':'authored-media','protocol':'freedom','settings':{'redirect':'127.0.0.1:'+str(media_port),'finalRules':[{'action':'allow','network':'tcp','ip':['127.0.0.1/32'],'port':str(media_port)},{'action':'block','delay':'0'}]}}],
  'routing':{'domainStrategy':'AsIs','rules':[{'type':'field','inboundTag':['owned-node'],'ip':[LABEL+'/32'],'port':'80','network':'tcp','outboundTag':'authored-media'}]}}

def free_port():
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));return sock.getsockname()[1]

def png_sample(reference,png):
 helper=reference/'scripts/media-source/a06-wallpaper/wall-visible.py'
 assert hashlib.sha256(helper.read_bytes()).hexdigest()=='3319987f8553f69010b224f774fac076a69e041170d59ddb05e36c93ca53a7aa'
 p=runpy.run_path(str(helper));w,h,d,raw=p['rgb_rows'](png)
 assert 960<=w<=1920 and 540<=h<=1080 and w>h,'PROXY_FRAME_GEOMETRY'
 # Same160x90 center-half sample grid and thresholds at the observed landscape
 # geometry. At1280x720 this is byte-for-byte the prior320:960,180:540 grid.
 xs=[w//4+(i*w)//320 for i in range(160)]
 ys={h//4+(j*h)//180 for j in range(90)}
 assert len(set(xs))==160 and len(ys)==90,'PROXY_SAMPLE_GRID'
 n=w*d;prev=bytearray(n);sample=bytearray()
 for y in range(max(ys)+1):
  base=y*(n+1);kind=raw[base];row=bytearray(raw[base+1:base+1+n])
  if kind==1:
   for k in range(d,n):row[k]=(row[k]+row[k-d])&255
  elif kind==2:
   for k in range(n):row[k]=(row[k]+prev[k])&255
  elif kind==3:
   for k in range(n):row[k]=(row[k]+(((row[k-d] if k>=d else 0)+prev[k])>>1))&255
  elif kind==4:
   for k in range(n):row[k]=(row[k]+p['paeth'](row[k-d] if k>=d else 0,prev[k],prev[k-d] if k>=d else 0))&255
  prev=row
  if y in ys:
   for x in xs:
    if d==4:assert row[x*d+3]>=250,'PROXY_FRAME_ALPHA'
    sample.extend(row[x*d:x*d+3])
 assert len(sample)==160*90*3 and max(sample)-min(sample)>100,'PROXY_FRAME_BLANK'
 return (w,h),sample

def run(old,reference,out,abi,record,save,direct_control=False):
 row={'state':'STARTED','scope':'Original APK, normal saved custom group and Home Live. Two proxied authored stations then an unmatched direct station. Local VLESS/raw fixture only, no Internet forwarding, certificate/latency/DNS/other-protocol or Hisense claim.','cases':[]}
 if direct_control:row['scope']='Fresh original APK settings with no node or rules saved. Three ordinary direct loopback stations provide a no-Xray comparison for generic media-key injection versus visible controls. No Internet or private data.'
 record['direct_key_control'if direct_control else'live_proxy']=row;save();out.mkdir(exist_ok=False)
 def core_state():
  service='TvXrayService'in old['shell']('dumpsys','activity','services',P)
  result=old['shell']('pidof',P+':fingmi_xray',check=False)
  if result.returncode==1 and not result.stdout.strip():return service,set()
  pid=result.stdout.strip();assert result.returncode==0 and pid.isdecimal(),'PROXY_CORE_PID'
  native_matches=set();observed={};worker_name='fingmi-owned-core'
  for column in ('NAME','CMD'):
   result=old['shell']('ps','-A','-T','-o','PID,TID,'+column,check=False)
   assert result.returncode==0 and re.search(r'(?m)^\s*PID\s+TID\s+'+column+r'\s*$',result.stdout),'PROXY_THREAD_FORMAT'
   rows=[line.split()for line in result.stdout.splitlines()if line.split()[:1]==[pid]]
   observed[column]=rows
   for fields in rows:
    if len(fields)==3 and fields[1].isdecimal()and fields[2]in(worker_name,worker_name[:15],worker_name[-15:]):native_matches.add((pid,fields[1]))
  # Go's native threads inherit the creating thread's Linux name. Count the
  # actual Java HandlerThread using read-only JDWP, never every same-name OS task.
  managed=runpy.run_path(str(Path(__file__).with_name('mumu-jdwp-threads.py')))['snapshot'](old,pid)
  assert all(t['suspended']==0 for t in managed['core_threads']),'PROXY_CORE_THREAD_SUSPENDED'
  matches={(pid,t['object_id'])for t in managed['core_threads']if t['status']!=0}
  row.setdefault('core_observations',[]).append({'pid':pid,'service':service,'workers':[list(x)for x in sorted(matches)],'native_same_name_tasks':[list(x)for x in sorted(native_matches)],'managed_threads':managed,'own_thread_columns':observed})
  row['core_observations']=row['core_observations'][-18:];save()
  return service,matches
 old['core_state']=core_state
 def live_navigation(pid,station):
  def snapshot():
   assert old['focus']('LiveActivity')and old['shell']('pidof',P)==pid,'PROXY_NAV_OWNER_CHANGED'
   nodes=[n for n in old['ui']()if n.get('package')==P]
   assert not any(n.get('resource-id')in[P+':id/'+v for v in('control','recycler','channel')]for n in nodes),'PROXY_NAV_PANELS_VISIBLE'
   videos=[n for n in nodes if n.get('resource-id')==P+':id/video'];assert len(videos)==1,'PROXY_NAV_VIDEO_UNIQUE'
   rectangles=[old['bounds'](n)for n in nodes if n.get('bounds')]
   root=max(rectangles,key=lambda b:(b[2]-b[0])*(b[3]-b[1]))
   assert root[:2]==[0,0]and 960<=root[2]<=1920 and 540<=root[3]<=1080 and root[2]>root[3]and old['bounds'](videos[0])==root,'PROXY_NAV_NOT_FULLSCREEN'
   focus=[(n.get('resource-id'),n.get('class'),n.get('bounds'))for n in nodes if n.get('focused')=='true'and n.get('enabled')=='true']
   return root,focus
  snapshot();old['key']('TAB');first=snapshot();second=snapshot()
  assert first==second and len(first[1])==1,'PROXY_NAV_FOCUS_NOT_STABLE'
  assert (sample:=station_sample())is not None and sample[:2]==(station,3),'PROXY_NAV_STATION_CHANGED'
  case.setdefault('navigation',[]).append({'from':station,'video_root_bounds':first[0],'ordinary_tab_focus_stable':True});save()
 exe=Path(os.environ['TV598_MUMU_FIXTURE']);meta=json.loads(exe.with_name('INPUT.json').read_text(encoding='utf-8-sig'))
 assert meta['state']=='OWN_TEMPORARY_SERVER_NOT_ANDROID_CORE' and hashlib.file_digest(exe.open('rb'),'sha256').hexdigest()==meta['sha256'],'FIXTURE_BINARY_IDENTITY'
 row['fixture_build']={k:meta[k] for k in ('state','toolchain','source','lockedVersion','sha256')}
 clip=reference/'scripts/media-source/fixtures/tv593-ordinary-speed-clock.mp4'
 assert hashlib.sha256(clip.read_bytes()).hexdigest()=='53cb420b722426303bf5b0a625c94509b9bd253b4ce2e3ef0d402d7815556c1b','PROXY_AUTHORED_FIXTURE'
 row['media_sha256']=hashlib.sha256(clip.read_bytes()).hexdigest()
 tree=ast.parse((reference/'scripts/media-source/tv-emulator-test.py').read_text(encoding='utf-8'))
 names={'select_playlist','media_state','exit_player'}
 definitions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names];assert len(definitions)==len(names)
 exec(compile(ast.Module(body=definitions,type_ignores=[]),'pinned-ordinary-proxy-navigation','exec'),old)
 def station_sample():
  sessions=[part for part in re.split(r'(?m)^\s*package=',old['shell']('dumpsys','media_session'))[1:] if part.splitlines() and part.splitlines()[0].strip()==P]
  if len(sessions)!=1:return None
  titles=re.findall(r'(?m)^[ \t]*metadata:[ \t]*(?:[^\n]*?,[ \t]*)?description=Fixture([012])(?:,|[ \t]*$)',sessions[0])
  states=re.findall(r'(?m)^\s*state=PlaybackState \{state=(?:[A-Z_]+\()?(\d+)\)?,\s*position=(-?\d+)',sessions[0])
  return (titles[0],*map(int,states[0])) if len(titles)==len(states)==1 else None
 old['d07_session']=station_sample
 def screenshot(label):
  data=sp.run([str(Path(os.environ['TV598_MUMU_ADB'])),'-s',os.environ['TV598_MUMU_SERIAL'],'exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,timeout=30,check=True).stdout
  # Preserve original pixels even when shape validation fails; no image repair.
  (out/(label+'.png')).write_bytes(data)
  geometry,samples=png_sample(reference,data)
  case.setdefault('captures',[]).append({'file':label+'.png','width':geometry[0],'height':geometry[1],'sha256':hashlib.sha256(data).hexdigest()});save()
  return samples
 for engine in ('EXO','MPV'):
  case={'engine':engine,'state':'STARTED','stations':[],'worker_checks':[]};row['cases'].append(case);save()
  assert old['shell']('pm','clear',P)=='Success','PROXY_DISPOSABLE_APP_RESET'
  old['shell']('cmd','appops','set',P,'MANAGE_EXTERNAL_STORAGE','allow')
  permission=old['shell']('cmd','appops','get',P,'MANAGE_EXTERNAL_STORAGE')
  assert re.search(r'MANAGE_EXTERNAL_STORAGE: allow\b',permission),'PROXY_STORAGE_PERMISSION_NOT_CONFIRMED'
  M['engine'](old,engine)
  with http.server.ThreadingHTTPServer(('127.0.0.1',0),M['Media']) as media, http.server.ThreadingHTTPServer(('127.0.0.1',0),M['Media']) as config:
   media.files={'/proxy0.mp4':clip.read_bytes(),'/proxy1.mp4':clip.read_bytes()};media.hits=set();config.hits=set()
   origin='http://127.0.0.1:'+str(config.server_port)
   config.files={'/direct.mp4':clip.read_bytes(),'/live.m3u':('#EXTM3U\n'+''.join(f'#EXTINF:-1 group-title="ProxyLab",Fixture{i}\nhttp://{LABEL}/proxy{i}.mp4\n' for i in range(2))+f'#EXTINF:-1 group-title="DirectLab",Fixture2\n{origin}/direct.mp4\n').encode()}
   if direct_control:
    config.files.update({'/direct'+str(i)+'.mp4':clip.read_bytes()for i in range(3)})
    config.files['/live.m3u']=('#EXTM3U\n'+''.join(f'#EXTINF:-1 group-title="DirectLab",Fixture{i}\n{origin}/direct{i}.mp4\n'for i in range(3))).encode()
   node=free_port();cfg=out/(engine+'-server.json');cfg.write_text(json.dumps(fixture_config(node,media.server_port),indent=2)+'\n')
   check=sp.run([str(exe),'run','-test','-config',str(cfg)],stdout=sp.PIPE,stderr=sp.STDOUT,timeout=30)
   assert check.returncode==0,'OWNED_NODE_CONFIGURATION_REJECTED'
   ports=['tcp:'+str(node),'tcp:'+str(config.server_port)];proc=None
   for server in (media,config):threading.Thread(target=server.serve_forever,daemon=True).start()
   try:
    for port in ports:old['adb']('reverse','--no-rebind',port,port)
    with (out/(engine+'-node.log')).open('wb') as log:
     proc=sp.Popen([str(exe),'run','-config',str(cfg)],stdout=log,stderr=sp.STDOUT)
     def listening():
      assert proc.poll() is None,'OWNED_NODE_EXITED'
      try:
       with socket.create_connection(('127.0.0.1',node),.3):return True
      except OSError:return False
     old['wait'](listening,'OWNED_NODE_NOT_LISTENING',15)
     if not direct_control:
      old['settings']();old['editor']();old['field'](0,f'vless://{UUID}@127.0.0.1:{node}?encryption=none&security=none&type=tcp')
      old['key']('TAB','TAB');old['find']('PROXY_GROUP_FIELD',lambda n:n.get('class')=='android.widget.EditText' and n.get('focused')=='true' and n.get('password')=='false')
      old['shell']('input','text','ProxyLab');before=old['shell']('pidof',P)
      old['draft_result'](before,'SAVE',old['text']('SAVE','儲存'),'SAVED','已儲存；尚未驗證實際播放。',5)
      old['tap'](old['text']('CLOSE','關閉'));old['key']('BACK');old['wait'](lambda:old['focus']('HomeActivity'),'PROXY_SAVED_BACK_HOME')
     old['select_playlist'](origin,config);pid=old['shell']('pidof',P)
     def owner():return old['focus']('LiveActivity') and old['shell']('pidof',P)==pid
     for number in ('0','1','2'):
      if number!='0':
       live_navigation(pid,str(int(number)-1));answer=old['shell']('input','dpad','keyevent','KEYCODE_DPAD_DOWN',check=False,timeout=6)
       assert answer.returncode==0 and not answer.stdout.strip(),'PROXY_SWITCH_KEY'
      proxied=not direct_control and number!='2'
      path=('/direct'+number+'.mp4')if direct_control else('/proxy'+number+'.mp4'if proxied else'/direct.mp4');hits=media.hits if proxied else config.hits
      old['wait'](lambda:owner() and path in hits and (s:=station_sample()) is not None and s[:2]==(number,3),'PROXY_STATION_NOT_PLAYING',45)
      observation={'number':number,'state':'REQUEST_AND_PLAY_STATE_OBSERVED','requested_path':path,'route':'owned-vless-node'if proxied else'direct-loopback'};case['stations'].append(observation);save()
      time.sleep(7);first=station_sample();pixels=screenshot(engine+'-'+number+'-early');time.sleep(3)
      old['wait'](lambda:owner() and (s:=station_sample()) is not None and s[:2]==(number,3) and s[2]>first[2]+1000,'PROXY_TIME_NOT_ADVANCING',12)
      last=station_sample();later=screenshot(engine+'-'+number+'-late');changed=sum(abs(x-y)>=12 for x,y in zip(pixels,later));assert changed>500,'PROXY_FRAMES_NOT_MOVING'
      observation.update(position_ms=[first[2],last[2]],changed_sample_bytes=changed);save()
      # A read-only observer failure must not discard independent later route,
      # station, pause/resume and ordinary-exit evidence. Keep the worker check
      # failed and require it separately for a full case PASS.
      worker={'station':number,'state':'STARTED'};case['worker_checks'].append(worker);save()
      try:
       service,workers=old['core_state']()
       if proxied:assert service and len(workers)==1,'PROXY_OWNED_WORKER_MISSING'
       else:old['wait'](old['core_stopped'],'PROXY_WORKER_NOT_STOPPED_FOR_DIRECT',12)
       worker.update(state='PASS',owned_core_active=proxied)
      except Exception as error:
       worker.update(state='FAIL',failure=str(error) if re.fullmatch('[A-Z0-9_]{1,120}',str(error)) else type(error).__name__)
      observation.update(state='PASS_MEDIA_ROUTE_ONLY',position_ms=[first[2],last[2]],changed_sample_bytes=changed);save()
     # Preserve the vendor system-key outcome independently; the previous run
     # did not pause here. Exercise the original visible Play/Pause control,
     # not a hidden API or a test-injected player method, to finish the journey.
     before_key=station_sample();assert before_key is not None and before_key[:2]==('2',3),'PROXY_BEFORE_KEY_OWNER'
     old['key']('MEDIA_PAUSE');time.sleep(2);after_key=station_sample()
     case['system_media_pause_key']={'before':before_key,'after':after_key,'state':'PAUSED'if after_key is not None and after_key[:2]==('2',2)else'NOT_OBSERVED_PAUSED','scope':'Separate vendor key observation, not substituted with a visible-button pass.'};save()
     assert after_key is not None and after_key[0]=='2'and after_key[1]in(2,3)and owner(),'PROXY_AFTER_KEY_OWNER'
     def visible_action(operation):
      assert owner()and(current:=station_sample())is not None and current[0]=='2','PROXY_UI_DRIVER_OWNER'
      result=old['shell']('am','instrument','-w','-r','-e','operation',operation,'org.fingmi.tv598mumulivecontrols/.MumuLiveControls',check=False,timeout=25)
      case.setdefault('ui_driver_observations',[]).append({'operation':operation,'exit':result.returncode,'labels':re.findall(r'(?:TV598_LIVE_CONTROL|stage|operation)=[A-Za-z_]+',result.stdout)});save()
      assert result.returncode==0 and 'TV598_LIVE_CONTROL=ORDINARY_EVENT_SENT'in result.stdout and re.search(r'INSTRUMENTATION_CODE: 0\b',result.stdout),'PROXY_VISIBLE_DRIVER_'+operation.upper()
      case.setdefault('ordinary_ui_actions',[]).append({'operation':operation,'state':'PAIRED_PUBLIC_UI_EVENT_SENT_NOT_PLAYER_STATE_ASSERTION'});save()
     def button(expected):visible_action('pause'if '暫停'in expected else'play')
     play={'播放','Play','PLAY'};pause={'暫停','暂停','Pause','PAUSE'}
     if after_key[1]==2:
      button(play);old['wait'](lambda:(x:=station_sample())is not None and x[:2]==('2',3),'PROXY_KEY_PAUSE_RECOVERY',10)
     button(pause);old['wait'](lambda:owner()and(x:=station_sample())is not None and x[:2]==('2',2),'PROXY_VISIBLE_PAUSE',10)
     paused=station_sample();time.sleep(2);stable=station_sample()
     assert stable is not None and stable[:2]==('2',2)and abs(stable[2]-paused[2])<600,'PROXY_VISIBLE_PAUSE_NOT_STABLE'
     case['visible_control']={'state':'PAUSED_STABLY','pause_samples':[paused,stable]};save()
     button(play);old['wait'](lambda:owner()and(x:=station_sample())is not None and x[:2]==('2',3),'PROXY_VISIBLE_RESUME',10)
     started=station_sample();time.sleep(2);continued=station_sample()
     assert continued is not None and continued[:2]==('2',3)and continued[2]>started[2]+700,'PROXY_VISIBLE_RESUME_NO_PROGRESS'
     case['visible_control'].update(state='PASS',resume_samples=[started,continued]);save()
     for _ in range(5):
      if old['focus']('HomeActivity'):break
      assert old['focus']('LiveActivity'),'PROXY_EXIT_OWNER'
      answer=old['shell']('am','instrument','-w','-r','-e','operation','back','org.fingmi.tv598mumulivecontrols/.MumuLiveControls',check=False,timeout=25)
      assert answer.returncode==0 and 'TV598_LIVE_CONTROL=ORDINARY_EVENT_SENT'in answer.stdout and re.search(r'INSTRUMENTATION_CODE: 0\b',answer.stdout),'PROXY_EXIT_REMOTE_EVENT'
     old['wait'](lambda:old['focus']('HomeActivity'),'PROXY_NORMAL_HOME_RETURN',10)
     old['wait'](lambda:old['media_state']()[0]!=3 and old['core_stopped'](),'PROXY_EXIT_NOT_STOPPED',12)
     case['normal_exit']='PASS';save()
     assert len(case['worker_checks'])==3 and all(x['state']=='PASS'for x in case['worker_checks']),'PROXY_WORKER_OBSERVATION_INCOMPLETE'
     case['state']='PASS';save()
   except Exception as error:
    case.update(state='FAIL',failure=str(error) if re.fullmatch('[A-Z0-9_]{1,120}',str(error)) else type(error).__name__);save()
    try:
     case['failure_session']=station_sample();case['failure_own_controls']=[{k:n.get(k)for k in('resource-id','class','bounds','enabled','focused','clickable')}for n in old['ui']()if n.get('package')==P];save()
    except Exception:pass
   finally:
    stopped=old['shell']('am','force-stop',P,check=False).returncode==0
    removed=[old['adb']('reverse','--remove',port,check=False).returncode==0 for port in ports]
    if proc is not None:
     proc.terminate()
     try:proc.wait(timeout=10)
     except sp.TimeoutExpired:proc.kill();proc.wait(timeout=10)
    media.shutdown();config.shutdown();case['cleanup']=stopped and all(removed) and (proc is None or proc.poll() is not None);save()
 row['state']='PASS' if len(row['cases'])==2 and all(c['state']=='PASS' and c['cleanup'] for c in row['cases']) else 'INCOMPLETE';save()
