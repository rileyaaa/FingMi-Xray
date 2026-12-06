package android.content;
import java.util.Map;
public interface SharedPreferences {
 Map<String,?> getAll(); boolean contains(String k);
 String getString(String k,String d); boolean getBoolean(String k,boolean d); Editor edit();
 interface Editor { Editor putString(String k,String v); Editor putBoolean(String k,boolean v); Editor remove(String k); boolean commit(); }
}