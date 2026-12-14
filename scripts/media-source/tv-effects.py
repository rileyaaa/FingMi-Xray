"""Render the actual public TV shader on a headless Mesa GLES2 pbuffer; no display required."""
import ctypes as c
from pathlib import Path
import sys

I, U, F, P, S = c.c_int, c.c_uint, c.c_float, c.c_void_p, c.c_char_p
egl, gl = c.CDLL("libEGL.so.1"), c.CDLL("libGLESv2.so.2")
data = Path(sys.argv[1])
w, h = 7, 5


def call(lib, name, result, *params):
    fn = getattr(lib, name)
    fn.restype = result
    fn.argtypes = params
    return fn


def check(ok, label):
    if not ok:
        raise ValueError(label)


def ints(*values):
    return (I * len(values))(*values)


def es(name, result, *params):
    return call(gl, "gl" + name, result, *params)


def shader(kind, name):
    handle = es("CreateShader", U, U)(kind)
    text = S((data / name).read_bytes())
    es("ShaderSource", None, U, I, P, P)(handle, 1, c.byref(text), None)
    es("CompileShader", None, U)(handle)
    status = I()
    es("GetShaderiv", None, U, U, P)(handle, 0x8B81, c.byref(status))
    if status.value != 1:
        log = c.create_string_buffer(4096)
        es("GetShaderInfoLog", None, U, I, P, P)(handle, len(log), None, log)
        raise ValueError(log.value.decode())
    return handle


def context():
    display = call(egl, "eglGetPlatformDisplay", P, U, P, P)(0x31DD, None, None)
    check(display and call(egl, "eglInitialize", U, P, P, P)(display, None, None), "Mesa surfaceless EGL")
    config, count = P(), I()
    options = ints(0x3033, 1, 0x3040, 4, 0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3021, 8, 0x3038)
    check(call(egl, "eglChooseConfig", U, P, P, P, I, P)(display, options, c.byref(config), 1,
          c.byref(count)) and count.value == 1, "RGBA config")
    surface = call(egl, "eglCreatePbufferSurface", P, P, P, P)(display, config, ints(0x3057, w, 0x3056, h, 0x3038))
    ctx = call(egl, "eglCreateContext", P, P, P, P, P)(display, config, None, ints(0x3098, 2, 0x3038))
    check(surface and ctx and call(egl, "eglMakeCurrent", U, P, P, P, P)(display, surface, surface, ctx), "GLES2")
    return display


def main():
    display = context()
    program = es("CreateProgram", U)()
    for kind, name in ((0x8B31, "vertex.glsl"), (0x8B30, "fragment.glsl")):
        es("AttachShader", None, U, U)(program, shader(kind, name))
    es("LinkProgram", None, U)(program)
    status = I()
    es("GetProgramiv", None, U, U, P)(program, 0x8B82, c.byref(status))
    check(status.value == 1, "shader link")
    es("UseProgram", None, U)(program)
    es("Viewport", None, I, I, I, I)(0, 0, w, h)
    source = bytes((17 + 37 * i + 49 * (i % 7)) % 256 if i % 4 != 3 else 255 for i in range(w * h * 4))
    texture = U()
    es("GenTextures", None, I, P)(1, c.byref(texture))
    es("BindTexture", None, U, U)(0x0DE1, texture.value)
    for option in (0x2800, 0x2801, 0x2802, 0x2803):
        es("TexParameteri", None, U, U, I)(0x0DE1, option, 0x2600 if option < 0x2802 else 0x812F)
    es("TexImage2D", None, U, I, I, I, I, I, U, U, P)(0x0DE1, 0, 0x1908, w, h, 0, 0x1908, 0x1401, source)
    points = (F * 8)(-1, -1, 1, -1, -1, 1, 1, 1)
    pos = es("GetAttribLocation", I, U, S)(program, b"aPosition")
    es("EnableVertexAttribArray", None, U)(pos)
    es("VertexAttribPointer", None, U, I, U, U, I, P)(pos, 2, 0x1406, 0, 0, points)

    def location(name):
        result = es("GetUniformLocation", I, U, S)(program, name.encode())
        check(result >= 0, name)
        return result

    es("Uniform1i", None, I, I)(location("uSource"), 0)
    es("Uniform2f", None, I, F, F)(location("uPixel"), 1 / w, 1 / h)
    frames = []
    for line in (data / "controls.txt").read_text().splitlines():
        row = [float(s) for s in line.split()]
        check(len(row) == 12, "control count")
        for i, name in enumerate(("uTone", "uTint", "uEdge")):
            es("Uniform4f", None, I, F, F, F, F)(location(name), *row[4 * i:4 * i + 4])
        es("DrawArrays", None, U, I, I)(5, 0, 4)
        output = c.create_string_buffer(len(source))
        es("ReadPixels", None, I, I, I, I, U, U, P)(0, 0, w, h, 0x1908, 0x1401, output)
        check(es("GetError", U)() == 0, "GLES draw")
        check(output.raw[3::4] == source[3::4], "opacity")
        frames.append(output.raw)
    check(len(frames) == 14 and len(set(frames)) == 14, "distinct preset frames")
    check(max(abs(a - b) for a, b in zip(source, frames[0])) <= 1, "neutral frame")
    check(sum(frames[7][0::4]) > sum(frames[8][0::4]) and sum(frames[7][2::4]) < sum(frames[8][2::4]), "temperature")
    print("OPEN_TV_GL", es("GetString", S, U)(0x1F01).decode(), "14/14 preset renders + neutral + alpha + temperature")
    call(egl, "eglTerminate", U, P)(display)


if __name__ == "__main__":
    main()
