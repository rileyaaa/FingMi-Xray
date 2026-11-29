#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Actual projected sources, with isolated host fixtures (not Android/libmpv)."""
import hashlib
from pathlib import Path
import re
import runpy
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'mpv-surface-attachment/local-contract.py'
# The previous attachment fixture is reused only for dependency stubs/helpers.
raw = OLD.read_bytes()
if hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() != 'f6a6cd8ab3b9364f10f0105a0787f43781a91617':
    raise RuntimeError('attachment fixture drift')
old = runpy.run_path(str(OLD))
require, fixed, put, run, ok, variants = (old[k] for k in ('require','fixed','put','run','ok','variants'))
JNI = 'app/src/main/jni/'
MPV = 'androidx/media3/mpvplayer/'
NATIVE = {'request.cpp':'8771cbbf9533f815a459b3b6fab02f1e8ac34217',
          'request.h':'5ac5b0711b2f8c3261795bf1812756cf4380cf34',
          'render.cpp':'f5f83bc5eddd94bc4e5e4a5e04af51e6b95030cd'}
JAVA = {'nativebridge/MpvClient.java':'90f6af9a99a6190ec2d2751e1b6b4647b9b8c680',
        'video/MpvNativeSurface.java':'b948788914a9153a25899a4298929badd3ae0382',
        'nativebridge/MpvFileEventOwner.java':'ca148ee3456ae13fe6ce3a3369b5446d70f65582'}

def native(root):
    data = {JNI+n:fixed(root/(JNI+n),oid) for n,oid in NATIVE.items()}
    controls = [('attachment-id',JNI+'request.cpp','request->video_attachment_id != video_surface_request_id ||','false ||'),
                ('same-wid-aba',JNI+'request.cpp','request->surface != *applied_surface ? request->request_id : 0','true ? request->request_id : 0')]
    home=Path(shutil.which('javac')).resolve().parent.parent
    with tempfile.TemporaryDirectory(prefix='mpv-frame-native-') as tmp:
        for label,sources in variants(data,controls):
            folder=Path(tmp)/label;folder.mkdir()
            for p,s in {**old['NATIVE_STUBS'],**sources}.items(): put(folder,p,s)
            exe=folder/'test'
            ok(run(['c++','-std=c++11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-O1','-I',folder,'-I',folder/'include','-I',home/'include','-I',home/'include/linux',HERE/'FrameQueueContract.cpp','-pthread','-o',exe],folder))
            result=run([exe],folder)
            if label=='baseline': print(ok(result))
            else:
                require(result.returncode!=0 and 'Assertion' in result.stdout,label+' not rejected: '+result.stdout)
                print('PASS_OWNED_FRAME_QUEUE_NEGATIVE',label)

def java(root):
    data={MPV+n:fixed(root/(MPV+n),oid) for n,oid in JAVA.items()}
    stubs=old['JAVA_STUBS'].copy();stubs.pop(MPV+'nativebridge/MpvFileEventOwner.java')
    p='is/xyz/mpv/MPVLib.java'
    stubs[p]=stubs[p].replace(' public static long surfaceId,commandId;', ''' public static long surfaceId,commandId,frameId,frameToken,frameAttach,frameWid,frameEntry,cancelToken;public static int frameCalls;public static String frameProperty="0:0:0";
 public static int enqueueVideoFrame(long id,long attach,long wid,long entry,long token,int w,int h){frameId=id;frameAttach=attach;frameWid=wid;frameEntry=entry;frameToken=token;frameCalls++;return 0;}
 public static final class MpvEvent{public static final int MPV_EVENT_START_FILE=6,MPV_EVENT_END_FILE=7,MPV_EVENT_FILE_LOADED=8,MPV_EVENT_SEEK=20,MPV_EVENT_PLAYBACK_RESTART=21;}
 public static final class MpvEndFileReason{public static final int MPV_END_FILE_REASON_REDIRECT=2;}
 public static final class MpvFormat{public static final int MPV_FORMAT_STRING=1;}
''').replace('commandId=id;return 0;}public static int enqueueCommandLongResult','commandId=id;if(cmd[0].equals("android-surface-frame-cancel-owned"))cancelToken=Long.parseLong(cmd[1]);return 0;}public static int enqueueCommandLongResult').replace('String getPropertyString(String p){return null;}','String getPropertyString(String p){return frameProperty;}')
    client=MPV+'nativebridge/MpvClient.java'
    controls=[('optimistic',client,'request.submitted = (request.token + ":" + request.width + ":" + request.height)\n          .equals(MPVLib.getPropertyString(VIDEO_FRAME_PROPERTY));','request.submitted = true;'),
              ('no-ack',client,'if (!request.acknowledged || !ownsVideoFrame(request)) return;','if (!ownsVideoFrame(request)) return;'),
              ('no-retire',MPV+'video/MpvNativeSurface.java','registrationChanging = true;\n    client.setVideoFrameTarget(null, 0, 0);','registrationChanging = true;')]
    expected={'optimistic':'command success is not rendered','no-ack':'publication before command reply not accepted','no-retire':'same object must request new token'}
    with tempfile.TemporaryDirectory(prefix='mpv-frame-java-') as tmp:
        for label,sources in variants(data,controls):
            folder=Path(tmp)/label;folder.mkdir()
            for p,s in stubs.items(): put(folder,p,'package '+p.rsplit('/',1)[0].replace('/','.')+';\n'+s+'\n')
            for p,s in sources.items(): put(folder,p,s)
            classes=folder/'classes';classes.mkdir()
            ok(run(['javac','--release','8','-Xlint:all,-options','-Werror','-d',classes,HERE/'FrameOwnerContract.java',HERE/'FrameSurfaceContract.java',*sorted(folder.rglob('*.java'))],folder))
            result=run(['java','-cp',classes,'androidx.media3.mpvplayer.nativebridge.FrameOwnerContract'],folder)
            if label=='baseline': print(ok(result))
            else:
                require(result.returncode!=0 and 'AssertionError: '+expected[label] in result.stdout,label+' not rejected: '+result.stdout)
                print('PASS_OWNED_FRAME_JAVA_NEGATIVE',label,expected[label])

def core(root, extracted=False):
    # The runner uses the actual fixed source files; a local extracted slice is
    # accepted only with exact pinned Git blob identities, not by a substitute.
    if extracted:
        data={'core-functions.h':fixed(root/'core-functions.h',CORE_SLICE),
              'vo-functions.h':fixed(root/'vo-functions.h',VO_SLICE)}
    else:
        def extract(source,name):
            match=re.search(r'^[^\n]*\b'+name+r'\([^;]*?\)\n\{',source,re.M)
            require(match is not None,'missing function '+name)
            return source[match.start():source.index('\n}',match.end())+2]
        funcs=[]
        for path,oid,names in CORE:
            source=fixed(root/path,oid)
            funcs.extend(extract(source,n) for n in names)
        source=fixed(root/'video/out/vo.c','93754acae3b1388ddc30205008ad2d313cc49c96')
        data={'core-functions.h':'\n\n'.join(funcs)+'\n',
              'vo-functions.h':'\n\n'.join(extract(source,n) for n in ('vo_android_publish_surface_frame','vo_get_android_surface_frame','vo_has_rendered_frame'))+'\n'}
        for name,oid in [('core-functions.h',CORE_SLICE),('vo-functions.h',VO_SLICE)]:
            raw=data[name].encode();require(hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()==oid,'function extraction drift '+name)
    controls=[('wrong-entry','core-functions.h','mpctx->playing->id == entry &&','true &&'),
              ('retained-direct','core-functions.h','request->u.list->num == 5)\n        return;','request->u.list->num == 99)\n        return;'),
              ('stale-draw','core-functions.h','surface_frames_equal(&ctx->drawn, &request) &&\n        (vo->opts->android_surface_frame.u.list->num == 4 || vo_has_rendered_frame(vo)) &&','surface_frames_equal(&ctx->drawn, &request) &&')]
    with tempfile.TemporaryDirectory(prefix='mpv-frame-core-') as tmp:
        for label,sources in variants(data,controls):
            folder=Path(tmp)/label;folder.mkdir()
            for p,s in sources.items(): put(folder,p,s)
            exe=folder/'test'
            ok(run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-I',folder,HERE/'FrameCoreContract.c','-o',exe],folder))
            result=run([exe],folder)
            if label=='baseline':print(ok(result))
            else:
                require(result.returncode!=0 and 'FAIL line ' in result.stdout,label+' not rejected: '+result.stdout)
                print('PASS_OWNED_FRAME_CORE_NEGATIVE',label,result.stdout.strip())

CORE_SLICE = '79caefc15fba8c80f949c28e908071bc0f3f7631'
VO_SLICE = '0519d47266f00c7ca8674030484289dc16a5ab43'
CORE = (
    ('player/command.c','14d2391efd0036c435d29f66080b40acf0ad2b9b',('mp_property_android_surface_frame','android_surface_frame_owner_matches','owns_android_surface_frame','mp_property_owned_android_surface_frame','invalidate_owned_android_surface_frame','cmd_android_surface_frame','cmd_android_surface_frame_for_owner','cmd_android_surface_frame_cancel_owned')),
    ('video/out/android_common.c','250e95417870ca2bd59087f243be73c506b0fca7',('vo_android_parse_surface_frame_request','get_surface_frame_request','vo_android_surface_size','surface_frames_equal','vo_android_surface_frame_drawn','vo_android_surface_frame_presented')),
    ('video/out/vo_mediacodec_embed.c','cf9f087976bdc4da918b15bfd2979e32824b4120',('update_surface_frame',)),
)
if __name__=='__main__':
    require(len(sys.argv)==3 and sys.argv[1] in ('core','core-slice','native','java'),'usage: local-contract.py core|core-slice|native|java root')
    {'core':core,'core-slice':lambda p:core(p,True),'native':native,'java':java}[sys.argv[1]](Path(sys.argv[2]).resolve(strict=True))
