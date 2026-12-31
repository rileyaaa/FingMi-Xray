#!/usr/bin/env python3
"""Ordinary TV channel bookmarks using exact product methods and synthetic catalog
metadata/Room/UI doubles. No network, stream, device, actual user data or player."""
from pathlib import Path
import ast,hashlib,json,re,sqlite3,subprocess,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
COMMON=ROOT/'app/src/main/java/com/fongmi/android/tv'
TV=ROOT/'app/src/leanback/java/com/fongmi/android/tv'

def method(s,signature):
    anchor=signature+' {'
    assert s.count(anchor)==1,signature
    start=s.index(anchor);begin=s.index('{',start);depth=0
    for i in range(begin,len(s)):
        depth+=(s[i]=='{')-(s[i]=='}')
        if depth==0:return s[start:i+1]
    raise AssertionError(signature)

def methods(s,names):return '\n'.join(method(s,n) for n in names)

def transform(s,name):
    gen=ast.parse((HERE/'tv-source.py').read_text())
    selected=[n for n in gen.body if isinstance(n,ast.FunctionDef) and n.name in {'one',name}]
    if len(selected)==1:return s
    ns={}
    exec(compile(ast.Module(body=selected,type_ignores=[]),'ordinary-translation-only','exec'),ns)
    return ns[name](s)

def project():
    raw=lambda f:(COMMON/f).read_text()
    live=(TV/'ui/activity/LiveActivity.java').read_text()
    config=transform(raw('api/config/LiveConfig.java'),'tv_live_anonymous_bookmarks')
    group=transform(raw('bean/Group.java'),'tv_live_anonymous_group')
    channel=raw('bean/Channel.java')
    keep=raw('bean/Keep.java')
    parts={
        'GROUP':methods(group,('public List<Channel> getChannel()','public String getName()','public String getPass()','public boolean isHidden()','public boolean isKeep()','public int getPosition()','public void setPosition(int position)','public void add(Channel channel)')),
        'CHANNEL':methods(channel,('public String getName()','public String getNumber()','public List<String> getUrls()','public static Channel favoriteCopy(Channel source)','private synchronized Object favoritePlaybackScope()','public void appendFavorite(Channel source)','public boolean equals(@Nullable Object obj)','public int hashCode()','public synchronized Object manualPlaybackScope()','public synchronized int findPlaybackScopeLine(int preferred, String line, Object scope)','private Object linePlaybackScope(int index)','public int getIndex()','public void setSelected(boolean selected)')),
        'KEEP':methods(keep,('public String getKey()','public void setKey(@NonNull String key)','public String getSiteName()','public void setSiteName(String siteName)','public int getType()','public void setType(int type)')),
        'CONFIG':method(config,'public void applyKeepsToGroups(List<Group> items)'),
        'SCREEN':methods(live,('private int currentChannelRow(Channel item)','public boolean onLongClick(Channel item)','private boolean toggleKeep(Channel item, Group owner)','private void addKeep(Channel item)')) if 'private void addKeep(Channel item) {' in live else methods(live,('private int currentChannelRow(Channel item)','public boolean onLongClick(Channel item)','private boolean toggleKeep(Channel item, Group owner)','private void addKeep(Channel item, String key)')),
        'CALLBACK':methods(live,('public Boolean isKept()','public boolean onKeep()'))
    }
    parts['SCREEN']+='\n'+methods(live,('private Group getKeep()','private void setChannelPosition(int position)','private boolean isPlayingChannelRow(Channel row, Group group)','private void setSelected()','private static void syncKeepLine(Channel playing)','private void refreshKeeps()'))
    helper=TV/'playback/live/TvLiveFavoriteKey.java'
    parts['HELPER']=''
    if helper.exists():
        h=helper.read_text()
        parts['HELPER']=h[h.index('public final class TvLiveFavoriteKey'):].replace('public final class TvLiveFavoriteKey','static final class TvLiveFavoriteKey',1)
        for k in ('GROUP','CONFIG','SCREEN','CALLBACK'):
            parts[k]=parts[k].replace('com.fongmi.android.tv.playback.live.TvLiveFavoriteKey','TvLiveFavoriteKey')
    code=(HERE/'live-anonymous-favorite/Harness.java.in').read_text()
    for k,v in parts.items():code=code.replace('@@'+k+'@@',v)
    assert '@@' not in code
    return code

def sql_proof():
    schema=json.loads((ROOT/'app/schemas/com.fongmi.android.tv.db.AppDatabase/36.json').read_text())
    table=next(e for e in schema['database']['entities'] if e['tableName']=='Keep')
    dao=(COMMON/'db/dao/KeepDao.java').read_text()
    def query(signature):
        m=re.search(r'@Query\("([^"]+)"\)\s+public abstract '+re.escape(signature)+r';',dao)
        assert m,signature
        return m.group(1)
    get_live=query('List<Keep> getLive()')
    find_live=query('Keep find(String key)')
    delete_live=query('void delete(String key)')
    def key(line):
        raw=line.encode();return 'tv593-anonymous-live-v1:'+hashlib.sha256(len(raw).to_bytes(4,'big')+raw).hexdigest()
    a,b=key('fixture:a'),key('fixture:b')
    marker='tv593-anonymous-live-v1'
    vod='fixture@@@video@@@7'
    with sqlite3.connect(':memory:') as db:
        db.execute(table['createSql'].replace('${TABLE_NAME}','Keep'))
        db.executemany('INSERT INTO Keep(key,siteName,createTime,type,cid) VALUES(?,?,?,?,?)',
                       [(a,marker,1,1,0),(b,marker,2,1,0),('Named',None,3,1,0),('',None,4,1,0),(vod,None,5,0,7)])
        assert [r[0] for r in db.execute(get_live)]==['','Named',b,a]
        assert db.execute(find_live,{'key':a}).fetchone()[:2]==(a,marker)
        db.execute(delete_live,{'key':a})
        assert db.execute(find_live,{'key':a}).fetchone() is None and db.execute(find_live,{'key':b}).fetchone()[:2]==(b,marker)
        assert db.execute('SELECT key,type FROM Keep ORDER BY createTime').fetchall()==[(b,1),('Named',1),('',1),(vod,0)]
    print('TV_LIVE_BOOKMARK_SCHEMA 4/4 actual SQLite with synthetic rows')

if __name__=='__main__':
    sql_proof()
    with tempfile.TemporaryDirectory(prefix='tv-live-bookmarks-') as tmp:
        p=Path(tmp)/'LiveBookmarks.java';p.write_text(project())
        subprocess.run(['java','-XX:-UsePerfData','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-Xlint:-options','-d',tmp,str(p)],check=True,timeout=40)
        raise SystemExit(subprocess.run(['java','-XX:-UsePerfData','-cp',tmp,'LiveBookmarks'],timeout=15).returncode)
