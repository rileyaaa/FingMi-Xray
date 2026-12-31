#!/usr/bin/env python3
"""Current wallpaper probe geometry and unchanged rejection thresholds.
Authored raw PNG fixtures only; not an Android pass.
"""
from pathlib import Path
import hashlib,os,runpy,struct,zlib
R=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',R/'test-reference'))
D=runpy.run_path(str(R/'scripts/tv598/android-wallpaper-ui.py'))
p=REF/'scripts/media-source/a06-wallpaper/wall-visible.py'
assert hashlib.sha256(p.read_bytes()).hexdigest()==D['PINS']['a06-wallpaper/wall-visible.py']
P=runpy.run_path(str(p));classify,ordered=D['current_pixels'](P)
def png(colors,tiles=False):
 w,h=320,180;rows=[]
 for y in range(h):
  row=bytearray()
  for x in range(w):
   rgb=colors[(2 if y>=h//2 else 0)+(1 if x>=w//2 else 0)]
   if tiles and w*15//100<=x<=w*30//100 and h*20//100<=y<=h*36//100:rgb=(0,0,0)
   row.extend(rgb)
  rows.append(b'\0'+row)
 def chunk(tag,data):return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(data,zlib.crc32(tag)))
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows)))+chunk(b'IEND',b'')
frames=[png(c,True) for c in P['PAL']]
assert all(P['classify'](f,(320,180)) is None for f in frames)
assert [classify(f,(320,180)) for f in frames]==[0,1,2]
owner=(5002,'window:activity','HomeActivity');kw=dict(owner=owner,gate=1000,geometry=(320,180),kind='original_motion')
pair=((1500,owner,frames[0]),(2200,owner,frames[1]))
assert ordered(pair,**kw)
assert not ordered(((1500,owner,frames[0]),(2200,owner,frames[0])),**kw)
assert not ordered(((1500,owner,frames[0]),(2200,owner,frames[2])),**kw)
assert not ordered(pair,**dict(kw,geometry=(720,1280)))
assert not ordered(pair,**dict(kw,gate=1600))
assert not ordered(pair,**dict(kw,owner=(5003,'window:activity','HomeActivity')))
assert not ordered(((1500,owner,frames[0]),(1600,owner,frames[1])),**kw)
assert not ordered(((1500,owner,frames[0]),(3000,owner,frames[1])),**kw)
assert not ordered(((1500,owner,frames[0]),),**kw)
static=((1500,owner,frames[2]),(2200,owner,frames[2]))
assert ordered(static,**dict(kw,kind='alternate_static'))
assert not ordered(pair,**dict(kw,kind='alternate_static'))
assert classify(png(((0,0,0),)*4),(320,180)) is None
assert classify(png((P['PAL'][0][0],)*4),(320,180)) is None
print('TV598_WALLPAPER_DRIVER GEOMETRY_AND_NEGATIVE_CONTROLS_PASS_NOT_ANDROID')

notice=D['current_notice'];pkg='com.fongmi.android.tv.tv598test';fails=('Configuration get failed','配置取得失敗','配置取得失败')
head='    TextToastRecord{18436eb 5546:'+pkg+'/u0a167 token=android.os.BinderProxy@2c92c48 text='
def record(body='Configuration get failed',tail=' duration=1}'):
 return head+body+tail
def queue(*records):return 'Current Notification Manager state:\n  Toast Queue:\n'+'\n'.join(records)+'\n\nOther state:\n'
body='Configuration get failed\ncom.bumptech.glide.load.engine.GlideException: Failed to load resource\nThere were 2 root causes:\njava.lang.RuntimeException(setDataSourceCallback failed: status = 0x80000000)\njava.lang.RuntimeException(setDataSource failed: status = 0x80000000)\n call GlideException#logRootCauses(String) for more detail'
actual=queue(record(body))
assert notice(actual,'5546',pkg,fails)
assert notice(queue(record()),'5546',pkg,fails)
assert notice(queue(record('配置取得失敗')),'5546',pkg,fails)
assert not notice(actual,'5547',pkg,fails)
assert not notice(actual,'5546',pkg+'x',fails)
assert not notice(queue(record('Unrelated message')),'5546',pkg,fails)
assert not notice(queue(record(body,tail=' duration=0}')),'5546',pkg,fails)
assert not notice(queue(record(body),record(body)),'5546',pkg,fails)
assert not notice(actual.replace('Current Notification Manager state:','History:'),'5546',pkg,fails)
assert not notice(actual+actual,'5546',pkg,fails)
assert not notice(actual.split('\n\n')[0],'5546',pkg,fails)
assert not notice(queue(record('Configuration get failed'+'\nx'*9)),'5546',pkg,fails)
assert not notice(queue(record('Configuration get failed\n'+'x'*251)),'5546',pkg,fails)
assert not notice(queue(record('Configuration get failed\nTextToastRecord{other}')),'5546',pkg,fails)
assert not notice(queue(record(body)),'0',pkg,fails)
assert not notice(actual*20000,'5546',pkg,fails)
print('TV598_WALLPAPER_NOTICE 16 BOUNDED_QUEUE_FORMAT_CONTROLS_PASS_NOT_ANDROID')

absent=D['toast_queue_absent']
assert absent('Current Notification Manager state:\n  other state\n')
for bad in ('',None,'wrong service',actual,'Current Notification Manager state:\nCurrent Notification Manager state:\n','Current Notification Manager state:\n Toast Queue:\n'):
 assert not absent(bad)
print('TV598_WALLPAPER_TOAST_QUIET 7 FORMAT_GUARDS_PASS_NOT_ANDROID')
