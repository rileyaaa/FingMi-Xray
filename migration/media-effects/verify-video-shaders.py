#!/usr/bin/env python3
"""Execute the actual GLSL strings from the rebuilt effect AAR on headless Mesa.

This is real GLES pixel evidence for the fixed SDR shader algorithms, not
Android GlProgram/lifecycle, MediaCodec or physical GPU/device evidence.
The runner-only provisioner supplies verified Ubuntu Mesa libraries; no
fallback to simulated GL is allowed.
"""
import ctypes as C
from io import BytesIO
import hashlib
import math
import os
from pathlib import Path
import re
import runpy
import struct
import sys
import textwrap
from zipfile import ZipFile

def need(ok, why):
    if not ok:
        raise RuntimeError('SDR shader gate: ' + why)

def class_strings(data):
    need(data[:4] == b'\xca\xfe\xba\xbe', 'invalid class magic')
    count = struct.unpack_from('>H', data, 8)[0]
    pos, index = 10, 1
    utf8, strings = {}, []
    while index < count:
        tag = data[pos]
        pos += 1
        if tag == 1:
            size = struct.unpack_from('>H', data, pos)[0]
            pos += 2
            utf8[index] = data[pos:pos+size]
            pos += size
        elif tag == 8:
            strings.append(struct.unpack_from('>H', data, pos)[0])
            pos += 2
        elif tag in (7, 16, 19, 20):
            pos += 2
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            pos += 4
        elif tag in (5, 6):
            pos += 8
            index += 1
        elif tag == 15:
            pos += 3
        else:
            raise RuntimeError('unsupported class constant tag ' + str(tag))
        need(pos <= len(data), 'truncated class constant pool')
        index += 1
    return [utf8[i] for i in strings]

def shaders(aar, history):
    out = {}
    with ZipFile(aar) as z, ZipFile(BytesIO(z.read('classes.jar'))) as jar:
        for name, marker in (
            ('VideoAdjustShaderProgram', b'attribute vec4 aFramePosition;'),
            ('ColorToneAdjustShaderProgram', b'precision highp float;'),
            ('DetailAdjustShaderProgram', b'precision highp float;'),
        ):
            original = (history / (name + '.java')).read_text(encoding='utf-8')
            match = re.findall(r'(?:VERTEX_SHADER|FRAGMENT_SHADER) = """\n(.*?)\n            """;', original, re.S)
            need(len(match) == 1, 'original text block identity ' + name)
            expected = (textwrap.dedent(match[0]) + '\n').encode('ascii')
            values = [v for v in class_strings(jar.read('androidx/media3/effect/' + name + '.class'))
                      if v.startswith(marker)]
            need(values == [expected], 'actual class GLSL differs from fixed original ' + name)
            out[name] = values[0]
    print('PASS_VIDEO_EFFECTS_ACTUAL_AAR_GLSL_BYTE_PARITY', len(out), flush=True)
    return out

I, U, F, P = C.c_int, C.c_uint, C.c_float, C.c_void_p
S = C.c_char_p
class Gles:
    def __init__(self):
        helper = Path(__file__).resolve().with_name('prepare-runner-egl.py')
        data = helper.read_bytes()
        need(hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
             == 'd59c085d890ce7585a8e4f86125fdb40728eb8b8', 'runner Mesa provisioner identity')
        self.provenance = runpy.run_path(str(helper))
        need(os.environ.get('EGL_PLATFORM')=='surfaceless'
             and os.environ.get('LIBGL_ALWAYS_SOFTWARE')=='1'
             and not any(os.environ.get(k) for k in ('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT')),
             'use the verified runner Mesa provisioner')
        self.egl = C.CDLL(os.environ['FINGMI_EGL_LIB'])
        self.gl = C.CDLL(os.environ['FINGMI_GLES_LIB'])
        self.display = self.surface = self.context = None
        self.programs = []
        self.shaders = []
        self.texture = U()
        self.vertices = U()
        for name, result, args in [
            ('eglGetDisplay',P,[P]), ('eglInitialize',U,[P,C.POINTER(I),C.POINTER(I)]),
            ('eglBindAPI',U,[U]), ('eglChooseConfig',U,[P,C.POINTER(I),C.POINTER(P),I,C.POINTER(I)]),
            ('eglCreatePbufferSurface',P,[P,P,C.POINTER(I)]),
            ('eglCreateContext',P,[P,P,P,C.POINTER(I)]),
            ('eglMakeCurrent',U,[P,P,P,P]), ('eglDestroyContext',U,[P,P]),
            ('eglDestroySurface',U,[P,P]), ('eglTerminate',U,[P]),
            ('eglGetError',I,[]),
        ]:
            self.bind(self.egl,name,result,args)
        for name, result, args in [
            ('glGetString',S,[U]), ('glGetError',U,[]), ('glDisable',None,[U]),
            ('glCreateShader',U,[U]), ('glShaderSource',None,[U,I,C.POINTER(S),C.POINTER(I)]),
            ('glCompileShader',None,[U]), ('glGetShaderiv',None,[U,U,C.POINTER(I)]),
            ('glGetShaderInfoLog',None,[U,I,C.POINTER(I),P]), ('glDeleteShader',None,[U]),
            ('glCreateProgram',U,[]), ('glAttachShader',None,[U,U]), ('glLinkProgram',None,[U]),
            ('glGetProgramiv',None,[U,U,C.POINTER(I)]), ('glGetProgramInfoLog',None,[U,I,C.POINTER(I),P]),
            ('glDeleteProgram',None,[U]), ('glUseProgram',None,[U]),
            ('glGenBuffers',None,[I,C.POINTER(U)]), ('glBindBuffer',None,[U,U]),
            ('glBufferData',None,[U,C.c_ssize_t,P,U]), ('glDeleteBuffers',None,[I,C.POINTER(U)]),
            ('glGenTextures',None,[I,C.POINTER(U)]), ('glDeleteTextures',None,[I,C.POINTER(U)]),
            ('glActiveTexture',None,[U]), ('glBindTexture',None,[U,U]),
            ('glTexParameteri',None,[U,U,I]), ('glTexImage2D',None,[U,I,I,I,I,I,U,U,P]),
            ('glPixelStorei',None,[U,I]), ('glViewport',None,[I,I,I,I]),
            ('glGetAttribLocation',I,[U,S]), ('glVertexAttribPointer',None,[U,I,U,C.c_ubyte,I,P]),
            ('glEnableVertexAttribArray',None,[U]), ('glDisableVertexAttribArray',None,[U]),
            ('glGetUniformLocation',I,[U,S]), ('glUniform1i',None,[I,I]), ('glUniform1f',None,[I,F]),
            ('glUniform2f',None,[I,F,F]), ('glUniformMatrix4fv',None,[I,I,C.c_ubyte,C.POINTER(F)]),
            ('glDrawArrays',None,[U,I,I]), ('glFinish',None,[]),
            ('glReadPixels',None,[I,I,I,I,U,U,P]),
        ]:
            self.bind(self.gl,name,result,args)

    @staticmethod
    def bind(lib,name,result,args):
        method = getattr(lib,name)
        method.restype = result
        method.argtypes = args

    def egl_ok(self, ok, stage):
        need(ok, stage + ' EGL error 0x%x' % self.egl.eglGetError())

    def open(self):
        e,g=self.egl,self.gl
        self.display=e.eglGetDisplay(None)
        self.egl_ok(self.display,'surfaceless display')
        major,minor=I(),I()
        self.egl_ok(e.eglInitialize(self.display,C.byref(major),C.byref(minor)),'EGL init')
        self.egl_ok(e.eglBindAPI(0x30A0),'GLES API')
        # Pbuffer, ES2, 8-bit RGBA, no native window or physical GPU.
        attrs=(I*13)(0x3033,1,0x3040,4,0x3024,8,0x3023,8,0x3022,8,0x3021,8,0x3038)
        config,n=P(),I()
        self.egl_ok(e.eglChooseConfig(self.display,attrs,C.byref(config),1,C.byref(n)) and n.value==1,'EGL config')
        self.surface=e.eglCreatePbufferSurface(self.display,config,(I*5)(0x3057,3,0x3056,3,0x3038))
        self.egl_ok(self.surface,'3x3 pbuffer')
        self.context=e.eglCreateContext(self.display,config,None,(I*3)(0x3098,2,0x3038))
        self.egl_ok(self.context,'ES2 context')
        self.egl_ok(e.eglMakeCurrent(self.display,self.surface,self.surface,self.context),'make current')
        renderer=(g.glGetString(0x1F01) or b'').decode('ascii','replace')
        need(any(s in renderer.lower() for s in ('llvmpipe','softpipe','swrast')), 'not Mesa software renderer')
        print('SDR_GL_ACTUAL_BACKEND', re.sub(r'[^A-Za-z0-9 ().,_+-]','?',renderer)[:160], flush=True)
        self.provenance['record_loaded']()
        g.glDisable(0x0BD0)  # DITHER
        g.glViewport(0,0,3,3)
        g.glGenTextures(1,C.byref(self.texture))
        need(self.texture.value!=0,'texture allocation')
        g.glActiveTexture(0x84C0)
        g.glBindTexture(0x0DE1,self.texture)
        for param,value in ((0x2801,0x2600),(0x2800,0x2600),(0x2802,0x812F),(0x2803,0x812F)):
            g.glTexParameteri(0x0DE1,param,value)
        g.glPixelStorei(0x0CF5,1)
        g.glPixelStorei(0x0D05,1)
        g.glGenBuffers(1,C.byref(self.vertices))
        need(self.vertices.value!=0,'vertex buffer allocation')
        g.glBindBuffer(0x8892,self.vertices)
        coords=(F*16)(-1,-1,0,1, 1,-1,0,1, -1,1,0,1, 1,1,0,1)
        g.glBufferData(0x8892,C.sizeof(coords),C.cast(coords,P),0x88E4)
        self.check('context setup')

    def check(self, stage):
        error=self.gl.glGetError()
        need(error==0,stage+' GL error 0x%x'%error)

    def compile(self, shader_type, source):
        g=self.gl
        shader=g.glCreateShader(shader_type)
        need(shader!=0,'create shader')
        self.shaders.append(shader)
        value=S(source)
        length=I(len(source))
        g.glShaderSource(shader,1,C.byref(value),C.byref(length))
        g.glCompileShader(shader)
        ok=I()
        g.glGetShaderiv(shader,0x8B81,C.byref(ok))
        if not ok.value:
            log=C.create_string_buffer(2048)
            g.glGetShaderInfoLog(shader,len(log),None,log)
            raise RuntimeError('actual GLSL compile failed: '+log.value.decode('ascii','replace'))
        return shader

    def program(self, vertex, fragment):
        g=self.gl
        p=g.glCreateProgram()
        need(p!=0,'create program')
        self.programs.append(p)
        g.glAttachShader(p,self.compile(0x8B31,vertex))
        g.glAttachShader(p,self.compile(0x8B30,fragment))
        g.glLinkProgram(p)
        ok=I()
        g.glGetProgramiv(p,0x8B82,C.byref(ok))
        if not ok.value:
            log=C.create_string_buffer(2048)
            g.glGetProgramInfoLog(p,len(log),None,log)
            raise RuntimeError('actual GLSL link failed: '+log.value.decode('ascii','replace'))
        self.check('program linked')
        return p

    def draw(self, p, pixels, matrix=None, gamma=1., hue=0., sharp=0., threshold=.03, shadow=0.):
        g=self.gl
        need(len(pixels)==36,'input must be 3x3 RGBA')
        source=(C.c_ubyte*36).from_buffer_copy(pixels)
        g.glUseProgram(p)
        g.glTexImage2D(0x0DE1,0,0x1908,3,3,0,0x1908,0x1401,C.cast(source,P))
        def loc(name):
            index=g.glGetUniformLocation(p,name.encode('ascii'))
            need(index>=0,'missing actual uniform '+name)
            return index
        g.glUniform1i(loc('uTexSampler'),0)
        if matrix is not None:
            g.glUniformMatrix4fv(loc('uColorMatrix'),1,0,(F*16)(*matrix))
            g.glUniform1f(loc('uGamma'),gamma)
            g.glUniform1f(loc('uHue'),hue)
        else:
            g.glUniform2f(loc('uTexelSize'),1/3,1/3)
            g.glUniform1f(loc('uSharpness'),sharp)
            g.glUniform1f(loc('uThreshold'),threshold)
            g.glUniform1f(loc('uShadowLift'),shadow)
        attr=g.glGetAttribLocation(p,b'aFramePosition')
        need(attr>=0,'actual frame position attribute absent')
        g.glBindBuffer(0x8892,self.vertices)
        g.glVertexAttribPointer(attr,4,0x1406,0,0,None)
        g.glEnableVertexAttribArray(attr)
        g.glDrawArrays(0x0005,0,4)
        g.glFinish()
        out=(C.c_ubyte*36)()
        g.glReadPixels(0,0,3,3,0x1908,0x1401,C.cast(out,P))
        g.glDisableVertexAttribArray(attr)
        self.check('actual draw/readback')
        return bytes(out)

    def close(self):
        e,g=self.egl,self.gl
        if self.context:
            for p in self.programs:
                g.glDeleteProgram(p)
            for shader in self.shaders:
                g.glDeleteShader(shader)
            if self.texture.value:
                g.glDeleteTextures(1,C.byref(self.texture))
            if self.vertices.value:
                g.glDeleteBuffers(1,C.byref(self.vertices))
            e.eglMakeCurrent(self.display,None,None,None)
            e.eglDestroyContext(self.display,self.context)
        if self.surface:
            e.eglDestroySurface(self.display,self.surface)
        if self.display:
            e.eglTerminate(self.display)

def clamp(x):
    return min(1.,max(0.,x))

def smooth(a,b,x):
    v=clamp((x-a)/(b-a))
    return v*v*(3-2*v)

def matrix(sat=1.,contrast=1.,brightness=0.,red=1.,blue=1.):
    r,g,b=.2126,.7152,.0722
    inv=1-sat
    o=brightness+.5*(1-contrast)
    return [(r*inv+sat)*contrast*red,r*inv*contrast,r*inv*contrast*blue,0,
            g*inv*contrast*red,(g*inv+sat)*contrast,g*inv*contrast*blue,0,
            b*inv*contrast*red,b*inv*contrast,(b*inv+sat)*contrast*blue,0,
            o*red,o,o*blue,1]

def color_oracle(pixels,m,gamma,hue):
    out=[]
    for i in range(0,len(pixels),4):
        x=[v/255 for v in pixels[i:i+3]]+[1]
        r,g,b=[clamp(sum(m[j+4*k]*x[k] for k in range(4))) for j in range(3)]
        r,g,b=[v**(1/gamma) for v in (r,g,b)]
        if hue:
            y=.299*r+.587*g+.114*b
            a=.596*r-.274*g-.322*b
            q=.211*r-.523*g+.312*b
            angle=math.radians(hue)
            aa=a*math.cos(angle)-q*math.sin(angle)
            qq=a*math.sin(angle)+q*math.cos(angle)
            r,g,b=[clamp(v) for v in (y+.956*aa+.621*qq,y-.272*aa-.647*qq,y-1.106*aa+1.703*qq)]
        out.extend([round(255*v) for v in (r,g,b)]+[pixels[i+3]])
    return bytes(out)

def detail_oracle(pixels,sharp,threshold,shadow):
    def get(x,y):
        i=(min(2,max(0,y))*3+min(2,max(0,x)))*4
        return [v/255 for v in pixels[i:i+3]]
    out=[]
    for y in range(3):
        for x in range(3):
            c=get(x,y)
            if sharp:
                neighbours=[get(x-1,y),get(x+1,y),get(x,y-1),get(x,y+1)]
                edge=[c[j]*4-sum(v[j] for v in neighbours) for j in range(3)]
                mask=smooth(threshold,2*threshold+.0001,max(abs(v) for v in edge))
                c=[clamp(c[j]+edge[j]*sharp*mask) for j in range(3)]
            if shadow:
                luma=sum(v*w for v,w in zip(c,(.2126,.7152,.0722)))
                weight=1-smooth(.08,.55,luma)
                c=[clamp(v+(1-v)*shadow*weight) for v in c]
            out.extend([round(255*v) for v in c]+[pixels[(y*3+x)*4+3]])
    return bytes(out)

def verify(aar,history):
    src=shaders(aar,history)
    vertex=src['VideoAdjustShaderProgram']
    driver=Gles()
    try:
        driver.open()
        color=driver.program(vertex,src['ColorToneAdjustShaderProgram'])
        detail=driver.program(vertex,src['DetailAdjustShaderProgram'])
        pixels=bytes([40,60,80,200, 60,80,100,127, 70,100,140,155,
                      80,70,50,210, 110,90,80,170, 75,85,95,255,
                      30,50,90,130, 45,70,110,180, 80,110,150,230])
        count=0
        def check(actual,expected,label):
            nonlocal count
            need(len(actual)==len(expected)==36 and
                 all(abs(a-b)<=(0 if i%4==3 else 2) for i,(a,b) in enumerate(zip(actual,expected))),
                 'pixel mismatch '+label)
            count+=1
        for name,m,gamma,hue in (
            ('neutral',matrix(),1,0),('desaturate',matrix(0),1,0),
            ('contrast-temperature',matrix(1.1,1.2,.02,1.1,.9),1,0),
            ('gamma',matrix(),2,0),('hue',matrix(),1,90),
            ('live-neutral',matrix(),1,0),
        ):
            check(driver.draw(color,pixels,m,gamma,hue),color_oracle(pixels,m,gamma,hue),name)
        for name,sharp,threshold,shadow in (
            ('neutral-detail',0,.03,0),('sharpen',.4,.03,0),
            ('threshold-gate',.4,1.,0),('shadow',0,.03,.2),
            ('combined',.3,.02,.1),('live-neutral-detail',0,.03,0),
        ):
            check(driver.draw(detail,pixels,sharp=sharp,threshold=threshold,shadow=shadow),
                  detail_oracle(pixels,sharp,threshold,shadow),name)
        need(count==12 and len(driver.programs)==2,'shader test case count')
        print('PASS_SDR_ACTUAL_MESA_GLES_PIXEL_CASES',count,'TWO_REUSED_PROGRAMS_NO_ANDROID_DEVICE',flush=True)
    finally:
        driver.close()

if __name__=='__main__':
    need(len(sys.argv)==3,'usage: verify-video-shaders.py effect-aar historical-source-directory')
    verify(Path(sys.argv[1]),Path(sys.argv[2]))
