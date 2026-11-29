#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay exact geometry sources in isolated host fixtures, never Android/GPU evidence."""
import hashlib
from pathlib import Path
import re
import resource
import runpy
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'mpv-surface-attachment/local-contract.py'
raw = OLD.read_bytes()
if hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() != 'f6a6cd8ab3b9364f10f0105a0787f43781a91617':
    raise RuntimeError('attachment fixture drift')
old = runpy.run_path(str(OLD))
require, fixed, put, run, ok, variants = (old[k] for k in ('require','fixed','put','run','ok','variants'))
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
JNI = 'app/src/main/jni/'
MPV = 'androidx/media3/mpvplayer/'
COMMON = 'androidx/media3/common/VideoGeometry.java'
UI = 'androidx/media3/ui/MpvOsdSurfaceBridge.java'
NATIVE = {'request.cpp':'5c5e6ffdbb5523327e4f565a5369271d0d716063',
          'request.h':'36560b6ea58721690f0ed113e6d9d34a3c87d576',
          'render.cpp':'534dd90232922a1a0948cdf0da3f49106f07da9b'}
JAVA = {'nativebridge/MpvClient.java':'acc49d98ec7e5e143fe2ddd56d746f4955fb3c7b',
        'video/MpvNativeSurface.java':'b948788914a9153a25899a4298929badd3ae0382',
        'nativebridge/MpvFileEventOwner.java':'ca148ee3456ae13fe6ce3a3369b5446d70f65582'}
CORE = (
    ('player/command.c','3f68c2e0d1e8847e3c42ac6e7220724ea3b85ef2',('mp_property_android_surface_frame','android_surface_frame_owner_matches','owns_android_surface_frame','mp_property_owned_android_surface_frame','invalidate_owned_android_surface_frame','cmd_android_surface_frame','cmd_android_surface_frame_for_owner','cmd_android_surface_frame_cancel_owned')),
    ('video/out/android_common.c','ac644cce9833d4cac603eba8a95dc0d75bf0c0aa',('vo_android_parse_surface_frame_request','get_surface_frame_request','vo_android_surface_size','surface_frames_equal','vo_android_surface_frame_drawn','vo_android_surface_frame_presented')),
    ('video/out/vo_mediacodec_embed.c','ab519b34d498738d9e5d032b1134a10b057f1b84',('update_surface_frame',)),
)
SLICES = {'core-functions.h':'52e8ac9e9bed3ebd9d1f11f2bafb90a3ec754081',
          'overlay-functions.h':'b47622036f8b97df7b1479c8011a205066fc75db',
          'vo-functions.h':'0519d47266f00c7ca8674030484289dc16a5ab43'}

def extract(source, name):
    match = re.search(r'^[^\n]*\b'+name+r'\([^;]*?\)\n\{',source,re.M)
    require(match is not None,'missing function '+name)
    return source[match.start():source.index('\n}',match.end())+2]

def compile_cases(data, controls, compile_command, execute_command, marker, prefix, expected, stubs=None):
    with tempfile.TemporaryDirectory(prefix='mpv-geometry-') as temp:
        for label,sources in variants(data,controls):
            folder=Path(temp)/label
            folder.mkdir()
            for p,s in {**(stubs or {}),**sources}.items(): put(folder,p,s)
            ok(run(compile_command(folder),folder))
            result=run(execute_command(folder),folder)
            if label=='baseline':
                output=ok(result)
                require(output.splitlines().count(marker)==1,'baseline marker '+marker)
                print(output,flush=True)
            else:
                require(result.returncode!=0 and expected[label] in result.stdout,
                        'mutant not rejected '+label+': '+result.stdout)
                print(prefix,label,flush=True)

def core(root, slices=False):
    if slices:
        data={n:fixed(root/n,h) for n,h in SLICES.items()}
    else:
        funcs=[]
        for path,oid,names in CORE:
            source=fixed(root/path,oid)
            funcs.extend(extract(source,n) for n in names)
        overlay=fixed(root/'video/out/android_osd_overlay.c','87f1c5a26d4be620f693644f4d1da6ea5086dd3a')
        vo=fixed(root/'video/out/vo.c','93754acae3b1388ddc30205008ad2d313cc49c96')
        data={'core-functions.h':'\n\n'.join(funcs)+'\n',
              'overlay-functions.h':'\n\n'.join(extract(overlay,n) for n in ('android_osd_geometry_from_node','android_osd_owned_geometry_compatible','host_geometry','android_osd_overlay_transforms_video','update_geometry'))+'\n',
              'vo-functions.h':'\n\n'.join(extract(vo,n) for n in ('vo_android_publish_surface_frame','vo_get_android_surface_frame','vo_has_rendered_frame'))+'\n'}
        for name,oid in SLICES.items():
            raw=data[name].encode();require(hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()==oid,'function extraction drift '+name)
    controls=[('native-options','core-functions.h','!android_osd_owned_geometry_compatible(mpctx->opts->vo) ||','false ||'),
              ('active-on-submit','core-functions.h','surface_frames_equal(&ctx->drawn, &request) &&\n        (vo->opts->android_surface_frame.u.list->num != 6 || vo_get_android_video_surface_transform(vo)) &&','surface_frames_equal(&ctx->drawn, &request) &&'),
              ('osd-size','overlay-functions.h','(!owned || (ctx->width == host_res.w && ctx->height == host_res.h))','(!owned || true)'),
              ('cancel-snapshot','core-functions.h','m_config_set_option_node(mpctx->mconfig, bstr0("android-surface-frame"), &empty, 0);','(void)empty;')]
    compile_cases(data,controls,lambda d:['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-I',d,HERE/'GeometryCoreContract.c','-o',d/'test'],lambda d:[d/'test'],
                  'PASS_OWNED_GEOMETRY_CORE checks=53','PASS_OWNED_GEOMETRY_CORE_NEGATIVE',
                  {n:'FAIL line ' for n,_,_,_ in controls})

def native(root):
    data={JNI+n:fixed(root/(JNI+n),oid) for n,oid in NATIVE.items()}
    controls=[('wrong-command',JNI+'request.cpp','geometry.empty() ? "android-surface-frame-for-owner" : "android-surface-frame-for-geometry"','"android-surface-frame-for-owner"')]
    home=Path(shutil.which('javac')).resolve().parent.parent
    compile_cases(data,controls,lambda d:['c++','-std=c++11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-O1','-I',d,'-I',d/'include','-I',home/'include','-I',home/'include/linux',HERE/'GeometryQueueContract.cpp','-pthread','-o',d/'test'],lambda d:[d/'test'],
                  'PASS_OWNED_GEOMETRY_QUEUE checks=12','PASS_OWNED_GEOMETRY_QUEUE_NEGATIVE',
                  {'wrong-command':'Assertion'},old['NATIVE_STUBS'])

def packaged(stubs):
    return {p:'package '+p.rsplit('/',1)[0].replace('/','.')+';\n'+s+'\n' for p,s in stubs.items()}

def common(root):
    return fixed(root/COMMON,'56db257a2ae4753ffab2676c6729f3a9cf382383')

def java(root, common_root):
    data={MPV+n:fixed(root/(MPV+n),oid) for n,oid in JAVA.items()}
    data[COMMON]=common(common_root)
    stubs=old['JAVA_STUBS'].copy()
    stubs.pop(MPV+'nativebridge/MpvFileEventOwner.java')
    p='is/xyz/mpv/MPVLib.java'
    stubs[p]=stubs[p].replace(' public static long surfaceId,commandId;', ''' public static long surfaceId,commandId,frameId,frameToken,frameAttach,frameWid,frameEntry,cancelToken;public static int frameCalls,geometryCalls;public static boolean geometryActive;public static String frameProperty="0:0:0";
 public static int enqueueVideoFrame(long id,long attach,long wid,long entry,long token,int w,int h){frameId=id;frameAttach=attach;frameWid=wid;frameEntry=entry;frameToken=token;frameCalls++;return 0;}
 public static int enqueueVideoGeometryFrame(long id,long attach,long wid,long entry,long token,int w,int h,int vw,int vh,int l,int t,int r,int b,double aspect){geometryCalls++;return enqueueVideoFrame(id,attach,wid,entry,token,w,h);}
 public static final class MpvEvent{public static final int MPV_EVENT_START_FILE=6,MPV_EVENT_END_FILE=7,MPV_EVENT_FILE_LOADED=8,MPV_EVENT_SEEK=20,MPV_EVENT_PLAYBACK_RESTART=21;}
 public static final class MpvEndFileReason{public static final int MPV_END_FILE_REASON_REDIRECT=2;}
 public static final class MpvFormat{public static final int MPV_FORMAT_STRING=1;}
''').replace('commandId=id;return 0;}public static int enqueueCommandLongResult','commandId=id;if(cmd[0].equals("android-surface-frame-cancel-owned"))cancelToken=Long.parseLong(cmd[1]);return 0;}public static int enqueueCommandLongResult').replace('String getPropertyString(String p){return null;}','String getPropertyString(String p){return frameProperty;}').replace('Boolean getPropertyBoolean(String p){return null;}','Boolean getPropertyBoolean(String p){return geometryActive;}')
    stubs['androidx/media3/common/util/UnstableApi.java']='public @interface UnstableApi {}'
    client=MPV+'nativebridge/MpvClient.java'
    controls=[('no-active',client,'&& (request.geometry == null || Boolean.TRUE.equals(getPropertyBoolean(VIDEO_GEOMETRY_ACTIVE)));',';'),
              ('no-token-match',client,'(request.token + ":" + request.width + ":" + request.height)\n            .equals(MPVLib.getPropertyString(VIDEO_FRAME_PROPERTY))','true')]
    compile_cases(data,controls,lambda d:['javac','--release','8','-Xlint:all,-options','-Werror','-d',d/'classes',HERE/'GeometryOwnerContract.java',*sorted(d.rglob('*.java'))],
                  lambda d:['java','-cp',d/'classes','androidx.media3.mpvplayer.nativebridge.GeometryOwnerContract'],
                  'PASS_OWNED_GEOMETRY_JAVA checks=31','PASS_OWNED_GEOMETRY_JAVA_NEGATIVE',
                  {'no-active':'frame without transform-active','no-token-match':'ACK active but no frame'},packaged(stubs))

def ui(root, common_root):
    data={UI:fixed(root/UI,'18afcbf1b37d7d541a504967a8a4f9310aff492b'),COMMON:common(common_root)}
    stubs=runpy.run_path(str(HERE/'ui_fixture.py'))['UI_STUBS']
    controls=[('premature-osd',UI,'layoutOsd(submitted);','layoutOsd(geometry != null);')]
    compile_cases(data,controls,lambda d:['javac','--release','8','-Xlint:all,-options','-Werror','-d',d/'classes',HERE/'GeometryUiContract.java',*sorted(d.rglob('*.java'))],
                  lambda d:['java','-cp',d/'classes','androidx.media3.ui.GeometryUiContract'],
                  'PASS_OWNED_GEOMETRY_UI checks=13','PASS_OWNED_GEOMETRY_UI_NEGATIVE',
                  {'premature-osd':'pending not full'},packaged(stubs))

if __name__=='__main__':
    require(len(sys.argv) in (3,4),'usage: local-contract.py core|core-slice|native ROOT or java|ui ROOT COMMON_ROOT')
    kind=sys.argv[1];root=Path(sys.argv[2]).resolve(strict=True)
    if kind in ('java','ui'):
        require(len(sys.argv)==4,'common source root required')
        {'java':java,'ui':ui}[kind](root,Path(sys.argv[3]).resolve(strict=True))
    else:
        require(len(sys.argv)==3 and kind in ('core','core-slice','native'),'invalid mode')
        {'core':core,'core-slice':lambda p:core(p,True),'native':native}[kind](root)
