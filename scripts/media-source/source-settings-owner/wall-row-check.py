"""Ordinary wallpaper row identity against the published Config/Room SQL contract.

Real SQLite in memory, only synthetic labels. This is not an Android Room,
filesystem-permission or device test; the actual generated Java transaction is
exercised separately by WallHarness.
"""
import hashlib
import re
import sqlite3
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/"app/src/main/java/com/fongmi/android/tv"
def pinned(path,digest):
    data=(BASE/path).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data,usedforsecurity=False).hexdigest()==digest
    return data.decode()
bean=pinned("bean/Config.java","074624297ed7761765107aa29e34fc9c4de9ce61")
dao=pinned("db/dao/ConfigDao.java","08bf7c850dd98b95ccdb35cdc07e95614fb4cf66")
base=pinned("db/dao/BaseDao.java","3e69e36591a16cb8f69d0e1f24de5ad302be8708")
assert '@Entity(indices = @Index(value = {"url", "type"}, unique = true))' in bean
assert '@PrimaryKey(autoGenerate = true)' in bean
assert 'setId(Math.toIntExact(AppDatabase.get().getConfigDao().insert(this)))' in bean
assert '@Insert(onConflict = OnConflictStrategy.IGNORE)' in base and '@Update(onConflict = OnConflictStrategy.REPLACE)' in base
assert re.search(r'@Transaction\s+public void insertOrUpdate\(T item\).*?if \(id == -1\) update\(item\);',base,re.S)
def query(fragment):
    matches=[q for q in re.findall(r'@Query\("([^"]+)"\)',dao) if q==fragment]
    assert len(matches)==1
    return matches[0]
select=query("SELECT * FROM Config WHERE type = :type ORDER BY time DESC")
latest=query("SELECT * FROM Config WHERE type = :type ORDER BY time DESC LIMIT 1")
delete=query("DELETE FROM Config WHERE url = :url AND type = :type")
lookup=query("SELECT * FROM Config WHERE url = :url AND type = :type")
db=sqlite3.connect(":memory:",isolation_level=None)
db.row_factory=sqlite3.Row
db.executescript("CREATE TABLE Config(id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,type INTEGER NOT NULL,time INTEGER NOT NULL,url TEXT,name TEXT,json TEXT,logo TEXT,home TEXT,parse TEXT); CREATE UNIQUE INDEX index_Config_url_type ON Config(url,type);")
def row(url,kind=2):return db.execute(lookup,{"url":url,"type":kind}).fetchone()
def snapshot():return tuple(tuple(r) for r in db.execute("SELECT * FROM Config ORDER BY id"))
def save_new(url,kind=2,when=1):
    with db:
        return db.execute("INSERT OR IGNORE INTO Config (type,time,url,name) VALUES(?,?,?,?)",(kind,when,url,"synthetic")).lastrowid
def publish(url,old_id,when):
    # Same actual IGNORE insert, row-id update and unique-index semantics.
    # Real TV Java uses the Room transaction and sets the newly inserted ID.
    db.execute("BEGIN")
    try:
        existing=row(url)
        id=existing["id"] if existing is not None else old_id
        if id==0:
            id=db.execute("INSERT OR IGNORE INTO Config(type,time,url,name) VALUES(?,?,?,?)",(2,0,url,"draft")).lastrowid
        db.execute("UPDATE OR REPLACE Config SET type=2,time=?,url=?,name=? WHERE id=?",(when,url,"accepted",id))
        db.execute("COMMIT")
        return id
    except BaseException:
        db.execute("ROLLBACK")
        raise
count=0
def ok(valid):
    global count
    assert valid
    count+=1
a="synthetic:wall-a";b="synthetic:wall-b";c="synthetic:wall-c";invalid="synthetic:unaccepted"
old=save_new(a,when=10);other=save_new(b,when=20);ordinary=save_new(a,1,30)
before=snapshot()
# Validation occurs before any write; there is no provisional inserted row.
ok(row(invalid) is None and snapshot()==before)
actual=publish(c,old,40)
ok(actual==old and row(a) is None and row(c)["id"]==old and row(a,1)["id"]==ordinary)
ok(db.execute(latest,{"type":2}).fetchone()["id"]==old)
existing=publish(b,old,50)
ok(existing==other and row(c)["id"]==old and row(b)["id"]==other)
before=snapshot()
db.execute("BEGIN")
db.execute("INSERT OR IGNORE INTO Config(type,time,url,name) VALUES(?,?,?,?)",(2,0,invalid,"draft"))
db.execute("ROLLBACK")
ok(snapshot()==before and row(invalid) is None)
new=publish("synthetic:wall-new",0,60)
ok(new>0 and row("synthetic:wall-new")["id"]==new)
before=snapshot()
db.execute("BEGIN")
db.execute(delete,{"url":b,"type":2})
db.execute("ROLLBACK")
ok(snapshot()==before)
db.execute(delete,{"url":b,"type":2})
ok(row(b) is None and row(c)["id"]==old and row(a,1)["id"]==ordinary)
ok(len(db.execute(select,{"type":2}).fetchall())==2)
db.close()
print(f"WALL_SQLITE_ROW_CONTRACT {count}/9")
assert count==9
