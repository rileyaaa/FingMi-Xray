// TEST-ONLY API fixture, not an Android/Media3 implementation.
package android.net;
import java.io.File;
public final class Uri { private final String value; private Uri(String s){value=s;} public static Uri fromFile(File f){return new Uri(f.toURI().toString());} @Override public boolean equals(Object o){return o instanceof Uri && value.equals(((Uri)o).value);} @Override public int hashCode(){return value.hashCode();} }
