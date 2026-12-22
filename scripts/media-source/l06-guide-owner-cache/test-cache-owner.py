"""Normal synthetic TV lookup; exact source methods and private loopback only."""
import hashlib,pathlib,re,runpy,subprocess,tempfile
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
def read(file,pin):
    data=(R/"app/src/main/java/com/fongmi/android/tv"/file).read_bytes()
    assert hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==pin,file
    return data.decode()
api=read("api/LiveApi.java","dad76ea50524025c323a97096d95131dcabd7975")
vm=read("model/LiveViewModel.java","33ce3cc50daf8997a273d75983bb7d233b133e4c")
gen=runpy.run_path(str(R/"scripts/media-source/tv-source.py"))
def project(source,name,kind="method"):
    if kind=="method":
        pattern=r"(?ms)^    (?:private|public) static [\w<>]+ "+name+r"\([^\n]*\n?.*?^    \}"
    elif kind=="class":
        pattern=r"(?ms)^    private static final class "+name+r"\b[^\n]*\{\n.*?^    \}"
    else:
        pattern=r"(?m)^    private record "+name+r"\(.*\) \{\}$"
    return re.findall(pattern,source)
linear=r'''
 static void linearised()throws Exception{
  GuideCalls c=new GuideCalls(new Factory());
  var started=new CountDownLatch(1);
  var release=new CountDownLatch(1);
  var closeStarted=new CountDownLatch(1);
  var closed=new CountDownLatch(1);
  var commits=new AtomicInteger();
  Thread writing=new Thread(()->c.commit(()->{started.countDown();blocked(release);commits.incrementAndGet();}));
  Thread retiring=new Thread(()->{closeStarted.countDown();c.close();closed.countDown();});
  writing.setDaemon(true);retiring.setDaemon(true);
  try{
   writing.start();bound(started);
   retiring.start();bound(closeStarted);
   long until=System.nanoTime()+1_000_000_000L;
   while(retiring.getState()!=Thread.State.BLOCKED&&closed.getCount()!=0&&System.nanoTime()<until)Thread.sleep(1);
   require(retiring.getState()==Thread.State.BLOCKED&&closed.getCount()==1&&commits.get()==0,
       "the already admitted short cache write serializes closure");
  }finally{release.countDown();}
  bound(closed);writing.join(1500);retiring.join(1500);
  c.commit(commits::incrementAndGet);
  require(!writing.isAlive()&&!retiring.isAlive()&&commits.get()==1,
       "retired owner cannot write; earlier accepted result preserved");
 }
'''
with tempfile.TemporaryDirectory(prefix="tv593-guide-cache-") as scratch:
    dest=pathlib.Path(scratch)/"GuideCache.java"
    for label in ("published","candidate"):
        fixed=label=="candidate"
        a,m=(gen["live_guide_cache_owner"](api),gen["live_guide_view_owner"](vm)) if fixed else (api,vm)
        names=("getEpg","getPlaybackEpg","publishPlaybackEpg","sameGuideRows","guideBody","fetchEpgDay","hasDay")
        core=[x.replace("@NonNull ","") for k in names for x in project(a,k)]
        assert len(core)==(11 if fixed else 9)
        clazz,=project(m,"GuideCalls","class")
        record,=project(a,"GuidePublication","record")
        tail=",owner::commit" if fixed else ""
        invoke="getPlaybackEpg(item,Z,owner,g -> g.getList().forEach(v -> seen.add(v.title()))"+tail+");"
        cached="getPlaybackEpg(item,Z,owner,g -> g.getList().forEach(v -> out.add(v.title()))"+tail+");"
        src=(D/"normal-guide-cache.java.in").read_text().replace("GUIDE_OWNER",clazz).replace("GUIDE_API","\n".join(core+[record]))
        dest.write_text(src.replace("CALL_GUIDE",invoke).replace("CACHED_GUIDE",cached)
          .replace("SYNCHRONISED_COMMIT_TEST",linear if fixed else "")
          .replace("SYNCHRONISED_COMMIT_CHECK","linearised();" if fixed else ""))
        subprocess.run(["java","--add-modules","jdk.httpserver",str(dest),label],timeout=45,check=True)
