# Local system libass ABI diagnostic, not the product JNI.
import ctypes as C
import hashlib
from pathlib import Path
L = Path('/usr/lib/x86_64-linux-gnu/libass.so.9').resolve()
a = C.CDLL(str(L)); p=C.c_void_p; i=C.c_int; s=C.c_char_p; q=C.c_longlong

def bind(n, restype, *args):
    f=getattr(a,n);f.restype=restype;f.argtypes=list(args);return f
init=bind('ass_library_init',p);done=bind('ass_library_done',None,p)
ri=bind('ass_renderer_init',p,p);rd=bind('ass_renderer_done',None,p)
nt=bind('ass_new_track',p,p);ft=bind('ass_free_track',None,p)
fonts=bind('ass_set_fonts',None,p,s,s,i,s,i);size=bind('ass_set_frame_size',None,p,i,i)
header=bind('ass_process_codec_private',None,p,s,i)
chunk=bind('ass_process_chunk',None,p,s,i,q,q);flush=bind('ass_flush_events',None,p)
class Image(C.Structure): pass
Image._fields_=[('w',i),('h',i),('stride',i),('bitmap',p),('color',C.c_uint32),('x',i),('y',i),('next',C.POINTER(Image)),('type',i)]
render=bind('ass_render_frame',C.POINTER(Image),p,p,q,C.POINTER(i))
H=b'''[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\nStyle: Default,DejaVu Sans,36,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,20,20,20,1\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n'''
class State:
    def __init__(self):
        self.l=init();self.r=ri(self.l);self.t=nt(self.l);assert self.l and self.r and self.t
        fonts(self.r,None,b'DejaVu Sans',1,None,1);size(self.r,640,360);header(self.t,H,len(H))
    def add(self,text,start,duration,order=0):
        data=(f'{order},0,Default,,0,0,0,,{text}').encode();chunk(self.t,data,len(data),start,duration)
    def frame(self,ms):
        changed=i();v=render(self.r,self.t,ms,C.byref(changed));h=hashlib.sha256();n=0
        while v:
            x=v.contents;assert 0<x.w<=640 and 0<x.h<=360 and x.stride>=x.w and x.bitmap
            for row in range(x.h):h.update(C.string_at(x.bitmap+row*x.stride,x.w))
            h.update(str((x.x,x.y,x.w,x.h,x.color,x.type)).encode());n+=1;assert n<=4096;v=x.next
        return n,h.hexdigest()
    def close(self):ft(self.t);rd(self.r);done(self.l)
x,y=State(),State()
try:
    x.add('OLD',2000,1000);y.add('NEXT DIFFERENT',2000,1000)
    before=x.frame(1999);old=x.frame(2000);next_=y.frame(2000)
    checks=[before[0]==0,old[0]>0,next_[0]>0,old!=next_,x.frame(2999)==old,x.frame(3000)[0]==0,x.frame(2000)==old]
    flush(x.t);checks.extend([x.frame(2000)[0]==0,y.frame(2000)==next_]);x.add('OLD',2000,1000);checks.extend([x.frame(2000)==old,y.frame(2000)==next_]);assert all(checks)
    print('PASS_SYSTEM_LIBASS_RASTER',len(checks),'NOT_PRODUCT_JNI',hashlib.sha256(L.read_bytes()).hexdigest(), 'old',old,'next',next_)
finally:x.close();y.close()
