#!/usr/bin/env python3
"""Owned emulator SSDP/SOAP to original TV APK; no product hooks or physical-LAN claim."""
import argparse,base64,http.server,json,os,re,runpy,socket,subprocess as sp,threading,time,urllib.parse,xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape
M=runpy.run_path(str(Path(__file__).with_name('android-media-test.py')));E=M['ENTRY'];P=M['PACKAGE']
SCOPE='Original exact TV APK, emulator-local ordinary SSDP/UPnP SOAP and authored MP4: real CastActivity, frames/time, pause/resume/seek, selection replacement, volume/mute query and remote volume change. Not phone/LAN discovery, LastChange events, races, provider media or physical sound.'
def xml(raw):
 assert len(raw)<1048576 and b'<!DOCTYPE' not in raw and b'<!ENTITY' not in raw,'DLNA_XML_BOUND'
 return ET.fromstring(raw)
def label(e):return str(e) if re.fullmatch('[A-Z0-9_]{1,100}',str(e)) else type(e).__name__
def seconds(s):
 assert re.fullmatch(r'\d{2,3}:\d{2}:\d{2}',s),'DLNA_POSITION_FORMAT'
 h,m,v=map(int,s.split(':'));return h*3600+m*60+v

def journey(old,a,server,images,case):
 row=case['dlna']={'state':'STARTED','checks':[],'scope':SCOPE}
 def mark(name):row['checks'].append(name);print('TV598_DLNA_PHASE',a.abi,case['engine_setting'],name,flush=True)
 def probe(*args):return old['shell']('env','CLASSPATH='+a.device_dex,'app_process','/system/bin','Tv598UpnpProbe',*args,timeout=25)
 discovered=probe('discover');row['discovery_output']=discovered
 locations={base64.b64decode(s,validate=True).decode() for s in re.findall(r'(?m)^TV598_LOCATION ([A-Za-z0-9+/=]+)$',discovered)}
 assert len(locations)==1,'DLNA_SINGLE_EMULATOR_RENDERER_NOT_DISCOVERED'
 location=locations.pop();u=urllib.parse.urlsplit(location)
 assert u.hostname=='10.0.2.15' and u.scheme=='http' and 1024<=u.port<=65535 and u.path.startswith('/upnp/'),'DLNA_DESCRIPTION_NOT_OWNED'
 row['description_url']=location
 def request(url,action=None,body=None,expected=200):
  v=urllib.parse.urlsplit(url);assert (v.scheme,v.netloc)==(u.scheme,u.netloc) and v.path.startswith('/upnp/') and not v.query and not v.fragment,'DLNA_REQUEST_NOT_OWNED'
  out=probe('request',url,*([action,base64.b64encode(body).decode()] if action else []));matches=re.findall(r'(?m)^TV598_HTTP (\d{3}) ([A-Za-z0-9+/=]*)$',out)
  assert len(matches)==1 and int(matches[0][0])==expected,'DLNA_HTTP_RESULT'
  return xml(base64.b64decode(matches[0][1],validate=True))
 root=request(location);ns={'d':'urn:schemas-upnp-org:device-1-0'}
 assert root.findtext('.//d:deviceType',namespaces=ns)=='urn:schemas-upnp-org:device:MediaRenderer:1','DLNA_WRONG_DEVICE'
 services={s.findtext('d:serviceType',namespaces=ns):urllib.parse.urljoin(location,s.findtext('d:controlURL',namespaces=ns)) for s in root.findall('.//d:service',ns)}
 av='urn:schemas-upnp-org:service:AVTransport:1';rc='urn:schemas-upnp-org:service:RenderingControl:1';assert av in services and rc in services,'DLNA_SERVICES_MISSING'
 row['services']=services;mark('ORDINARY_SSDP_AND_DEVICE_DESCRIPTION')
 def soap(kind,action,expected=200,**args):
  body=('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:'+action+' xmlns:u="'+kind+'">'+''.join('<'+k+'>'+escape(str(v))+'</'+k+'>' for k,v in dict(InstanceID=0,**args).items())+'</u:'+action+'></s:Body></s:Envelope>').encode()
  doc=request(services[kind],kind+'#'+action,body,expected);return {e.tag.rsplit('}',1)[-1]:e.text or '' for e in doc.iter() if len(e)==0}
 def cast(path):
  url=f'http://127.0.0.1:{server.server_port}'+path;server.hits.clear()
  soap(av,'SetAVTransportURI',CurrentURI=url,CurrentURIMetaData='')
  soap(av,'Play',Speed='1')
  old['wait'](lambda:old['focus']('CastActivity') and old['media_state']()[0]==3 and path in server.hits,'DLNA_CAST_NOT_PLAYING',50)
  return url
 url=cast('/cast-one.mp4');mark('SOAP_CAST_ACTIVITY_AND_MEDIA_REQUEST')
 time.sleep(6);first=old['media_state']();p1=M['picture'](a.sdk,images,case['engine_setting']+'-cast-early');time.sleep(3);second=old['media_state']();p2=M['picture'](a.sdk,images,case['engine_setting']+'-cast-late')
 changed=sum(abs(x-y)>=12 for x,y in zip(p1,p2));row.update(initial_session_samples=[list(first),list(second)],changed_sample_bytes=changed)
 assert first[0]==second[0]==3 and second[1]>first[1]+1000 and changed>500,'DLNA_CAST_NO_MOVING_VIDEO';mark('CAST_ADVANCING_PICTURES_AND_TIME')
 soap(av,'Pause');old['wait'](lambda:old['media_state']()[0]==2,'DLNA_PAUSE',12)
 before=old['media_state']()[1];time.sleep(2);assert abs(old['media_state']()[1]-before)<600,'DLNA_PAUSE_MOVED'
 position=soap(av,'GetPositionInfo');row['paused_position']=position
 assert position['TrackURI']==url and abs(seconds(position['RelTime'])*1000-before)<2000,'DLNA_POSITION_MISMATCH'
 assert soap(av,'GetTransportInfo')['CurrentTransportState']=='PAUSED_PLAYBACK','DLNA_TRANSPORT_STATE';mark('PAUSE_AND_TRUE_POSITION_REPORT')
 soap(av,'Seek',Unit='REL_TIME',Target='00:00:05');old['wait'](lambda:abs(old['media_state']()[1]-5000)<1500,'DLNA_SEEK',15);mark('SOAP_SEEK_ACTUAL_PLAYER')
 # Test the physical-key path while media is active; paused phone-emulator
 # volume keys can select a different system stream. Preserve both observations.
 soap(av,'Play',Speed='1');old['wait'](lambda:old['media_state']()[0]==3,'DLNA_PLAY_BEFORE_VOLUME_KEY',12);time.sleep(2)
 (images/(case['engine_setting']+'-before-volume-audio.txt')).write_text(old['shell']('dumpsys','audio'))
 initial_volume=int(soap(rc,'GetVolume',Channel='Master')['CurrentVolume']);initial_mute=soap(rc,'GetMute',Channel='Master')['CurrentMute'];row['initial_volume_mute']=[initial_volume,initial_mute]
 try:
  soap(rc,'SetVolume',Channel='Master',DesiredVolume=100);assert soap(rc,'GetVolume',Channel='Master')['CurrentVolume']=='100','DLNA_VOLUME_HIGH'
  soap(rc,'SetVolume',Channel='Master',DesiredVolume=40);volume=int(soap(rc,'GetVolume',Channel='Master')['CurrentVolume']);assert abs(volume-40)<=7,'DLNA_VOLUME_ROUNDING'
  soap(rc,'SetMute',Channel='Master',DesiredMute=1);assert soap(rc,'GetMute',Channel='Master')['CurrentMute'] in ('1','true'),'DLNA_MUTE_ON'
  soap(rc,'SetMute',Channel='Master',DesiredMute=0);assert soap(rc,'GetMute',Channel='Master')['CurrentMute'] in ('0','false'),'DLNA_MUTE_OFF'
  # Actual TV-side volume key, not another network setter.
  old['key']('VOLUME_DOWN');time.sleep(1);after=int(soap(rc,'GetVolume',Channel='Master')['CurrentVolume']);row['volume_observations']=[100,volume,after]
  (images/(case['engine_setting']+'-after-volume-audio.txt')).write_text(old['shell']('dumpsys','audio'))
  assert after<volume,'DLNA_TV_VOLUME_NOT_REPORTED'
  row['volume_observations']=[100,volume,after];mark('VOLUME_MUTE_AND_TV_KEY_READBACK')
 finally:
  soap(rc,'SetVolume',Channel='Master',DesiredVolume=initial_volume);soap(rc,'SetMute',Channel='Master',DesiredMute=1 if initial_mute in ('1','true') else 0)
 soap(av,'Play',Speed='1');old['wait'](lambda:old['media_state']()[0]==3,'DLNA_RESUME',12)
 first=old['media_state']()[1];time.sleep(3);assert old['media_state']()[1]>first+700,'DLNA_RESUME_NO_PROGRESS';mark('SOAP_RESUME_ADVANCES')
 # Same URL is a fresh remote selection, followed by a different owned URL.
 same=cast('/cast-one.mp4');assert same==url;old['wait'](lambda:soap(av,'GetPositionInfo').get('TrackURI')==same,'DLNA_SAME_URL_SELECTION',12);mark('SAME_URL_NEW_SELECTION_PLAYABLE')
 nexturl=cast('/cast-two.mp4');old['wait'](lambda:soap(av,'GetPositionInfo').get('TrackURI')==nexturl,'DLNA_REPLACEMENT_SELECTION',12)
 time.sleep(3);assert old['media_state']()[0]==3 and '/cast-two.mp4' in server.hits,'DLNA_REPLACEMENT_LOST';mark('DIFFERENT_URL_REPLACEMENT_PLAYABLE')
 soap(av,'Stop');old['wait'](lambda:old['media_state']()[0]!=3,'DLNA_STOP',12)
 old['exit_player'](a.abi,'DLNA');mark('STOP_AND_NORMAL_RETURN_HOME')
 row['state']='PASS';case['state']='PASS'

def run(a):
 assert os.getuid()!=0 and Path('/dev/kvm').is_char_device()
 env=json.loads((a.root/'environment.json').read_text());assert os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
 plan=json.loads((Path(__file__).resolve().parents[2]/'.ac/tv598-dlna-ui.json').read_text());manifest=json.loads((a.pair/'APK_MANIFEST.json').read_text());assert manifest['source_commit']==a.source and manifest['package']==P
 current=sp.check_output(['git','-C',str(Path(__file__).resolve().parents[2]),'rev-parse','HEAD'],text=True).strip()
 # A historical explicitly pinned package or the exact package built by this checkout.
 assert a.source in (plan['source_commit'],current),'APK_PRODUCT_SOURCE_NOT_CURRENT_OR_PINNED'
 fi=json.loads((a.root/'MEDIA_INPUTS.json').read_text());clip=a.root/'synthetic-media/clip.mp4';assert M['digest'](clip)==fi['files']['clip.mp4']['sha256'];data=clip.read_bytes()
 helper=a.root/'upnp-probe';h=json.loads((helper/'INPUT.json').read_text());dex=helper/'dex/classes.dex';assert M['digest'](dex)==h['dex_sha256']
 old=M['helpers'](a.reference);old['sdk_tools'](a.root,a.sdk);out=a.root/'dlna-results';out.mkdir(exist_ok=False)
 report={'source_commit':a.source,'package':P,'scope':SCOPE,'helper':h,'results':[]}
 def save():(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
 proc=None;pushed=False;a.device_dex='/data/local/tmp/tv598-owned-upnp-'+h['dex_sha256'][:16]+'.dex';save()
 try:
  old['adb']('start-server');assert old['adb']('devices').strip()=='List of devices attached'
  with (out/'emulator.log').open('w') as log:proc=sp.Popen([str(a.sdk/'emulator/emulator'),'-avd',env.get('avd',M['AVD']),'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
  old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240);report['observed_device']=E['verify_device'](old,30,a.reference);save();old['shell']('settings','put','secure','show_ime_with_hard_keyboard','0')
  assert old['shell']('test','-e',a.device_dex,check=False).returncode!=0,'DLNA_EXISTING_HELPER_REFUSED'
  old['adb']('push',str(dex),a.device_dex);pushed=True;old['shell']('chmod','444',a.device_dex)
  for item in manifest['apks']:
   a.abi=item['abi'];row={'abi':a.abi,'cases':[]};report['results'].append(row);save();owned=False;images=out/a.abi;images.mkdir()
   try:
    E['installed'](old,a.pair/item['file'],item);owned=True
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),M['Media']) as server:
     server.files={'/cast-one.mp4':data,'/cast-two.mp4':data};server.hits=set();port='tcp:'+str(server.server_port);old['adb']('reverse','--no-rebind',port,port);threading.Thread(target=server.serve_forever,daemon=True).start()
     try:
      for engine in ('EXO','MPV'):
       case={'engine_setting':engine,'state':'STARTED'};row['cases'].append(case);save()
       try:
        assert old['shell']('pm','clear',P)=='Success','DLNA_APP_RESET';M['engine'](old,engine);case['output_setting']=M['output_mode'](old);old['services']();journey(old,a,server,images,case)
       except Exception as error:
        case.update(state='FAIL',failure=label(error))
        try:M['picture'](a.sdk,images,engine+'-failure')
        except Exception:pass
        old['shell']('am','force-stop',P,check=False)
       print('TV598_DLNA_CASE',a.abi,engine,case['state'],case.get('failure',''),flush=True);save()
     finally:server.shutdown();row['reverse_cleanup']=old['adb']('reverse','--remove',port,check=False).returncode==0;save()
   except Exception as error:row['failure']=label(error);save()
   finally:
    if owned:row['cleanup']=old['adb']('uninstall',P,check=False).returncode==0
    save()
  assert len(report['results'])==2 and all(r.get('cleanup') and r.get('reverse_cleanup') and len(r['cases'])==2 and all(c['state']=='PASS' for c in r['cases']) for r in report['results']),'DLNA_ACCEPTANCE_INCOMPLETE'
 finally:
  if pushed:report['helper_cleanup']=old['shell']('rm',a.device_dex,check=False).returncode==0
  if proc is not None:
   old['adb']('emu','kill',check=False)
   try:proc.wait(timeout=20)
   except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
  old['adb']('kill-server',check=False);save()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--sdk',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);p.add_argument('--pair',type=Path,required=True);p.add_argument('--source',required=True);run(p.parse_args())
