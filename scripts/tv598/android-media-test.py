#!/usr/bin/env python3
"""Actual TV playback using generated pictures/test tones on isolated loopback.

No external media, accounts, production devices, copyright recordings or music.
MediaSession progress, visible changing frames and pause/resume are separate facts.
This is not proof of physical decoder, HDMI, surround sound or A/V sync behavior.
"""
import argparse,ast,hashlib,http.server,json,os,re,runpy,socket,struct
import subprocess as sp,threading,time
from pathlib import Path

ENTRY=runpy.run_path(str(Path(__file__).with_name('android-entry-test.py')))
PACKAGE=ENTRY['PACKAGE'];REFERENCE=ENTRY['REFERENCE'];AVD=ENTRY['AVD']

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def fixtures(root,duration=60,subtitle_pair=False):
    assert duration in (60,180)
    folder=root/'synthetic-media';folder.mkdir(exist_ok=False)
    def run(args):
        sp.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n',*args],cwd=folder,check=True,timeout=100)
    run(['-f','lavfi','-i','testsrc2=size=320x180:rate=12','-f','lavfi','-i','sine=frequency=431:sample_rate=44100',
         '-t',str(duration),'-map','0:v','-map','1:a','-c:v','libx264','-preset','ultrafast','-threads','2','-g','36','-keyint_min','36','-sc_threshold','0',
         '-pix_fmt','yuv420p','-c:a','aac','-b:a','64k','-map_metadata','-1','-movflags','+faststart','clip.mp4'])
    if duration==60:
        run(['-i','clip.mp4','-c','copy','-f','hls','-hls_time','3','-hls_playlist_type','vod','-hls_segment_filename','s%02d.ts','index.m3u8'])
        run(['-i','clip.mp4','-c','copy','-f','dash','-seg_duration','3','-init_seg_name','i$RepresentationID$.m4s',
             '-media_seg_name','m$RepresentationID$-$Number%02d$.m4s','manifest.mpd'])
        cue=folder/'cue.srt';cue.write_text('1\n00:00:00,500 --> 00:00:59,000\nTV598 synthetic subtitle\n')
        run(['-i','clip.mp4','-i','cue.srt','-map','0:v','-map','0:a','-map','0:a','-map','1:s','-c','copy','-c:s','srt',
             '-metadata:s:a:0','language=eng','-metadata:s:a:1','language=eng','-metadata:s:a:0','title=Same track',
             '-metadata:s:a:1','title=Same track','-disposition:a:0','default','-disposition:a:1','0','tracks.mkv'])
        if subtitle_pair:
            # Separate generated container: keep every historical fixture unchanged.
            run(['-i','clip.mp4','-i','cue.srt','-map','0:v','-map','0:a','-map','1:s','-map','1:s','-c','copy','-c:s','srt',
                 '-metadata:s:s:0','language=eng','-metadata:s:s:1','language=eng',
                 '-metadata:s:s:0','title=Same subtitle','-metadata:s:s:1','title=Same subtitle',
                 '-disposition:s:0','0','-disposition:s:1','0','subtitles.mkv'])
            # Independent frequent-cue control, never replaces the original
            # single 58.5-second cue or changes its historical failure result.
            def stamp(ms):return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'
            cue.write_text(''.join(f'{i+1}\n{stamp(i*1000)} --> {stamp((i+1)*1000)}\nTV598 synthetic subtitle\n\n' for i in range(60)))
            run(['-i','clip.mp4','-i','cue.srt','-map','0:v','-map','0:a','-map','1:s','-map','1:s','-c','copy','-c:s','srt',
                 '-metadata:s:s:0','language=eng','-metadata:s:s:1','language=eng',
                 '-metadata:s:s:0','title=Same subtitle','-metadata:s:s:1','title=Same subtitle',
                 '-disposition:s:0','0','-disposition:s:1','0','subtitles-periodic.mkv'])
        cue.unlink()
    files={p.name:{'size':p.stat().st_size,'sha256':digest(p)} for p in sorted(folder.iterdir())}
    assert sum(x['size'] for x in files.values())<40*1024*1024
    (root/'MEDIA_INPUTS.json').write_text(json.dumps({'kind':'generated testsrc2 and steady test tone, not music','files':files},indent=2)+'\n')
    print('TV598_SYNTHETIC_MEDIA_PREPARED',len(files),flush=True)

class Media(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_HEAD(self):self.serve(False)
    def do_GET(self):self.serve(True)
    def serve(self,body):
        if self.path not in self.server.files:
            self.send_error(404);return
        data=self.server.files[self.path];start,end=0,len(data)-1
        requested=self.headers.get('Range')
        if requested:
            match=re.fullmatch(r'bytes=(\d{1,12})-(\d{0,12})',requested)
            if not match or int(match[1])>min(end,int(match[2] or end)):
                self.send_error(416);return
            start,end=int(match[1]),min(end,int(match[2] or end))
        self.send_response(206 if requested else 200)
        if requested:self.send_header('Content-Range',f'bytes {start}-{end}/{len(data)}')
        self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1))
        suffix=self.path.rsplit('.',1)[-1]
        self.send_header('Content-Type',{'mp4':'video/mp4','mkv':'video/x-matroska','mpd':'application/dash+xml','m3u8':'application/vnd.apple.mpegurl','ts':'video/mp2t','m4s':'video/mp4'}.get(suffix,'application/octet-stream'))
        self.end_headers()
        if body:
            try:self.wfile.write(data[start:end+1]);self.server.hits.add(self.path)
            except (BrokenPipeError,ConnectionResetError):pass

def helpers(reference):
    old=ENTRY['load_reference'](reference)
    tree=ast.parse((reference/'scripts/media-source/tv-emulator-test.py').read_text())
    selected=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'media_state','exit_player'}]
    assert len(selected)==2
    exec(compile(ast.Module(body=selected,type_ignores=[]),'pinned-593-media-helpers','exec'),old)
    return old

def engine(old,wanted):
    old['start']();old['settings']();old['open_option']('player')
    old['wait'](lambda:old['focus']('SettingPlayerActivity'),'PLAYER_SETTINGS_FOCUS')
    for _ in range(3):
        actual=old['ident']('engineText',2).get('text','')
        if actual==wanted:break
        # This row is already focused on entry. The navigation helper's
        # tap-then-Center can toggle it twice, undoing the requested selection.
        node=old['ident']('engine',2)
        if node.get('focused')=='true':old['key']('DPAD_CENTER')
        else:
            old['tap'](node)
            if old['ident']('engineText',2).get('text','')==actual:
                node=old['ident']('engine',2)
                old['require'](node.get('focused')=='true','ENGINE_ROW_FOCUS')
                old['key']('DPAD_CENTER')
        time.sleep(1)
    old['require'](old['ident']('engineText',2).get('text','')==wanted,'ENGINE_SELECTION_'+wanted)
    old['key']('BACK');old['key']('BACK')
    old['wait'](lambda:old['focus']('HomeActivity'),'ENGINE_HOME')

def picture(sdk,output,label):
    result=sp.run([str(sdk/'platform-tools/adb'),'-s','emulator-5554','exec-out','screencap','-p'],stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=30)
    png=result.stdout
    assert 24<len(png)<8*1024*1024 and png[:8]==b'\x89PNG\r\n\x1a\n','SCREENSHOT_PNG'
    width,height=struct.unpack('>II',png[16:24]);assert (width,height)==(1280,720),'SCREENSHOT_DIMENSIONS'
    raw=sp.run(['ffmpeg','-v','error','-f','image2pipe','-i','pipe:0','-vf','crop=iw/2:ih/2:iw/4:ih/4,scale=160:90','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],input=png,stdout=sp.PIPE,stderr=sp.PIPE,check=True,timeout=30).stdout
    (output/(label+'.png')).write_bytes(png)
    assert len(raw)==160*90*3 and max(raw)-min(raw)>100,'SCREENSHOT_NO_VIDEO_VARIATION'
    return raw

def output_mode(old,force_texture=False):
    old['start']();old['settings']();old['open_option']('player')
    old['wait'](lambda:old['focus']('SettingPlayerActivity'),'PLAYER_SETTINGS_FOCUS')
    old['open_option']('output')
    old['wait'](lambda:old['focus']('SettingOutputActivity'),'OUTPUT_SETTINGS_FOCUS')
    actual=old['ident']('renderText',2).get('text','')
    old['require'](actual in ('Surface','Texture'),'RENDER_LABEL')
    if force_texture and actual!='Texture':
        node=old['ident']('render',2)
        if node.get('focused')=='true':old['key']('DPAD_CENTER')
        else:
            old['tap'](node)
            if old['ident']('renderText',2).get('text','')==actual:
                old['require'](old['ident']('render',2).get('focused')=='true','RENDER_ROW_FOCUS')
                old['key']('DPAD_CENTER')
    actual=old['ident']('renderText',2).get('text','')
    old['require'](actual in ('Surface','Texture'),'RENDER_LABEL')
    if force_texture:old['require'](actual=='Texture','RENDER_SELECTION_TEXTURE')
    for _ in range(3):old['key']('BACK')
    old['wait'](lambda:old['focus']('HomeActivity'),'OUTPUT_HOME')
    return actual

def playback(old,a,output,server,kind,wanted,case):
    paths={'MP4':('/clip.mp4','video/mp4'),'HLS':('/index.m3u8','application/x-mpegURL'),'DASH':('/manifest.mpd','application/dash+xml'),'MKV':('/tracks.mkv','video/x-matroska')}
    if getattr(a,'subtitle_ui',False) or getattr(a,'controls_ui',False):paths['MKV']=('/'+getattr(a,'subtitle_fixture','subtitles.mkv'),'video/x-matroska')
    path,mime=paths[kind];server.hits.clear()
    if getattr(a,'remote_ui',False):
        server.files['/remote-next.mp4']=server.files['/clip.mp4']
        a.remote_next_url=f'http://127.0.0.1:{server.server_port}/remote-next.mp4';a.remote_hits=server.hits
    url=f'http://127.0.0.1:{server.server_port}'+path
    old['shell']('am','start','-W','-a','android.intent.action.VIEW','-d',url,'-t',mime,'-n',PACKAGE+'/com.fongmi.android.tv.ui.activity.ExternalActivity',timeout=50)
    old['wait'](lambda:old['focus']('VideoActivity'),'VIDEO_ACTIVITY',25)
    old['wait'](lambda:path in server.hits and old['media_state']()[0]==3,'MEDIA_NOT_PLAYING',45)
    if kind=='HLS':old['require'](any(re.fullmatch(r'/s\d+\.ts',p) for p in server.hits),'HLS_SEGMENT_NOT_REQUESTED')
    if kind=='DASH':
        old['require'](any(p.startswith('/i') and p.endswith('.m4s') for p in server.hits),'DASH_INIT_NOT_REQUESTED')
        old['require'](any(p.startswith('/m') and p.endswith('.m4s') for p in server.hits),'DASH_SEGMENT_NOT_REQUESTED')
    return observe_playback(old,a,output,kind,wanted,case,lambda:sorted(server.hits))

def observe_playback(old,a,output,kind,wanted,case,requested_paths):
    # External VIEW starts in a small preview, not full screen. Observe the
    # actual video view before using a center-screen picture sample.
    video=old['ident']('video')
    if old['bounds'](video)!=[0,0,1280,720]:
        old['tap'](video)
        video=old['ident']('video')
        if old['bounds'](video)!=[0,0,1280,720]:
            old['require'](video.get('focused')=='true','VIDEO_VIEW_FOCUS')
            old['key']('DPAD_CENTER')
    old['wait'](lambda:old['bounds'](old['ident']('video'))==[0,0,1280,720],'VIDEO_FULLSCREEN',10)
    case['video_bounds']=[0,0,1280,720]
    time.sleep(7)
    first=old['media_state']();case['first_session_sample']=list(first)
    p1=picture(a.sdk,output,wanted+'-'+kind+'-early')
    time.sleep(3)
    def progressing():
        now=old['media_state']()
        case['session_samples']=[list(first),list(now)]
        return first[0]==now[0]==3 and now[1]>first[1]+1000
    old['wait'](progressing,'MEDIA_NO_POSITION_PROGRESS',12)
    second=old['media_state']();p2=picture(a.sdk,output,wanted+'-'+kind+'-late')
    old['require'](first[0]==second[0]==3 and second[1]>first[1]+1000,'MEDIA_NO_POSITION_PROGRESS')
    changed=sum(abs(x-y)>=12 for x,y in zip(p1,p2));case['changed_sample_bytes']=changed
    old['require'](changed>500,'VIDEO_FRAMES_NOT_CHANGING')
    old['key']('MEDIA_PAUSE');old['wait'](lambda:old['media_state']()[0]==2,'MEDIA_PAUSE',10)
    paused=old['media_state']()[1];time.sleep(2)
    old['require'](abs(old['media_state']()[1]-paused)<600,'PAUSED_PROGRESS_MOVED')
    if getattr(a,'track_ui',False):runpy.run_path(str(Path(__file__).with_name('android-track-ui.py')))['run'](old,a,case,PACKAGE)
    if getattr(a,'subtitle_ui',False):runpy.run_path(str(Path(__file__).with_name('android-subtitle-resume-ui.py' if getattr(a,'subtitle_resume',False) else 'android-subtitle-ui.py')))['run'](old,a,case,PACKAGE,output)
    if getattr(a,'remote_ui',False):runpy.run_path(str(Path(__file__).with_name('android-remote-ui.py')))['run'](old,a,case,PACKAGE)
    if getattr(a,'buttons_ui',False):runpy.run_path(str(Path(__file__).with_name('android-buttons-ui.py')))['run'](old,a,case,PACKAGE)
    if getattr(a,'controls_ui',False):runpy.run_path(str(Path(__file__).with_name('android-controls-ui.py')))['run'](old,a,case,PACKAGE)
    old['key']('MEDIA_PLAY');old['wait'](lambda:old['media_state']()[0]==3,'MEDIA_RESUME',10)
    if getattr(a,'background_ui',False):runpy.run_path(str(Path(__file__).with_name('android-background-ui.py')))['run'](old,PACKAGE,case,lambda label:picture(a.sdk,output,wanted+'-'+kind+'-return-'+label))
    old['exit_player'](a.abi,wanted+'_'+kind)
    return {'kind':kind,'engine_setting':wanted,'position_ms':[first[1],second[1]],'changed_sample_bytes':changed,'requested_paths':requested_paths(),'state':'PASS','scope':'actual loopback requests, MediaSession, visible changing frames, pause/resume/exit; not physical audio/video quality'}

def run(a):
    assert os.getuid()!=0 and Path('/dev/kvm').is_char_device()
    env=json.loads((a.root/'environment.json').read_text())
    assert os.readlink('/proc/self/ns/net')!=env['host_netns'] and {n for _,n in socket.if_nameindex()}=={'lo'}
    old=helpers(a.reference);old['sdk_tools'](a.root,a.sdk)
    receipt=json.loads((a.pair/'APK_MANIFEST.json').read_text());assert receipt['source_commit']==a.source and receipt['package']==PACKAGE
    plan=getattr(a,'plan',None)
    if plan is not None:
        plan=plan.resolve();assert plan in [Path(__file__).resolve().parents[2]/('.ac/'+name) for name in ('tv598-track-ui.json','tv598-background-ui.json','tv598-subtitle-ui.json','tv598-subtitle-periodic-ui.json','tv598-subtitle-resume-ui.json','tv598-controls-ui.json','tv598-buttons-ui.json','tv598-remote-ui.json')]
    else:plan=Path(__file__).resolve().parents[2]/('.ac/tv598-media.json' if a.api==30 else '.ac/tv598-media9.json')
    plan_data=json.loads(plan.read_text());mode=plan_data.get('mode','default-output')
    assert mode in ('default-output','mpv-texture-comparison','track-ui','background-ui','subtitle-ui','controls-ui','buttons-ui','remote-ui')
    a.track_ui=mode=='track-ui';a.background_ui=mode=='background-ui';a.subtitle_ui=mode=='subtitle-ui';a.controls_ui=mode=='controls-ui';a.buttons_ui=mode=='buttons-ui';a.remote_ui=mode=='remote-ui'
    a.subtitle_fixture=plan_data.get('subtitle_fixture','subtitles.mkv')
    assert a.subtitle_fixture in ('subtitles.mkv','subtitles-periodic.mkv')
    if a.subtitle_fixture!='subtitles.mkv':assert a.subtitle_ui and plan.name in ('tv598-subtitle-periodic-ui.json','tv598-subtitle-resume-ui.json')
    a.subtitle_resume=plan_data.get('subtitle_resume',False)
    assert type(a.subtitle_resume) is bool
    if a.subtitle_resume:assert a.subtitle_ui and plan.name=='tv598-subtitle-resume-ui.json' and a.subtitle_fixture=='subtitles-periodic.mkv'
    lanes=[('MPV',['MP4','MKV'])] if mode=='mpv-texture-comparison' else [('EXO',['MP4','HLS','DASH','MKV']),('MPV',['MP4','MKV'])]
    if a.track_ui or a.subtitle_ui or a.controls_ui:lanes=[('EXO',['MKV']),('MPV',['MKV'])]
    if a.background_ui or a.buttons_ui or a.remote_ui:lanes=[('EXO',['MP4']),('MPV',['MP4'])]
    if 'engines' in plan_data:
        assert a.subtitle_ui and plan_data['engines']==['MPV'],'INVALID_DIAGNOSTIC_ENGINE_SCOPE'
        lanes=[('MPV',['MKV'])]
    if a.subtitle_resume:
        assert lanes==[('MPV',['MKV'])]
        lanes=[('MPV',['MKV','MKV'])]
    inputs=json.loads((a.root/'MEDIA_INPUTS.json').read_text());files={}
    for name,stamp in inputs['files'].items():
        assert re.fullmatch(r'[A-Za-z0-9_.-]+',name) and name not in {'.','..'}
        p=a.root/'synthetic-media'/name;assert p.stat().st_size==stamp['size'] and digest(p)==stamp['sha256'];files['/'+name]=p.read_bytes()
    output=a.root/'media-results';output.mkdir(exist_ok=False)
    report={'source_commit':a.source,'package':PACKAGE,'mode':mode,'environment':('API30 official x86_64 ARM translation' if a.api==30 else 'API28 official x86 ARMv7 translation only')+', not physical TV','results':[]}
    if a.subtitle_ui:report['subtitle_fixture']=a.subtitle_fixture
    def save():(output/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    proc=None;automation_owned=False;save()
    try:
        old['adb']('start-server');assert old['adb']('devices').strip()=='List of devices attached'
        with (output/'emulator.log').open('w') as log:
            proc=sp.Popen([str(a.sdk/'emulator/emulator'),'-avd',env.get('avd',AVD),'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-snapshot','-gpu','swiftshader','-accel','on','-memory','2048','-cores','2'],stdout=log,stderr=sp.STDOUT)
        old['wait'](lambda:old['booted'](proc),'BOOT_TIMEOUT',240)
        report['observed_device']=ENTRY['verify_device'](old,a.api,a.reference);save()
        automation=a.root/'menu-automation/automation.apk'
        if (a.subtitle_ui or a.track_ui or a.buttons_ui) and automation.is_file():
            meta=json.loads(automation.with_name('INPUT.json').read_text());assert meta['package']=='org.fingmi.tv598uiautomation' and digest(automation)==meta['sha256']
            assert old['shell']('pm','path',meta['package'],check=False).stdout.strip()=='','UI_AUTOMATION_ALREADY_INSTALLED'
            assert 'Success' in old['adb']('install','-t',str(automation)),'UI_AUTOMATION_INSTALL'
            automation_owned=True
            def menu_action(target):
                assert target in ('text','speed','audio','Scripts','Commands','FixturePause'),'UI_AUTOMATION_TARGET'
                result=old['shell']('am','instrument','-w','-e','target',target,meta['package']+'/.MenuAutomation',timeout=25)
                if 'TV598_MENU=ORDINARY_KEY_SENT' not in result or 'INSTRUMENTATION_CODE: 0' not in result:
                    observed=re.findall(r'(?m)^INSTRUMENTATION_RESULT: (stage|moves|reopened|TV598_MENU)=([A-Z0-9_]{1,40}|[0-9]{1,3})$',result)
                    report.setdefault('menu_failure_observations',[]).append(dict(observed));save()
                    raise AssertionError('UI_AUTOMATION_KEY_NOT_WITNESSED')
            old['live_menu_action']=menu_action
            report['menu_driver']=meta;save()
        old['shell']('settings','put','secure','show_ime_with_hard_keyboard','0')
        for record in receipt['apks']:
            if a.api==28 and record['abi']!='armeabi-v7a':continue
            a.abi=record['abi'];row={'abi':a.abi,'cases':[]};report['results'].append(row);save();owned=False
            images=output/a.abi;images.mkdir()
            try:
                ENTRY['installed'](old,a.pair/record['file'],record);owned=True
                with http.server.ThreadingHTTPServer(('127.0.0.1',0),Media) as server:
                    server.files=files;server.hits=set();port='tcp:'+str(server.server_port)
                    old['adb']('reverse','--no-rebind',port,port)
                    threading.Thread(target=server.serve_forever,daemon=True).start()
                    try:
                        for wanted,kinds in lanes:
                            # Independent engine cases must not inherit a prior fixture's
                            # saved end position. Reset only this verified disposable app.
                            assert old['shell']('pm','clear',PACKAGE)=='Success','MEDIA_ENGINE_TEST_RESET'
                            engine(old,wanted)
                            observed_output=output_mode(old,force_texture=mode=='mpv-texture-comparison')
                            bg_setting=runpy.run_path(str(Path(__file__).with_name('android-background-ui.py')))['setting'](old,PACKAGE) if a.background_ui else None
                            engine_pid=old['shell']('pidof',PACKAGE)
                            for kind_index,kind in enumerate(kinds):
                                case={'kind':kind,'engine_setting':wanted,'output_setting':observed_output,'state':'STARTED'};row['cases'].append(case);save()
                                if bg_setting is not None:case['background_setting']=bg_setting
                                try:
                                    target_images=images
                                    if a.subtitle_resume:
                                        assert old['shell']('pidof',PACKAGE)==engine_pid,'SUBTITLE_RESUME_PROCESS'
                                        if kind_index:assert row['cases'][0]['state']=='PASS','SUBTITLE_RESUME_INITIAL_NOT_PASSED'
                                        target_images=images/('initial' if not kind_index else 'resume');target_images.mkdir()
                                    case.update(playback(old,a,target_images,server,kind,wanted,case))
                                    if a.subtitle_resume and kind_index:
                                        previous=row['cases'][0]['position_ms'][-1];current=case['position_ms'][0]
                                        assert current>previous+5000 and old['shell']('pidof',PACKAGE)==engine_pid,'SUBTITLE_RESUME_POSITION_NOT_WITNESSED'
                                        case['ordinary_resume']={'state':'PASS','previous_playing_ms':previous,'reopened_playing_ms':current,'same_pid':True,'scope':'ordinary exit and same VIEW reopen, persisted later position and rendered short cues; no injected seek/history or long unindexed cue claim'}

                                except Exception as error:
                                    if a.subtitle_ui or a.controls_ui:
                                        try:runpy.run_path(str(Path(__file__).with_name('android-subtitle-ui.py')))['diagnose'](old,a,case,PACKAGE,images)
                                        except Exception as observation:case['failure_observation']=type(observation).__name__
                                    case.update(state='FAIL',failure=str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__)
                                    old['shell']('am','force-stop',PACKAGE,check=False);old['start']()
                                print('TV598_MEDIA_CASE',a.abi,wanted,kind,case['state'],case.get('failure',''),flush=True)
                                save()
                    finally:server.shutdown();old['adb']('reverse','--remove',port,check=False)
            except Exception as error:
                row['failure']=str(error) if re.fullmatch('[A-Z0-9_]{1,100}',str(error)) else type(error).__name__;save()
            finally:
                if not owned:
                    try:
                        path=old['shell']('pm','path',PACKAGE,check=False).stdout.strip()
                        if re.fullmatch(r'package:/data/app/[\w+/~.=-]+/base\.apk',path):
                            owned=old['shell']('sha256sum',path[8:]).split()[0]==record['sha256']
                    except Exception:pass
                if owned:row['cleanup']=old['adb']('uninstall',PACKAGE,check=False).returncode==0
                save()
        expected=sum(len(kinds) for _,kinds in lanes)
        assert len(report['results'])==(2 if a.api==30 else 1) and all(r.get('cleanup') and len(r['cases'])==expected and all(c['state']=='PASS' for c in r['cases']) for r in report['results']),'MEDIA_ACCEPTANCE_INCOMPLETE'
    finally:
        if automation_owned:
            report['menu_driver_cleanup']=old['adb']('uninstall','org.fingmi.tv598uiautomation',check=False).returncode==0
        if proc is not None:
            old['adb']('emu','kill',check=False)
            try:proc.wait(timeout=20)
            except sp.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
        old['adb']('kill-server',check=False);save()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['fixtures','isolated']);p.add_argument('root',type=Path);p.add_argument('--sdk',type=Path);p.add_argument('--reference',type=Path);p.add_argument('--pair',type=Path);p.add_argument('--source');p.add_argument('--api',type=int,choices=[28,30],default=30);p.add_argument('--plan',type=Path);p.add_argument('--duration',type=int,choices=[60,180],default=60);p.add_argument('--subtitle-pair',action='store_true');a=p.parse_args()
    if a.action=='fixtures':fixtures(a.root,a.duration,a.subtitle_pair)
    else:run(a)
