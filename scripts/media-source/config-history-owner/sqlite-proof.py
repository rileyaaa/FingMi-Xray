"""Real SQLite behavior of exact ConfigDao/HistoryDao/KeepDao conditional removal.
The Java JVM tests execute candidate logic; this independently exercises its database boundary.
"""
import sqlite3
def db():
 d=sqlite3.connect(":memory:",isolation_level=None)
 d.executescript("CREATE TABLE Config(id INTEGER PRIMARY KEY,url TEXT,type INTEGER,time INTEGER,name TEXT,UNIQUE(url,type));"
                 "CREATE TABLE History(cid INTEGER);CREATE TABLE Keep(cid INTEGER,type INTEGER);"
                 "INSERT INTO Config VALUES(1,'A',0,1,'A'),(2,'B',0,1,'B'),(3,'B',1,1,'B');"
                 "INSERT INTO History VALUES(1),(2),(3);INSERT INTO Keep VALUES(1,0),(2,0),(3,0),(2,1);")
 return d
def has(d,id):return all(d.execute(q,(id,)).fetchone() for q in ("SELECT 1 FROM Config WHERE id=?","SELECT 1 FROM History WHERE cid=?","SELECT 1 FROM Keep WHERE type=0 AND cid=?"))
def delete(d,row):
 id,url,typ,_,_=row
 d.execute("DELETE FROM Config WHERE url=? AND type=?",(url,typ))
 d.execute("DELETE FROM History WHERE cid=?",(id,))
 d.execute("DELETE FROM Keep WHERE type=0 AND cid=?",(id,))
def current(d,row):
 d.execute("BEGIN")
 try:
  if d.execute("SELECT id,url,type,time,name FROM Config WHERE id=?",(row[0],)).fetchone()==row:
   delete(d,row);d.execute("COMMIT");return True
  d.execute("ROLLBACK");return False
 except sqlite3.DatabaseError:
  d.execute("ROLLBACK");return False
old=(2,"B",0,1,"B")
d=db();d.execute("UPDATE Config SET url='C',name='C',time=2 WHERE id=2");delete(d,old);assert not has(d,2); print("BASELINE_STALE_CID_LOSES_RELATED_ROWS")
d=db();d.execute("UPDATE Config SET url='C',name='C',time=2 WHERE id=2");assert not current(d,old) and has(d,2);print("PASS stale same CID")
d=db();d.execute("UPDATE Config SET id=4 WHERE id=2");d.execute("INSERT INTO History VALUES(4)");d.execute("INSERT INTO Keep VALUES(4,0)");assert not current(d,old) and has(d,4);print("PASS stale same URL")
d=db();d.execute("UPDATE Config SET time=2 WHERE id=2");assert not current(d,old) and has(d,2);print("PASS stale row revision")
d=db();assert current(d,old) and not has(d,2) and has(d,1) and has(d,3) and d.execute("SELECT 1 FROM Keep WHERE type=1 AND cid=2").fetchone();print("PASS normal exact type scoped removal")
d=db();d.execute("CREATE TRIGGER rollback_test BEFORE DELETE ON Keep WHEN OLD.cid=2 BEGIN SELECT RAISE(ABORT,'fixture'); END");assert not current(d,old) and has(d,2);print("PASS real atomic rollback")
print("TV_CONFIG_HISTORY_SQLITE 5/5")
