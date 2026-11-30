import contextlib
import io
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

p = runpy.run_path(str(Path(__file__).with_name('payload-audit.py')))

def archive(items, year=2020):
    f = io.BytesIO()
    with ZipFile(f, 'w') as z:
        for name, raw in items:
            z.writestr(ZipInfo(name, (year, 1, 1, 0, 0, 0)), raw)
    return f.getvalue()

def aar(classes, meta=(), payload=()):
    return archive([('classes.jar', archive([*classes, *meta])), ('AndroidManifest.xml', b'm'), *payload])

old = aar([('p/A.class', b'a')], [('META-INF/x', b'x')], [('jni/lib.so', b'n')])
new = aar([('p/A.class', b'b'), ('p/B.class', b'c')], [('META-INF/x', b'x')], [('jni/lib.so', b'n')])

def check(a, b, count, names=(), nested=None):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert p['report']('fixture', a, b) == count
    rows = [json.loads(l.split(' ', 1)[1]) for l in buf.getvalue().splitlines() if l.startswith('SCOPED_ISO_PAYLOAD_MEMBER ')]
    assert [(r['level'], r['name']) for r in rows] == list(names), rows
    if nested is not None:
        row = next(json.loads(l.split(' ', 1)[1]) for l in buf.getvalue().splitlines() if l.startswith('SCOPED_ISO_PAYLOAD_NESTED '))
        assert row['member_byte_changes'] == nested
    return rows

check(old, new, 0)
for meta, payload, name, level in [
    ([('META-INF/x', b'y')], [('jni/lib.so', b'n')], 'META-INF/x', 'classes.jar'),
    ([('META-INF/x', b'x'), ('p/new/', b'')], [('jni/lib.so', b'n')], 'p/new/', 'classes.jar'),
    ([], [('jni/lib.so', b'n')], 'META-INF/x', 'classes.jar'),
    ([('META-INF/x', b'x')], [('jni/lib.so', b'z')], 'jni/lib.so', 'aar'),
]:
    rows = check(old, aar([('p/A.class', b'a')], meta, payload), 1, [(level, name)])
    assert rows[0]['old'] != rows[0]['new']
a = aar([('p/A.class', b'a')], payload=[('annotations.zip', archive([('p/annotations.xml', b'x')]))])
b = aar([('p/A.class', b'a')], payload=[('annotations.zip', archive([('p/annotations.xml', b'x')], 2021))])
check(a, b, 1, [('aar', 'annotations.zip')], 0)
c = aar([('p/A.class', b'a')], payload=[('annotations.zip', archive([('p/annotations.xml', b'y')]))])
check(a, c, 1, [('aar', 'annotations.zip'), ('aar:annotations.zip', 'p/annotations.xml')], 1)
with TemporaryDirectory() as d:
    f = Path(d).resolve() / 'input.aar'
    f.write_bytes(old)
    assert p['snapshot'](f, p['digest'](old)) == old
    for path, sha in [(f, '0'*64), (f.with_name('absent'), p['digest'](old))]:
        try: p['snapshot'](path, sha)
        except RuntimeError: pass
        else: raise AssertionError('snapshot false accept')
print('PASS 7 payload cases, 1 valid snapshot, 2 snapshot negatives')
