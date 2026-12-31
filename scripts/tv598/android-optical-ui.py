#!/usr/bin/env python3
"""Original APK playback of an authored clear UDF/M2TS title, never a protected disc."""
import argparse,hashlib,http.server,json,os,re,runpy,socket,subprocess as sp,threading,time,urllib.request,urllib.parse
from pathlib import Path
M=runpy.run_path(str(Path(__file__).with_name('android-media-test.py')));E=M['ENTRY'];P=M['PACKAGE']
def pmt_stream_types(data):
 tables=set()
 for i in range(0,len(data),192):
  p=data[i+4:i+192]
  if len(p)!=188 or p[0]!=0x47 or not p[1]&0x40:continue
  mode=(p[3]>>4)&3
  if mode not in (1,3):continue
  start=4 if mode==1 else 5+p[4]
  if start>=len(p):continue
  payload=p[start:];section=payload[1+payload[0]:]
  if len(section)<12 or section[0]!=2:continue
  size=3+((section[1]&15)<<8|section[2]);assert size<=len(section),'FIXTURE_PMT_MUST_FIT_ONE_PACKET'
  offset=12+((section[10]&15)<<8|section[11]);types=[]
  while offset<size-4:
   assert offset+5<=size-4
   types.append(section[offset]);offset+=5+((section[offset+3]&15)<<8|section[offset+4])
  assert offset==size-4;tables.add(tuple(types))
 assert len(tables)==1,'FIXTURE_SINGLE_PMT_EXPECTED'
 return list(tables.pop())

def fixtures(root):
 folder=root/'optical-fixture';folder.mkdir(exist_ok=False);tree=folder/'tree';stream=tree/'BDMV/STREAM';stream.mkdir(parents=True)
 video=stream/'00000.m2ts'
 plan=json.loads((Path(__file__).resolve().parents[2]/'.ac/tv598-optical-ui.json').read_text());codec=plan.get('fixture_audio','aac');assert codec in ('aac','ac3')
 sp.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-f','lavfi','-i','testsrc2=size=320x180:rate=12','-f','lavfi','-i','sine=frequency=431:sample_rate=48000','-t','60','-map','0:v','-map','1:a','-c:v','libx264','-preset','ultrafast','-threads','2','-g','24','-pix_fmt','yuv420p','-c:a',codec,'-b:a','192k' if codec=='ac3' else '64k','-map_metadata','-1','-mpegts_m2ts_mode','1','-f','mpegts',str(video)],check=True,timeout=120)
 b=video.read_bytes();assert len(b)%192==0 and all(b[i+4]==0x47 and b[i+7]&0xc0==0 for i in range(0,len(b),192)),'AUTHORED_CLEAR_M2TS_PACKETS'
 iso=folder/'clear.iso';sp.run(['genisoimage','-quiet','-udf','-input-charset','utf-8','-V','TV598_CLEAR_FIXTURE','-o',str(iso),str(tree)],check=True,timeout=90)
 assert 257*2048<=iso.stat().st_size<40*1024*1024 and iso.stat().st_size%2048==0
 meta={'state':'AUTHORED_CLEAR_UDF_SINGLE_M2TS_TITLE','scope':'Synthetic moving test pattern and steady tone, no music, external video, encryption, BD-J/menu code, full authored Blu-ray navigation or DVD claim.','duration_seconds':60,'files':{str(p.relative_to(folder)):{'size':p.stat().st_size,'sha256':M['digest'](p)} for p in (video,iso)},'tools':{name:sp.check_output([name,'-version'],stderr=sp.STDOUT,text=True).splitlines()[0] for name in ('ffmpeg','genisoimage')}}
 probe=json.loads(sp.check_output(['ffprobe','-v','error','-show_entries','stream=index,codec_name,codec_type,codec_tag','-of','json',str(video)],text=True));meta['audio_codec']=codec;meta['stream_probe']=probe
 audio=[v for v in probe['streams'] if v.get('codec_type')=='audio'];assert len(audio)==1 and audio[0]['codec_name']==codec
 meta['pmt_stream_types']=pmt_stream_types(b)
 if codec=='ac3':assert audio[0]['codec_tag']=='0x332d4341' and 0x81 in meta['pmt_stream_types'],'AC3_REGISTRATION_AND_PMT_TYPE'
 (root/'OPTICAL_INPUTS.json').write_text(json.dumps(meta,indent=2)+'\n');print('AUTHORED_CLEAR_UDF_READY',iso.stat().st_size,flush=True)

def pause_diagnostics(old,a,images,case):
 # Keep the original failing key assertion. Subsequent ordinary controls only
 # distinguish a key-dispatch problem from an engine that cannot pause.
 d=case['pause_diagnostics']={'scope':'Only original same disposable APK after MEDIA_PAUSE failure; never converts the failing case into a pass'}
 d['focus_is_video']=old['focus']('VideoActivity');d['before']=list(old['media_state']())
 (images/(case['engine_setting']+'-media-session.txt')).write_text(old['shell']('dumpsys','media_session'))
 pid=old['shell']('pidof',P);assert pid.isdecimal(),'OPTICAL_DIAGNOSTIC_PID'
 (images/(case['engine_setting']+'-logcat.txt')).write_text(old['shell']('logcat','-d','--pid='+pid,'-t','1000',check=False).stdout)
 port=old['adb']('forward','tcp:0','tcp:9978').strip();assert port.isdecimal(),'OPTICAL_DIAGNOSTIC_PORT'
 base='http://127.0.0.1:'+port
 def request(path,params=None):
  data=urllib.parse.urlencode(params).encode() if params is not None else None
  req=urllib.request.Request(base+path,data=data,headers={'Origin':base,'Content-Type':'application/x-www-form-urlencoded'})
  with urllib.request.urlopen(req,timeout=8) as response:
   assert response.status==200 and response.geturl()==base+path,'OPTICAL_REMOTE_RESPONSE'
   body=response.read(65537);assert len(body)<=65536;return json.loads(body)
 try:
  info=request('/remote/info');assert info['versionCode']==598 and info['version']=='5.9.8-tv-test','OPTICAL_REMOTE_IDENTITY'
  before=request('/remote');d['remote_before']=before
  assert before.get('active') and re.fullmatch('[a-f0-9]{32}',before.get('mediaKey','')),'OPTICAL_REMOTE_OWNER'
  d['remote_pause_response']=request('/remote',{'type':'pause','key':before['mediaKey']});time.sleep(2)
  d['after_remote_pause']=list(old['media_state']());d['remote_after_pause']=request('/remote')
  if old['media_state']()[0]==2:
   anchor=old['media_state']()[1];time.sleep(2);d['remote_pause_stable']=abs(old['media_state']()[1]-anchor)<600
   request('/remote',{'type':'play','key':before['mediaKey']});time.sleep(2)
  if old['focus']('VideoActivity') and old['media_state']()[0]==3:
   old['key']('DPAD_CENTER');time.sleep(2);d['after_normal_center']=list(old['media_state']())
   if old['media_state']()[0]==2:
    anchor=old['media_state']()[1];time.sleep(2);d['normal_center_pause_stable']=abs(old['media_state']()[1]-anchor)<600
  d['state']='OBSERVED_NOT_ACCEPTANCE'
 finally:d['forward_cleanup']=old['adb']('forward','--remove','tcp:'+port,check=False).returncode==0

def ordinary_pcm_setting(old):
 old['settings']();old['open_option']('player');old['wait'](lambda:old['focus']('SettingPlayerActivity'),'PCM_PLAYER_SETTINGS')
 old['open_option']('output');old['wait'](lambda:old['focus']('SettingOutputActivity'),'PCM_OUTPUT_SETTINGS')
 before=old['ident']('audioPassThroughText',3).get('text','');assert before=='On','EXPECTED_FRESH_PASSTHROUGH_ON'
 node=old['ident']('audioPassThrough',3)
 if node.get('focused')=='true':old['key']('DPAD_CENTER')
 else:
  old['tap'](node)
  if old['ident']('audioPassThroughText',3).get('text','')=='On':
   assert old['ident']('audioPassThrough',3).get('focused')=='true';old['key']('DPAD_CENTER')
 after=old['ident']('audioPassThroughText',3).get('text','');assert after=='Off','PCM_SETTING_NOT_OFF'
 for _ in range(3):old['key']('BACK')
 old['wait'](lambda:old['focus']('HomeActivity'),'PCM_SETTINGS_RETURN_HOME')
 return {'before':before,'after':after,'scope':'Normal user Output settings, not a product-default change; unsupported-bitstream diagnostic only'}

def ordinary_passthrough_readback(old):
 old['settings']();old['open_option']('player');old['wait'](lambda:old['focus']('SettingPlayerActivity'),'DEFAULT_PLAYER_SETTINGS')
 old['open_option']('output');old['wait'](lambda:old['focus']('SettingOutputActivity'),'DEFAULT_OUTPUT_SETTINGS')
 actual=old['ident']('audioPassThroughText',3).get('text','');assert actual=='On','FRESH_DEFAULT_PASSTHROUGH_NOT_ON'
 for _ in range(3):old['key']('BACK')
 old['wait'](lambda:old['focus']('HomeActivity'),'DEFAULT_SETTINGS_RETURN_HOME')
 return {'stored_setting':actual,'changed_by_test':False,'scope':'Ordinary fresh default remains On; automatic effective output admission belongs to the original app.'}

def own_diagnostics(old,images,stem):
 pid=old['shell']('pidof',P,check=False).stdout.strip()
 result={'process_alive':pid.isdecimal(),'media_session':list(old['media_state']())}
 (images/(stem+'-media-session.txt')).write_text(old['shell']('dumpsys','media_session'))
 if pid.isdecimal():
  log=old['shell']('logcat','-d','--pid='+pid,'-t','1600',check=False).stdout
  (images/(stem+'-own-logcat.txt')).write_text(log[:750000])
  result['own_logcat_file']=stem+'-own-logcat.txt'
 return result

def direct_controls(old,a,images,server,case):
 # Same original player, same authored M2TS bytes with/without the four-byte
 # packet prefix. These are differential observations, never a passed ISO.
 cases=case['direct_transport_controls']=[]
 for path in ('/clear.m2ts','/clear.ts'):
  row={'path':path,'state':'STARTED'};cases.append(row);stem='MPV-direct-'+path.rsplit('.',1)[1]
  try:
   assert old['shell']('pm','clear',P)=='Success','DIRECT_CONTROL_RESET'
   M['engine'](old,'MPV');old['services']();server.requests.clear();server.hits.clear()
   url=f'http://127.0.0.1:{server.server_port}'+path
   old['shell']('am','start','-W','-a','android.intent.action.VIEW','-d',url,'-t','video/mp2t','-n',P+'/com.fongmi.android.tv.ui.activity.ExternalActivity',timeout=50)
   old['wait'](lambda:old['focus']('VideoActivity'),'DIRECT_CONTROL_ACTIVITY',25)
   old['wait'](lambda:path in server.hits and old['media_state']()[0]==3,'DIRECT_CONTROL_NOT_PLAYING',60)
   row.update(M['observe_playback'](old,a,images,stem,'MPV',row,lambda:sorted(server.hits)))
  except Exception as error:row.update(state='FAIL',failure=str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__)
  finally:
   row['diagnostics']=own_diagnostics(old,images,stem);row['range_requests']=list(server.requests)
   try:M['picture'](a.sdk,images,stem+'-final')
   except Exception:pass
   old['shell']('am','force-stop',P,check=False)

def run(a):
 assert os.getuid()!=0 and Path('/dev/kvm').is_char_device()
 env=json.loads((a.root/'environment.json').read_text());assert os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
 plan=json.loads((Path(__file__).resolve().parents[2]/'.ac/tv598-optical-ui.json').read_text());manifest=json.loads((a.pair/'APK_MANIFEST.json').read_text());assert manifest['source_commit']==a.source and manifest['package']==P
 current=sp.check_output(['git','-C',str(Path(__file__).resolve().parents[2]),'rev-parse','HEAD'],text=True).strip()
 # A historical explicitly pinned package or the exact package built by this checkout.
 assert a.source in (plan['source_commit'],current),'APK_PRODUCT_SOURCE_NOT_CURRENT_OR_PINNED'
 fixture=json.loads((a.root/'OPTICAL_INPUTS.json').read_text());assert fixture['state']=='AUTHORED_CLEAR_UDF_SINGLE_M2TS_TITLE';iso=a.root/'optical-fixture/clear.iso';stamp=fixture['files']['clear.iso'];assert iso.stat().st_size==stamp['size'] and M['digest'](iso)==stamp['sha256']
 old=M['helpers'](a.reference);old['sdk_tools'](a.root,a.sdk);output=a.root/'optical-results';output.mkdir(exist_ok=False)
 report={'source_commit':a.source,'package':P,'scope':'Original exact TV APK, normal external VIEW to clear authored UDF ISO, actual range reads, advancing frames/time and pause/resume/exit; not protected optical/Xray, DVD, chapters, edition switching, real Blu-ray menus or physical TV.','fixture':fixture,'results':[]}
 def save():(output/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
 def label(error):return str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__
 class Handler(M['Media']):
  def do_GET(self):self.server.requests.append({'path':self.path,'range':self.headers.get('Range')});super().do_GET()
 proc=None;save()
 try:
  old['adb']('start-server');assert old['adb']('devices').strip()=='List of devices attached'
  with (output/'emulator.log').open('w') as log:proc=sp.Popen([str(a.sdk/'emulator/emulator'),'-avd',env.get('avd',M['AVD']),'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
  old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240);report['observed_device']=E['verify_device'](old,30,a.reference);save();old['shell']('settings','put','secure','show_ime_with_hard_keyboard','0')
  for item in manifest['apks']:
   a.abi=item['abi'];row={'abi':a.abi,'cases':[]};report['results'].append(row);save();owned=False;images=output/a.abi;images.mkdir()
   try:
    E['installed'](old,a.pair/item['file'],item);owned=True
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
     transport=(a.root/'optical-fixture/tree/BDMV/STREAM/00000.m2ts').read_bytes();assert hashlib.sha256(transport).hexdigest()==fixture['files']['tree/BDMV/STREAM/00000.m2ts']['sha256']
     projected=b''.join(transport[i+4:i+192] for i in range(0,len(transport),192));assert len(projected)//188==len(transport)//192
     report['direct_control_bytes']={name:{'size':len(data),'sha256':hashlib.sha256(data).hexdigest()} for name,data in (('/clear.m2ts',transport),('/clear.ts',projected))}
     server.files={'/clear.iso':iso.read_bytes(),'/clear.m2ts':transport,'/clear.ts':projected};server.hits=set();server.requests=[];port='tcp:'+str(server.server_port);old['adb']('reverse','--no-rebind',port,port);threading.Thread(target=server.serve_forever,daemon=True).start()
     try:
      for engine in ('EXO','MPV'):
       case={'kind':'CLEAR_UDF_TITLE','engine_setting':engine,'state':'STARTED'};row['cases'].append(case);save()
       try:
        assert old['shell']('pm','clear',P)=='Success','OPTICAL_APP_RESET';M['engine'](old,engine);case['output_setting']=M['output_mode'](old)
        if engine=='MPV' and plan.get('mpv_audio_passthrough') is False:case['pcm_diagnostic_setting']=ordinary_pcm_setting(old)
        elif engine=='MPV' and plan.get('mpv_audio_passthrough') is True:case['default_passthrough_readback']=ordinary_passthrough_readback(old)
        old['services']();server.requests.clear();server.hits.clear()
        url=f'http://127.0.0.1:{server.server_port}/clear.iso'
        old['shell']('am','start','-W','-a','android.intent.action.VIEW','-d',url,'-t','application/x-iso9660-image','-n',P+'/com.fongmi.android.tv.ui.activity.ExternalActivity',timeout=50)
        old['wait'](lambda:old['focus']('VideoActivity'),'OPTICAL_NORMAL_VIDEO_ACTIVITY',25)
        old['wait'](lambda:'/clear.iso' in server.hits and old['media_state']()[0]==3,'OPTICAL_TITLE_NOT_PLAYING',75)
        case['audio_codec']=fixture.get('audio_codec','aac');session=old['shell']('dumpsys','media_session');case['media_button_session']=next((line.strip() for line in session.splitlines() if 'Media button session is ' in line),'MISSING')
        if fixture.get('audio_codec')=='ac3':
         (images/(engine+'-before-controls-media-session.txt')).write_text(session)
        case.update(M['observe_playback'](old,a,images,'CLEAR_UDF_TITLE',engine,case,lambda:sorted(server.hits)))
        case['range_requests']=list(server.requests);assert len(case['range_requests'])>=2 and any(x['range'] for x in case['range_requests']),'OPTICAL_RANGE_READ_NOT_WITNESSED';old['services']()
        case['scope']=report['scope']
       except Exception as error:
        case.update(state='FAIL',failure=label(error),range_requests=list(server.requests))
        if case['failure']=='MEDIA_PAUSE':
         try:pause_diagnostics(old,a,images,case)
         except Exception as diagnostic:case['diagnostic_failure']=label(diagnostic)
        try:M['picture'](a.sdk,images,engine+'-failure')
        except Exception:pass
        try:case['failure_diagnostics']=own_diagnostics(old,images,engine+'-iso-failure')
        except Exception as diagnostic:case['own_log_failure']=label(diagnostic)
        old['shell']('am','force-stop',P,check=False)
        if engine=='MPV' and case['failure']=='OPTICAL_TITLE_NOT_PLAYING':
         try:direct_controls(old,a,images,server,case)
         except Exception as diagnostic:case['direct_diagnostic_failure']=label(diagnostic)
       print('TV598_OPTICAL_CASE',a.abi,engine,case['state'],case.get('failure',''),flush=True);save()
     finally:
      server.shutdown();row['reverse_cleanup']=old['adb']('reverse','--remove',port,check=False).returncode==0;save()
   except Exception as error:row['failure']=label(error);save()
   finally:
    if owned:row['cleanup']=old['adb']('uninstall',P,check=False).returncode==0
    save()
  assert len(report['results'])==2 and all(r.get('cleanup') and r.get('reverse_cleanup') and len(r['cases'])==2 and all(c['state']=='PASS' for c in r['cases']) for r in report['results']),'OPTICAL_ACCEPTANCE_INCOMPLETE'
 finally:
  if proc is not None:
   old['adb']('emu','kill',check=False)
   try:proc.wait(timeout=20)
   except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
  old['adb']('kill-server',check=False);save()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('action',choices=['fixtures','run']);p.add_argument('root',type=Path);p.add_argument('--sdk',type=Path);p.add_argument('--reference',type=Path);p.add_argument('--pair',type=Path);p.add_argument('--source');a=p.parse_args()
 if a.action=='fixtures':fixtures(a.root)
 else:run(a)
