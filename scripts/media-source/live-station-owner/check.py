"""Actual TV projection, normal channel refresh and return-to-source bookmark."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,runpy,sqlite3,subprocess
D=Path(__file__).resolve().parent;ROOT=D.parents[2]
SRC=ROOT/"app/src/main/java/com/fongmi/android/tv"
PINS={"api/config/BaseConfig.java":"ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc","api/config/LiveConfig.java":"efadf7eb61b84bc6ea3995e144d33d1a617c821a",
       "bean/Live.java":"1ee148020a229a4093a6c049de80caf2de7ba1b1","bean/Group.java":"d87a98e95d38a0afb96d3825471d4ce8046d95c3",
       "bean/Channel.java":"49357b5495091ecfaa6eb24e60e2e2ea933098ac","playback/live/LivePlaybackController.java":"ee45fab58ff192f4c7b8d3bda76ee1d7ec54bb3c",
       "db/dao/LiveDao.java":"7006dfefc2cfe3c8b838d641d7288b20f281f1a5"}
raw={}
for name,expected in PINS.items():
    val=(SRC/name).read_bytes();assert hashlib.sha1(b"blob "+str(len(val)).encode()+b"\0"+val).hexdigest()==expected,name
    raw[name]=val.decode()
assert '@PrimaryKey\n    @SerializedName("name")' in raw["bean/Live.java"]
assert '@Query("SELECT * FROM Live WHERE name = :name")' in raw["db/dao/LiveDao.java"]
def block(s,label):
    a=s.index(label);b=s.index("{",a);depth=1
    while depth:b+=1;depth+=(s[b]=="{")-(s[b]=="}")
    return s[a:b+1]
def blocks(s,*labels):return "\n".join(block(s,k) for k in labels)
def sql(out,baseline):
    seen=0;fail=0
    for line in out.splitlines():
        p=line.split()
        if p[:1]!=["STATION_SQL"]:continue
        assert len(p)==5,line
        _,name,profile,wanted,events=p
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE Live(name TEXT PRIMARY KEY, keep TEXT NOT NULL)")
            for event in events.split(","):
                owner,word=event.split(":")
                db.execute("INSERT OR REPLACE INTO Live VALUES(?,?)",(owner,word))
            found=db.execute("SELECT keep FROM Live WHERE name=?",(profile,)).fetchone()
        seen+=1;fail+=found!=(wanted,)
    assert seen==12 and fail==(5 if baseline else 0),(seen,fail)
    print("LAST_STATION_REAL_SQLITE",seen-fail,"/",seen)
def run():
    f=runpy.run_path(str(D.parent/"tv-source.py"))
    for mode in ("baseline","candidate"):
        base=f["tv_backup_source_base"](f["vod_commit_base"](raw["api/config/BaseConfig.java"]))
        live=f["tv_live_depot_restore"](f["tv_ordinary_vod_live_sync"](f["live_config"](raw["api/config/LiveConfig.java"])))
        modern=mode=="candidate"
        if modern:base=f["tv_live_station_base"](base);live=f["tv_live_station_owner"](live)
        else:
            assert 'current.keep(channel)' not in live and 'home.keep(channel).save()' in live
        fields=live[live.index("    private Live home;"):live.index("    private List<Rule> rules;")]
        methods=blocks(base,"    public void cancel()","    protected final void changeLoadSelection(","    protected final <T> T publishLoad(","    protected static void restoreSelections(","    protected final void invalidateLoadSelection()")
        if modern:methods+="\n"+block(base,"    protected final BooleanSupplier selectionOwner()")
        values={
            "CHANNEL":blocks(raw["bean/Channel.java"],"    public Group getGroup()","    public void setGroup(","    public Channel group("),
            "GROUP":blocks(raw["bean/Group.java"],"    public List<Channel> getChannel()","    public String getName()","    public String getPass()","    public boolean isHidden()","    public boolean equals("),
            "LIVE_BEAN":blocks(raw["bean/Live.java"],"    public List<Group> getGroups()","    public String getName()","    public String getKeep()","    public void setKeep(","    public void setSelected(boolean","    public void setSelected(Live","    public Live keep(","    public void save()"),
            "BASE":methods,"HOME_FIELDS":fields,
            "LIVE_CONFIG":blocks(live,"    public void setKeep(Channel","    private void applyHome("),
            "CONTROLLER":block(raw["playback/live/LivePlaybackController.java"],"    private void requestLive()"),
            "CLEAR_OWNER":"homeSelection=null;" if modern else "",
        }
        text=(D/"StationOwner.java.in").read_text()
        for k,v in values.items():
            anchor="/*"+k+"*/";assert text.count(anchor)==1,k;text=text.replace(anchor,v)
        with TemporaryDirectory(prefix="normal-station-owner-") as t:
            java=Path(t)/"StationOwner.java";java.write_text(text)
            subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-d",t,str(java)],check=True,timeout=20)
            out=subprocess.check_output(["java","-cp",t,"StationOwner",mode],text=True,timeout=15)
            print(mode);print(out,end="");sql(out,not modern)
if __name__=="__main__":run()
