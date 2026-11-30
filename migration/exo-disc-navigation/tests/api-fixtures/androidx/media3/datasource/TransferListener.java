// TEST-ONLY API fixture, not an Android/Media3 implementation.
package androidx.media3.datasource;
public interface TransferListener {
 void onTransferInitializing(DataSource s,DataSpec d,boolean n);
 void onTransferStart(DataSource s,DataSpec d,boolean n);
 void onBytesTransferred(DataSource s,DataSpec d,boolean n,int count);
 void onTransferEnd(DataSource s,DataSpec d,boolean n);
}
