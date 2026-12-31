#!/usr/bin/env python3
"""Current search/detail methods and runners; pinned inert 593 assertions only."""
from pathlib import Path
import ast,hashlib,json,os,re,subprocess as sp,tempfile
ROOT=Path(__file__).resolve().parents[2]
REF=Path(os.environ.get('TV598_REFERENCE',str(ROOT/'test-reference'))).resolve()
assert sp.check_output(['git','-C',str(REF),'rev-parse','HEAD'],text=True).strip()=='8d50133253ad856672bff0b656a3a4b7ffdea421'
raw=(REF/'scripts/media-source/v09-local/test-product.py').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='f05314ba5a3d808f574c1220472d3efb174021bda2726c58c1766635ab9aa690'
s=raw.decode();node=next(n for n in ast.parse(s).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PIN' for t in n.targets))
names=ast.literal_eval(node.value);pins={};sources={}
def method(text,anchor):
 start=text.index(anchor);end=text.index('{',start)+1;depth=1
 while depth:depth+=(text[end]=='{')-(text[end]=='}');end+=1
 return text[start:end]
def replace(before,after):
 global s
 assert s.count(before)==1,before
 s=s.replace(before,after)

with tempfile.TemporaryDirectory(prefix='tv598-search-') as folder:
 stage=Path(folder)
 for name in names:
  paths=list((ROOT/'tv/overrides/app/src').rglob(name))
  if not paths:paths=list((ROOT/'app/src/main').rglob(name))+list((ROOT/'app/src/leanback').rglob(name))
  assert len(paths)==1,(name,paths)
  data=paths[0].read_bytes();sources[name]=data.decode();(stage/name).write_bytes(data)
  pins[name]=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data,usedforsecurity=False).hexdigest()
 # Replace only historical input identities by the exact staged current source.
 lines=s.splitlines(keepends=True);s=''.join(lines[:node.lineno-1])+'PIN='+repr(pins)+'\n'+''.join(lines[node.end_lineno:])
 # New upstream constructor and additional actual catalog/row ownership methods.
 replace('new ViewModelSearchRunner()', 'new ViewModelSearchRunner(App::post)')
 replace('public record Site(String key) {', 'public record Site(String key) { public String getKey(){return key;} public boolean isSearchable(){return true;}')
 replace('Config getSelectedConfig(){return profile;}', 'Config getSelectedConfig(){return profile;} List<Site> getSites(){return List.of(N,S);} static int getCid(){return 1;}')
 replace('static final class Activity {', 'static class Activity { boolean finishing,destroyed; boolean isFinishing(){return finishing;} boolean isDestroyed(){return destroyed;} boolean hasWindowFocus(){return true;} void finish(){finishing=true;}')
 s=re.sub(r'\bGroups\b','CollectActivity',s)
 collect=sources['CollectActivity.java']
 guards='\n'.join(method(collect,a) for a in ['private List<Site> searchableSites()', 'private boolean currentCatalog()', 'public boolean ownsSearch(Object owner)', 'public boolean ownsSearchSite(Object owner, Site site)'])
 replace('static final class CollectActivity{', 'static final class CollectActivity extends Activity{ Object mSearchOwner=new Object(); Config mSearchProfile=VodConfig.get().getSelectedConfig(); List<Site> mSites=List.of(N,S);'+guards)
 fragment=sources['CollectFragment.java']
 guard='\n'.join(method(fragment,a) for a in ['private boolean ownsSearch()', 'private boolean ownsChoice(Vod item)'])
 replace('final Activity activity=new Activity();Activity requireActivity(){return activity;}', 'final CollectActivity activity=new CollectActivity(); Activity requireActivity(){return activity;} Activity getActivity(){return activity;} Object getView(){return this;} boolean getUserVisibleHint(){return true;} Object mSearchOwner=activity.mSearchOwner; boolean mAwaitingAction; final Rows mAdapter=new Rows(); void present(Vod item){mAdapter.add(new ListRow(List.of(item)));}'+guard)
 replace('static final class CollectFragment {', 'static final class Rows{ final List<Object> data=new ArrayList<>(); int size(){return data.size();} Object get(int i){return data.get(i);} void add(Object value){data.add(value);} } record ListRow(List<Vod> getAdapter){} static final class CollectFragment {')
 replace('var click=new CollectFragment();click.onItemClick(item);', 'var click=new CollectFragment();click.present(item);click.onItemClick(item);')
 video=sources['VideoActivity.java'];guard='\n'.join(method(video,a) for a in ['private boolean ownsDetailCatalog()', 'private boolean closeIfCatalogRetired()'])
 replace('static final class Screen {', 'static final class R {static final class string{static final int error_config_get=1;}} static final class Notify{static void show(int ignored){}} static final class Screen extends Activity { Integer detailCatalogId=null;'+guard)
 replace(' static int totals;', r''' static void ownershipGuards(){
   int before=totals;
   CollectActivity a=new CollectActivity();Object owner=a.mSearchOwner;
   ok(a.ownsSearch(owner)&&a.ownsSearchSite(owner,N),"current catalog and exact site admitted");
   a.mSearchOwner=null;ok(!a.ownsSearch(owner),"retired search owner rejected");
   a=new CollectActivity();owner=a.mSearchOwner;Config profile=VodConfig.conf.profile;
   VodConfig.conf.profile=new Config(1);ok(!a.ownsSearch(owner),"same-valued replacement profile rejected");VodConfig.conf.profile=profile;
   Site old=VodConfig.conf.sites.put("north",new Site("north"));
   ok(!a.ownsSearchSite(owner,N),"same-key replacement site rejected");VodConfig.conf.sites.put("north",old);
   Vod item=SiteApi.row(N,"test").getVod();CollectFragment f=new CollectFragment();
   ok(!f.ownsChoice(item),"unpresented row rejected");f.present(item);ok(f.ownsChoice(item),"presented current row admitted");
   f.activity.mSearchOwner=new Object();ok(!f.ownsChoice(item),"old fragment cannot select new owner row");
   a=new CollectActivity();owner=a.mSearchOwner;a.finishing=true;ok(!a.ownsSearch(owner),"finishing activity rejects old search");
   a=new CollectActivity();a.publishGroups(List.of(new Result(List.of(SiteApi.row(N,"n").getVod(),SiteApi.row(S,"s").getVod()))));
   ok(a.mPages.all.isEmpty(),"mixed-provider group rejected");
   Screen screen=new Screen();screen.detailCatalogId=2;ok(screen.closeIfCatalogRetired()&&screen.finishing,"wrong catalog detail is closed");
   screen=new Screen();ok(!screen.closeIfCatalogRetired()&&!screen.finishing,"direct unbound detail remains eligible");
   if(totals-before!=11)throw new AssertionError("guard count");
   System.out.println("TV598 CATALOG GUARDS 11/11 inert framework only");
 }
 static int totals;''')
 replace('"/9; no Android");}', '"/9; no Android");ownershipGuards();}')
 runner=stage/'test-current.py';runner.write_text(s)
 sp.run(['python3','-I','-B',str(runner),str(stage)],check=True,timeout=100)
print('TV598_SEARCH_OWNERS_CURRENT_SOURCE_WITH_NEGATIVE_CONTROLS_NOT_ANDROID')
