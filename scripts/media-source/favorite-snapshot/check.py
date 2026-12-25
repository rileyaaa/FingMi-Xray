"""Exact stock ordinary favorite UI methods/classes, no device/native/network.
The real RecyclerView 1.4.0 contract commits list differences asynchronously;
the test double models completion and superseding generations, not its binary.
https://developer.android.com/reference/androidx/recyclerview/widget/AsyncListDiffer
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess,sys,re,runpy,sqlite3
here=Path(__file__).resolve().parent
names=['BaseDiffAdapter','Keep','KeepAdapter','KeepActivity']
if len(sys.argv)==1:
    root=here.parents[2]
    main=root/'app/src/main/java/com/fongmi/android/tv'
    leanback=root/'app/src/leanback/java/com/fongmi/android/tv'
    paths={'BaseDiffAdapter':main/'ui/adapter/BaseDiffAdapter.java','Keep':main/'bean/Keep.java',
           'KeepAdapter':leanback/'ui/adapter/KeepAdapter.java','KeepActivity':leanback/'ui/activity/KeepActivity.java'}
    history=runpy.run_path(str(here.parent/'tv-source.py'))['tv_history_store_owner']((main/'bean/History.java').read_text())
    dao=(main/'db/dao/KeepDao.java').read_text()
else:
    assert len(sys.argv)==2
    folder=Path(sys.argv[1])
    paths={name:folder/(name+'.java') for name in names}
    history=(folder/'History.java').read_text()
    dao=(folder/'KeepDao.java').read_text()

# Test the exact Room DAO statements against real sqlite3. This is independent
# of the Java Room/API doubles and does not emulate an Android database.
queries={}
for operation in ('find','delete'):
    match=re.search(r'@Query\("([^"]+)"\)\s+public abstract [A-Za-z]+ '+operation+r'\(int cid, String key\);',dao)
    assert match,operation
    queries[operation]=match.group(1)
db=sqlite3.connect(':memory:')
db.execute('CREATE TABLE Keep (key TEXT PRIMARY KEY, cid INTEGER, type INTEGER, createTime INTEGER, vodName TEXT, vodPic TEXT, siteName TEXT)')
def seed():
    db.execute('DELETE FROM Keep')
    db.executemany('INSERT INTO Keep VALUES (?,?,?,?,?,?,?)',[
        ('x',1,0,10,'old','','origin'),('y',2,0,20,'other','','origin'),('z',1,1,30,'live','','origin')])
    db.commit()
def read(cid,key):
    return db.execute(queries['find'],dict(cid=cid,key=key)).fetchone()
def delete(cid,key):
    db.execute(queries['delete'],dict(cid=cid,key=key))
seed()
assert read(1,'x')[3]==10 and read(2,'x') is None and read(1,'z') is None
with db:
    delete(2,'x');delete(1,'z')
assert read(1,'x') and db.execute("SELECT type FROM Keep WHERE key='z'").fetchone()==(1,)
with db:
    row=read(1,'x'); assert row[3:]==(10,'old','','origin')
    delete(1,'x')
assert read(1,'x') is None and read(2,'y') and db.execute("SELECT key FROM Keep WHERE key='z'").fetchone()==('z',)
seed()
with db:
    db.execute("UPDATE Keep SET createTime=55 WHERE key='x'")
    row=read(1,'x')
    if row[3]==10:delete(1,'x')
assert read(1,'x')[3]==55
seed()
try:
    with db:
        delete(1,'x'); raise RuntimeError('ordinary write failure')
except RuntimeError: pass
assert read(1,'x')[3]==10 and read(2,'y')
with db:
    delete(1,'x');delete(2,'y')
assert db.execute("SELECT key FROM Keep").fetchall()==[('z',)]
db.close()
print('TV_FAVORITES_SQL 6/6',flush=True)
source=(here/'Favorites.java.in').read_text()
for name in names:
    raw=paths[name].read_text()
    if name=='Keep':
        raw=raw[raw.index('public class Keep implements'):].replace('public class Keep implements','static class Keep implements',1)
    else:
        raw=raw[raw.index('public '+('abstract ' if name=='BaseDiffAdapter' else '')+'class '+name):]
        raw=raw.replace('public '+('abstract ' if name=='BaseDiffAdapter' else '')+'class '+name,'static '+('abstract ' if name=='BaseDiffAdapter' else '')+'class '+name,1)
    source=source.replace('@@'+name+'@@',raw)
start=history.index('    private static final java.util.concurrent.locks.ReentrantReadWriteLock historyStore =')
end=history.index('    public void clearOwnedStore()',start)
source=source.replace('@@HISTORY_STORE@@',history[start:end])
assert not re.search(r'@@[A-Za-z_]+@@',source)
with TemporaryDirectory(prefix='tv593-favorites-') as td:
    path=Path(td)/'Favorites.java';path.write_text(source)
    subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-Xlint:-options','-d',td,str(path)],check=True,timeout=30)
    r=subprocess.run(['java','-cp',td,'Favorites'],text=True,capture_output=True,timeout=10)
    print(r.stdout,end='')
    if r.stderr:print(r.stderr,end='')
    sys.exit(r.returncode)
