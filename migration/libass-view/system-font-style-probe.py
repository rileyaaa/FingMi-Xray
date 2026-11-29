#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""System libass 0.17.3 counterexample, no product JNI/Android claim.
Synthetic fonts contain only generated outlines, no imported font payload.
ASS_Style fields checked against libass 0.17.3 and fixed a6613d25 headers.
"""
import ctypes as C
import ctypes.util
import hashlib
import json
from pathlib import Path
import tempfile
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTCollection, TTFont

P, I, S, Q = C.c_void_p, C.c_int, C.c_char_p, C.c_longlong
LIB = 'libass.so.9'
a = C.CDLL(LIB)

def bind(name, result, *args):
    f = getattr(a, name)
    f.restype = result
    f.argtypes = list(args)
    return f

version = bind('ass_library_version', I)
init = bind('ass_library_init', P)
done = bind('ass_library_done', None, P)
ri = bind('ass_renderer_init', P, P)
rd = bind('ass_renderer_done', None, P)
nt = bind('ass_new_track', P, P)
ft = bind('ass_free_track', None, P)
fonts = bind('ass_set_fonts', None, P, S, S, I, S, I)
add_font = bind('ass_add_font', None, P, S, S, I)
size = bind('ass_set_frame_size', None, P, I, I)
storage = bind('ass_set_storage_size', None, P, I, I)
header = bind('ass_process_codec_private', None, P, S, I)
chunk = bind('ass_process_chunk', None, P, S, I, Q, Q)

class Image(C.Structure):
    pass

Image._fields_ = [('w', I), ('h', I), ('stride', I), ('bitmap', P),
                  ('color', C.c_uint32), ('x', I), ('y', I),
                  ('next', C.POINTER(Image)), ('type', I)]
render = bind('ass_render_frame', C.POINTER(Image), P, P, Q, C.POINTER(I))

class Style(C.Structure):
    _fields_ = [('Name', S), ('FontName', S), ('FontSize', C.c_double),
                *[(n, C.c_uint32) for n in ('PrimaryColour', 'SecondaryColour', 'OutlineColour', 'BackColour')],
                *[(n, I) for n in ('Bold', 'Italic', 'Underline', 'StrikeOut')],
                *[(n, C.c_double) for n in ('ScaleX', 'ScaleY', 'Spacing', 'Angle')],
                ('BorderStyle', I), ('Outline', C.c_double), ('Shadow', C.c_double),
                *[(n, I) for n in ('Alignment', 'MarginL', 'MarginR', 'MarginV', 'Encoding', 'treat_fontname_as_pattern')],
                ('Blur', C.c_double), ('Justify', I)]

override = bind('ass_set_selective_style_override', None, P, C.POINTER(Style))
enabled = bind('ass_set_selective_style_override_enabled', None, P, I)

FAMILY = 'FingMiFixtureSameFamily'
PS = FAMILY + '-Regular'
GREEN = 0x00ff0000
WHITE = 0xffffff00
RED = 0xff000000

def glyph(points):
    pen = TTGlyphPen(None)
    if points:
        pen.moveTo(points[0])
        for point in points[1:]:
            pen.lineTo(point)
        pen.closePath()
    return pen.glyph()


def font(path, shape):
    # Same name/weight/face metadata, visibly distinct outlines and advances.
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(['.notdef', 'space', 'A'])
    fb.setupCharacterMap({32: 'space', 65: 'A'})
    fb.setupGlyf({'.notdef': glyph([]), 'space': glyph([]), 'A': glyph(shape)})
    fb.setupHorizontalMetrics({'.notdef': (500, 0), 'space': (300, 0), 'A': (900, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({'familyName': FAMILY, 'styleName': 'Regular', 'uniqueFontIdentifier': PS,
                       'fullName': FAMILY + ' Regular', 'psName': PS, 'version': 'Version 1.0'})
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
    fb.setupPost()
    fb.setupMaxp()
    # Deterministic synthetic fixture; no current-time font metadata.
    fb.font['head'].created = fb.font['head'].modified = 2082844800
    fb.font.recalcTimestamp = False
    fb.save(str(path))


def collection(path, first, second):
    c = TTCollection()
    c.fonts = [TTFont(str(first), recalcTimestamp=False), TTFont(str(second), recalcTimestamp=False)]
    try:
        c.save(str(path))
    finally:
        for f in c.fonts:
            f.close()


def script(family):
    return (f'[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n'
            '[V4+ Styles]\n'
            'Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,'
            'Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,'
            'Alignment,MarginL,MarginR,MarginV,Encoding\n'
            f'Style: Default,{family},36,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,'
            '0,0,0,0,100,100,0,0,1,0,0,2,20,20,20,1\n'
            '[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n').encode()


class State:
    def __init__(self, path, text='AAAA', *, attachment=False, family=FAMILY):
        self.l = init()
        self.r = ri(self.l)
        self.t = nt(self.l)
        if not all((self.l, self.r, self.t)):
            raise RuntimeError('libass init')
        if attachment:
            data = path.read_bytes()
            add_font(self.l, b'UserSelectedFaceIndex1', data, len(data))
            fonts(self.r, None, family.encode(), 0, None, 1)
        else:
            fonts(self.r, str(path).encode(), None, 0, None, 1)
        size(self.r, 640, 360)
        storage(self.r, 640, 360)
        data = script(family)
        header(self.t, data, len(data))
        data = ('0,0,Default,,0,0,0,,' + text).encode()
        chunk(self.t, data, len(data), 1000, 1000)

    def frame(self, ms=1500):
        changed = I()
        v = render(self.r, self.t, ms, C.byref(changed))
        h = hashlib.sha256()
        colors = set()
        count = pixels = 0
        while v:
            im = v.contents
            assert 0 < im.w <= 640 and 0 < im.h <= 360 and im.stride >= im.w and im.bitmap
            for y in range(im.h):
                row = C.string_at(im.bitmap + y * im.stride, im.w)
                h.update(row)
                pixels += sum(b != 0 for b in row)
            h.update(str((im.x, im.y, im.w, im.h, im.color, im.type)).encode())
            if (im.color & 255) != 255:
                colors.add(im.color)
            count += 1
            assert count <= 4096
            v = im.next
        return {'count': count, 'pixels': pixels, 'colors': sorted(colors), 'sha256': h.hexdigest()}

    def force(self, bits):
        style = Style()
        style.Name = b'Override'
        style.FontName = FAMILY.encode()
        style.FontSize = 36 * 288 / 360
        style.PrimaryColour = style.SecondaryColour = GREEN
        style.OutlineColour = style.BackColour = 0x000000ff
        style.ScaleX = style.ScaleY = 1.0
        style.BorderStyle = 1
        style.Alignment = 2
        style.MarginL = style.MarginR = style.MarginV = 20
        override(self.r, C.byref(style))
        enabled(self.r, bits)

    def close(self):
        ft(self.t)
        rd(self.r)
        done(self.l)


def check(ok, name, rows):
    if not ok:
        raise AssertionError(name)
    rows.append(name)


def run(folder):
    if version() != 0x01703000:
        raise RuntimeError('This system probe is pinned to libass 0.17.3 ABI')
    f0, f1, ab, ba = [folder / n for n in ('a.ttf', 'b.ttf', 'ab.ttc', 'ba.ttc')]
    font(f0, [(0, 0), (650, 0), (650, 700), (0, 700)])
    font(f1, [(0, 0), (650, 0), (325, 700)])
    collection(ab, f0, f1)
    collection(ba, f1, f0)
    rows, results = [], {}
    states = []
    def new(path, text='AAAA', **kwargs):
        s = State(path, text, **kwargs)
        states.append(s)
        return s
    try:
        for n, path in [('standalone0', f0), ('standalone1', f1), ('default_ab', ab), ('default_ba', ba)]:
            results[n] = new(path, family='MissingFamily').frame()
        for n, path in [('attach_ab', ab), ('attach_ba', ba), ('attach0', f0), ('attach1', f1)]:
            results[n] = new(path, attachment=True).frame()
        for n, row in results.items():
            check(row['pixels'] > 0, n + ' nonempty', rows)
        check(results['standalone0'] != results['standalone1'], 'distinct glyph raster positive control', rows)
        check(results['default_ab'] == results['standalone0'], 'default file selects first face not chosen index1', rows)
        check(results['default_ba'] == results['standalone1'], 'reversed collection selects new first face', rows)
        check(results['attach_ab'] == results['attach0'], 'attachment name is not a face selector', rows)
        check(results['attach_ba'] == results['attach1'], 'reversed attachment order selects different first face', rows)
        check(results['attach0'] != results['attach1'], 'same family and metadata do not identify face', rows)
        plain = new(f0, attachment=True)
        pos = new(f0, r'{\pos(300,180)}AAAA', attachment=True)
        inline = new(f0, r'{\1c&H0000FF&}AAAA', attachment=True)
        for n, s in [('plain', plain), ('positioned', pos), ('inline_color', inline)]:
            results[n + '_original'] = s.frame()
            s.force((1 << 9) | (1 << 2) | (1 << 6))
            results[n + '_full_override'] = s.frame()
            enabled(s.r, 0)
            results[n + '_restored'] = s.frame()
            check(results[n + '_restored'] == results[n + '_original'], n + ' override disabled restores exact raster', rows)
        check(GREEN in results['plain_full_override']['colors'] and WHITE in results['plain_original']['colors'],
              'full style applied to plain dialogue positive control', rows)
        check(results['positioned_full_override'] == results['positioned_original'],
              'full style skips explicitly positioned dialogue', rows)
        check(RED in results['inline_color_full_override']['colors'] and GREEN not in results['inline_color_full_override']['colors'],
              'inline color can override full style', rows)
        check(plain.frame(999)['count'] == 0 and plain.frame(2000)['count'] == 0,
              'time boundaries still empty', rows)
    finally:
        for s in reversed(states):
            s.close()
    # /proc maps identifies the actually loaded ELF, not an arbitrary path.
    paths = {line.split()[-1] for line in Path('/proc/self/maps').read_text().splitlines()
             if '/libass.so.' in line and line.split()[-1].startswith('/')}
    assert len(paths) == 1
    loaded = Path(paths.pop())
    report = {'scope': 'SYSTEM_LIBASS_ONLY_NOT_PRODUCT_JNI', 'version': hex(version()),
              'library_sha256': hashlib.sha256(loaded.read_bytes()).hexdigest(),
              'fixture_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (f0, f1, ab, ba)},
              'checks': rows, 'raster': results}
    print(json.dumps(report, indent=2, sort_keys=True))
    print('PASS_SYSTEM_LIBASS_FONT_STYLE_COUNTEREXAMPLES', len(rows), flush=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='libass-appearance-') as tmp:
        run(Path(tmp))
