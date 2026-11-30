// TEST-ONLY API fixture, not an Android/Media3 implementation.
package androidx.media3.datasource; import android.net.Uri; public final class DataSpec {public final Uri uri; public final long position,length; public DataSpec(Uri u,long p,long l){uri=u;position=p;length=l;} }
