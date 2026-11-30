// TEST-ONLY API fixture, not an Android/Media3 implementation.
package androidx.media3.datasource;
import android.net.Uri; import java.io.IOException;
public interface DataSource {void addTransferListener(TransferListener l); long open(DataSpec s)throws IOException; int read(byte[] b,int o,int n)throws IOException; Uri getUri(); void close()throws IOException;}
