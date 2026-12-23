"""Normal plain A/B catalogues, real complete HTTP bodies and deterministic worker scheduling.
No Android, plugins, external URLs, or signing."""
from pathlib import Path
import hashlib, subprocess, runpy, os, sys
from tempfile import TemporaryDirectory
D=Path(__file__).resolve().parent
R=D.parents[1]
P=R/'app/src/main/java/com/fongmi/android/tv/api/config'
SEL=D
GSON=R/'m2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar'
PIN='96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d'
assert GSON.stat().st_size==316396 and hashlib.sha256(GSON.read_bytes()).hexdigest()==PIN
assert PIN+' 316396 central com/google/code/gson/gson/2.15.0/gson-2.15.0.jar' in (SEL/'assemble-maven.lock').read_text()
assert PIN+' gson-2.15.0.jar https://repo.maven.apache.org/maven2/com/google/code/gson/gson/2.15.0/gson-2.15.0.jar' in (SEL/'app-dlna.lock').read_text()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def real(name,pin):
 raw=(P/name).read_bytes()
 assert blob(raw)==pin
 return raw.decode()
def block(s,label):
 i=s.index(label); j=s.index('{',i); depth=1
 while depth:
  j+=1; depth+=(s[j]=='{')-(s[j]=='}')
 return s[i:j+1]
def take(s,a,b):
 i=s.index(a);return s[i:s.index(b,i+len(a))].rstrip()
def main():
 m=runpy.run_path(str(SEL/'tv-source.py'))
 b=m['vod_commit_base'](real('BaseConfig.java','ab4920797e41bc99b2ea5b9fe024631bbf5ea3bc'))
 v=m['tv_direct_vod_option_publication'](m['tv_vod_live_handoff'](m['tv_vod_ordinary_status'](m['vod_selection'](real('VodConfig.java','fcd670205d27460de51823072a06244a8269b1bd')))))
 changed='''        initLive(config, object, ordinary, current);
        if (ordinary && Json.safeString(object, "spider").isEmpty())
            return publishLoad(current, () -> publishCatalogue(config, object));
        return publishCatalogue(config, object);
    }

    private ParsedNotice publishCatalogue(Config config, JsonObject object) {
        initWall(config, object);'''
 original='''        initLive(config, object, ordinary, current);
        initWall(config, object);'''
 assert v.count(changed)==1
 old=v.replace(changed,original,1)
 assert hashlib.sha256(old.encode()).hexdigest()=='d769b79e6cca93ed131657ac47702c71f2ca355ae7771c2c11b32d024e741cbc'
 with TemporaryDirectory(prefix='tv593-plain-source-tail-') as work:
  for kind,body in (('base',old),('candidate',v)):
   out=Path(work)/kind
   out.mkdir()
   check_source(kind,b,body,out)
 print('TV_PLAIN_SOURCE_PUBLICATION_PROJECTION_COMPLETE')
def check_source(kind,b,v,out):
  s=(SEL/'vod-options-publication/Exercise.java.in').read_text()
  s=s[:s.index('  String owner(){')]
  s=s.replace('import java.util.*;', 'import java.util.*;\nimport java.util.stream.Collectors;')
  start=s.index('  static class Config {'); end=s.index('  static class Service',start)
  s=s[:start]+'''  static class Config {
    final String name;
    String home, parse, logo, notice, danmaku;
    Config(String name){this.name=name;home=name;parse=name+"-parse";}
    static Config find(String url,String name,int type){return new Config(url);}
    Config save(){return this;}
    Config update(){return this;}
    String getName(){return name;} String getHome(){return home;} String getParse(){return parse;}
    void setHome(String x){home=x;} void setParse(String x){parse=x;}
    void setLogo(String x){logo=x;}
    void setNotice(String x){notice=x;}
    void setDanmaku(String x){danmaku=x;}
    void setService(Service x){}
  }
  static final int WALL=2;
  static class WallConfig {
    static final WallConfig SELF=new WallConfig();
    static WallConfig get(){return SELF;}
    Config selected;
    boolean needSync(String u){return true;}
    void config(Config c){selected=c;}
  }
  static class BaseLoader {
    static final BaseLoader SELF=new BaseLoader();
    static BaseLoader get(){return SELF;}
    void parseJar(String jar,boolean recent){if(!jar.isEmpty())throw new AssertionError("no external module allowed in fixture");}
  }
  static class Site {
    final String key;
    Site(){this("");} Site(String key){this.key=key;}
    static Site objectFrom(JsonElement e,String spider){return new Site(e.getAsJsonObject().get("key").getAsString());}
    static List<Site> findAll(){return List.of();}
    String getKey(){return key;}
    void sync(Site s){} void setSelected(boolean b){} void setSelected(Site s){}
  }
  static class Parse {
    final String label;
    Parse(){this("");} Parse(String s){label=s;}
    static Parse objectFrom(JsonElement e){return new Parse(e.getAsJsonObject().get("name").getAsString());}
    static Parse god(){return new Parse("default");}
    String getName(){return label;}
    void setSelected(boolean b){} void setSelected(Parse p){}
  }
  '''+s[end:]
  s=s.replace('    static JsonElement parse(String s){return JsonParser.parseString(s);}', '''    static JsonElement parse(String s){return JsonParser.parseString(s);}
    static boolean isEmpty(JsonObject j,String k){return !j.has(k)||j.get(k).isJsonNull()||j.get(k).isJsonArray()&&j.getAsJsonArray(k).isEmpty()||j.get(k).isJsonPrimitive()&&j.get(k).getAsString().isEmpty();}
    static List<JsonElement> safeListElement(JsonObject o,String k){var l=new ArrayList<JsonElement>();if(o.has(k))for(var e:o.getAsJsonArray(k))l.add(e);return l;}''')
  a=s.index('  void initLive(');z=s.index('  volatile List<String> h',a)
  s=s[:a]+'''  // Deterministic suspension at a real worker boundary immediately after
  // ordinary options. The fixture has no lives or module. On device a worker
  // can be scheduled out at precisely this point without an injected product hook.
  CountDownLatch pending, release;
  void initLive(Config config,JsonObject object,boolean ordinary,BooleanSupplier current){
    check(Json.isEmpty(object,"lives"),"plain fixture only");
    if(config.name.equals("A")&&pending!=null){
      pending.countDown();
      try{check(release.await(3,TimeUnit.SECONDS),"scheduled worker");}
      catch(InterruptedException e){Thread.currentThread().interrupt();throw new AssertionError();}
    }
  }
  volatile String wall;
  volatile Site home;
  volatile Parse parse;
  volatile List<Site> sites;
  volatile List<Parse> parses;
  '''+s[z:]
  bmethods='\n'.join((take(b,'    protected final BooleanSupplier loadOwner()','    public void load(Callback callback)'),take(b,'    protected JsonArray fetchArray(','    /** Retire readiness when a source selection')))
  vmethods=take(v,'    private ParsedNotice parseConfig(','    private void initLive(')
  for label in ('    private void initWall(', '    private void initSite(', '    private void initParse(', '    public List<Site> getSites()', '    private void setSites(', '    public List<Parse> getParses()', '    private void setParses(', '    private void setHome(Config', '    private void setParse(Config'):
   vmethods+='\n'+block(v,label)
  s=s.replace('/*BASE*/',bmethods).replace('/*PRODUCTION*/',vmethods)
  s+=(D/'vod-tail-publication/Tail.java.in').read_text()
  f=out/'Exercise.java';f.write_text(s)
  opts=['java','--add-modules','jdk.httpserver']
  subprocess.run([*opts,'-m','jdk.compiler/com.sun.tools.javac.Main','-cp',str(GSON),'-d',str(out),str(f)],check=True,timeout=30)
  cmd=[*opts,'-cp',str(out)+os.pathsep+str(GSON),'Exercise']
  if kind=='base':
   bad=subprocess.run(cmd+['fixed'],capture_output=True,text=True,timeout=25)
   assert bad.returncode==1 and 'STALE_PLAIN_CATALOGUE' in bad.stderr,bad.stderr[-800:]
   print('EXACT_BASELINE_NEGATIVE: stale A profile wins over accepted B')
  subprocess.run(cmd+['fixed' if kind=='candidate' else 'old'],check=True,timeout=25)
if __name__=='__main__':main()
