package android.content;
import java.util.*;
public class Context {
 public static final int MODE_PRIVATE=0;public final boolean remote;public static Context owner;
 private final Map<String,Memory> stores=new HashMap<>();
 public Context(){this(false);}public Context(boolean remote){this.remote=remote;}
 public Context getApplicationContext(){return this;}public String getPackageName(){return "fixture.invalid";}
 public Memory getSharedPreferences(String n,int m){if(remote)throw new AssertionError("remote opened preferences");return stores.computeIfAbsent(n,k->new Memory());}

 public static class Memory implements SharedPreferences {
  public final Map<String,Object> values=new HashMap<>(), disk=new HashMap<>();public boolean failNext,failAll,failRemoval,mutateOnFailure=true;
  public Map<String,?> getAll(){return new HashMap<>(values);}public boolean contains(String k){return values.containsKey(k);}
  public String getString(String k,String d){return (String)values.getOrDefault(k,d);}public boolean getBoolean(String k,boolean d){return (Boolean)values.getOrDefault(k,d);}
  public void restart(){values.clear();values.putAll(disk);}
  public Editor edit(){return new Editor(){final Map<String,Object> writes=new HashMap<>();final Set<String> removes=new HashSet<>();
   public Editor putString(String k,String v){writes.put(k,v);return this;}public Editor putBoolean(String k,boolean v){writes.put(k,v);return this;}public Editor remove(String k){removes.add(k);return this;}
   public boolean commit(){boolean fail=failAll||failNext||(failRemoval&&removes.contains("security_delete_pending"));failNext=false;
    if(!fail||mutateOnFailure){removes.forEach(values::remove);values.putAll(writes);}if(fail)return false;
    disk.clear();disk.putAll(values);return true;}
  };}
 }
}