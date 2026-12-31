import com.sun.jdi.*;
import com.sun.jdi.connect.AttachingConnector;
import java.util.*;
/** Failure-only read-only owner comparison, no calls or writes, synthetic app. */
public final class LibraryOwnerDebug {
 static Value get(ObjectReference o,String n){if(o==null)return null;var f=o.referenceType().allFields().stream().filter(x->x.name().equals(n)).toList();return f.size()==1?o.getValue(f.get(0)):null;}
 static ObjectReference obj(Value v){return v instanceof ObjectReference o?o:null;}
 static String str(Value v){return v instanceof StringReference s?s.value():"";}
 static void out(String n,boolean b){System.out.println(n+"="+(b?1:0));}
 public static void main(String[] args)throws Exception{
  AttachingConnector c=Bootstrap.virtualMachineManager().attachingConnectors().stream().filter(x->x.name().equals("com.sun.jdi.SocketAttach")).findFirst().orElseThrow();var p=c.defaultArguments();p.get("hostname").setValue("127.0.0.1");p.get("port").setValue(args[0]);p.get("timeout").setValue("6000");var vm=c.attach(p);boolean suspended=false;
  try{vm.suspend();suspended=true;
   var ts=vm.classesByName("com.fongmi.android.tv.ui.activity.VideoActivity");if(ts.size()!=1)throw new IllegalStateException();
   var vs=ts.get(0).instances(4);out("ONE_ACTIVITY",vs.size()==1);
   for(int i=0;i<vs.size();i++){var v=vs.get(i);String k="V"+i;var h=obj(get(v,"mHistory"));var controller=obj(get(v,"mVod"));var state=obj(get(controller,"state"));var sh=obj(get(state,"history"));
    out(k+"_HISTORY_PRESENT",h!=null);out(k+"_STATE_HISTORY_PRESENT",sh!=null);out(k+"_SAME_HISTORY",h!=null&&h.equals(sh));out(k+"_KEY_EQUAL",h!=null&&sh!=null&&str(get(h,"key")).equals(str(get(sh,"key"))));
    var catalog=obj(get(v,"detailCatalogId"));var types=vm.classesByName("com.fongmi.android.tv.api.config.VodConfig$Loader");Value active=null;if(types.size()==1){var f=types.get(0).fieldByName("INSTANCE");if(f!=null){var config=obj(get(obj(types.get(0).getValue(f)),"config"));active=get(config,"id");}}
    out(k+"_CATALOG_UNBOUND",catalog==null);out(k+"_CATALOG_EQUAL",catalog!=null&&Objects.equals(get(catalog,"value"),active));
    out(k+"_HISTORY_CID_EQUAL",h!=null&&Objects.equals(get(h,"cid"),active));
    var binding=obj(get(v,"mBinding"));var keep=obj(get(binding,"keep"));out(k+"_KEEP_PRESENT",keep!=null);String desc=str(get(keep,"mContentDescription"));out(k+"_KEEP_SAVED",desc.equals("Keep, saved"));out(k+"_KEEP_NOT_SAVED",desc.equals("Keep, not saved"));
   }
   var homes=vm.classesByName("com.fongmi.android.tv.ui.activity.HomeActivity");
   if(homes.size()==1){int i=0;for(var h:homes.get(0).instances(4)){String k="H"+(i++);var adapter=obj(get(h,"mHistoryAdapter"));var items=obj(get(adapter,"mItems"));var size=get(items,"size");out(k+"_HISTORY_COUNT_KNOWN",size instanceof IntegerValue);out(k+"_HISTORY_EMPTY",size instanceof IntegerValue n&&n.value()==0);out(k+"_RESUMED",get(h,"homeResumed") instanceof BooleanValue b&&b.value());out(k+"_READ_RETRY",get(h,"mHistoryReadNeedsRetry") instanceof BooleanValue b&&b.value());out(k+"_DELETE_MODE",get(obj(get(h,"mPresenter")),"delete") instanceof BooleanValue b&&b.value());}}
   System.out.println("DEBUG_READ_DONE=1");
  }finally{if(suspended)vm.resume();vm.dispose();}
 }
}
