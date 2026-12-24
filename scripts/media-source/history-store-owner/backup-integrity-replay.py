"""Replay actual generated backup Java method traces with the real Room36
Config & History schemas, and prove independent SQLite snapshot consistency."""
from pathlib import Path
import base64,json,sqlite3,tempfile
def check(trace,schema,old):
    failed={x.split()[1] for x in trace.splitlines() if x.startswith('RESULT ') and x.endswith(' FAIL')}
    defective={'INCOMPLETE_OBJECT','EMPTY_CONFIG_ROW','MISSING_HISTORY','MISSING_PREFS','BLANK_CONFIG_URL','UNSUPPORTED_CONFIG_TYPE','DUPLICATE_CONFIG_ID','DUPLICATE_CONFIG_KEY','DUPLICATE_HISTORY_KEY','DUPLICATE_SITE_KEY','DUPLICATE_LIVE_KEY','DUPLICATE_KEEP_KEY','SNAPSHOT_ONE_ROOM_TRANSACTION','SAVE_READ_FAILURE','SAVE_INVALID_RECORD'}
    assert failed==(defective if old else set()),failed
    entities=json.loads(schema.read_text())['database']['entities']
    config=next(x for x in entities if x['tableName']=='Config')
    history=next(x for x in entities if x['tableName']=='History')
    cfgddl=config['createSql'].replace('${TABLE_NAME}','Config')
    hddl=history['createSql'].replace('${TABLE_NAME}','History')
    def setup(db):
        db.execute(cfgddl);db.execute(hddl)
        for i in config['indices']:db.execute(i['createSql'].replace('${TABLE_NAME}','Config'))
    def insert(db,id,kind,url):
        db.execute('INSERT OR REPLACE INTO Config(id,type,time,url) VALUES(?,?,42,?)',(id,kind,url))
    def put_history(db,cid,key,pos):
        db.execute('INSERT OR REPLACE INTO History(`key`,revSort,revPlay,createTime,opening,ending,position,duration,speed,scale,cid) VALUES(?,0,0,42,0,0,?,60000,1.0,0,?)',(key,pos,cid))
    before=[(5,0,'file:///synthetic/old.json')]
    rejected={'INCOMPLETE_OBJECT','EMPTY_CONFIG_ROW','MISSING_HISTORY','MISSING_PREFS','BLANK_CONFIG_URL','UNSUPPORTED_CONFIG_TYPE','DUPLICATE_CONFIG_ID','DUPLICATE_CONFIG_KEY','NULL_CONFIG','DUPLICATE_HISTORY_KEY','DUPLICATE_SITE_KEY','DUPLICATE_LIVE_KEY','DUPLICATE_KEEP_KEY','BROKEN_JSON'}
    with sqlite3.connect(':memory:',isolation_level=None) as db:
        setup(db);label=None;count=0
        def receipt():
            if label is None:return
            rows=db.execute('SELECT id,type,url FROM Config ORDER BY id').fetchall()
            h=db.execute('SELECT cid,`key`,position FROM History ORDER BY cid,`key`').fetchall()
            if label in rejected:
                if not old or label in {'NULL_CONFIG','BROKEN_JSON'}:
                    assert rows==before and h==[(5,'synthetic@@@old@@@5',9000)],(label,rows,h)
                else:
                    assert rows!=before and not any(x[0]==5 for x in h),(label,rows,h)
            elif label=='LEGACY_COMPLETE_BACKUP':
                assert rows==[(7,0,'file:///synthetic/new.json'),(8,1,'file:///synthetic/new.json')] and not h
            elif label=='VALID_LOCAL_HISTORY':
                assert rows==[(7,0,'file:///synthetic/new.json')] and h==[(0,'local@@@clip@@@0',2100)]
            elif label=='INTENTIONAL_EMPTY_HISTORY':
                assert rows==[(7,0,'file:///synthetic/new.json')] and not h
            elif label=='SAVE_INVALID_RECORD':
                assert rows==[(5,0,None)] and h==[(5,'synthetic@@@old@@@5',9000)]
            else:assert rows==before and h==[(5,'synthetic@@@old@@@5',9000)],(label,rows,h)
        for line in trace.splitlines():
            args=line.split()
            if not args:continue
            if args[0]=='CASE':
                receipt();label=args[1];count+=1;continue
            if args[0]!='DB':continue
            event=args[1]
            if event in ('RESET','CLEAR'):
                db.execute('DELETE FROM Config');db.execute('DELETE FROM History')
            elif event in ('BEGIN','COMMIT','ROLLBACK'):db.execute(event)
            elif event=='CONFIG_PUT':
                key,kind,value=args[2:]
                url=None if value=='NULL' else '' if value=='EMPTY' else base64.b64decode(value).decode()
                insert(db,int(key),int(kind),url)
            elif event=='PUT':
                cid,key,pos=args[2:];put_history(db,int(cid),key,int(pos))
            else:raise AssertionError(event)
        receipt()
    assert count==20,count
    print('BACKUP_INTEGRITY_REAL_SQLITE',count,'/',count,'(exact Room36 Config+History schemas and rollback boundaries)')
    with tempfile.TemporaryDirectory(prefix='backup-snapshot-real-') as tmp:
        path=Path(tmp)/'snapshot.db'
        for transactional in (False,True):
            with sqlite3.connect(path,isolation_level=None) as reader,sqlite3.connect(path,isolation_level=None) as writer:
                reader.execute('PRAGMA journal_mode=WAL')
                if not transactional:setup(reader)
                reader.execute('DELETE FROM Config');reader.execute('DELETE FROM History')
                insert(reader,5,0,'old')
                put_history(reader,5,'old',9000)
                if transactional:reader.execute('BEGIN')
                cfg=reader.execute('SELECT id FROM Config').fetchone()
                writer.execute('BEGIN')
                writer.execute('DELETE FROM Config');writer.execute('DELETE FROM History')
                insert(writer,7,0,'new');put_history(writer,7,'new',12000);writer.execute('COMMIT')
                hist=reader.execute('SELECT cid FROM History').fetchone()
                if transactional:reader.execute('COMMIT')
                assert cfg==(5,) and hist==((5,) if transactional else (7,))
    print('BACKUP_DB_SNAPSHOT_WAL 2/2 (old sequential inconsistent, new one transaction coherent)')
