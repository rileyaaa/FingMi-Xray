package androidx.media3.exoplayer.source.iso;

import static org.junit.Assert.*;
import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.IsoUri;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class IsoEditionUriTest {
    @Test public void encodedPathAndQueryAreUntouched() {
        String[] values={
            "https://media.invalid/A%2Fb%20%E4%B8%AD.iso?token=a%2B%2F%3D&x=1&x=2#old",
            "http://127.0.0.1:12345/proxy?url=https%3A%2F%2Fexample.invalid%2Ffilm.iso",
            "file:///storage/emulated/0/A%20B.iso",
            "content://com.example.files/document/primary%3AFilm.iso?foo=%2520",
            "smb://user@server/share/film.iso"
        };
        for(String text:values) {
            Uri original=Uri.parse(text);
            for(int index:new int[]{0,1,17,Integer.MAX_VALUE}) {
                Uri next=IsoUri.withEditionIndex(original,index);
                assertEquals(original.getScheme(),next.getScheme());
                assertEquals(original.getEncodedAuthority(),next.getEncodedAuthority());
                assertEquals(original.getEncodedPath(),next.getEncodedPath());
                assertEquals(original.getEncodedQuery(),next.getEncodedQuery());
                assertEquals("edition="+index,next.getEncodedFragment());
                assertEquals(index,IsoUri.parseEditionIndex(next));
                assertEquals(index,IsoMediaSource.parseEditionIndex(next));
                assertEquals(next,IsoUri.withEditionIndex(next,index));
            }
            assertSame(original,IsoUri.withEditionIndex(original,C.INDEX_UNSET));
        }
    }

    @Test public void originalParserGrammarAndInvalidInput() {
        String[] fragments={"", "section", "edition=", "edition=x", "edition=2147483648",
                            "edition=1&foo=2", "Edition=1", "edition=-2", "edition=+4", "edition=%30%35"};
        int[] expected={C.INDEX_UNSET,C.INDEX_UNSET,C.INDEX_UNSET,C.INDEX_UNSET,C.INDEX_UNSET,
                        C.INDEX_UNSET,C.INDEX_UNSET,-2,4,5};
        for(int i=0;i<fragments.length;i++) {
            Uri uri=Uri.parse("https://media.invalid/movie.iso#"+fragments[i]);
            assertEquals(expected[i],IsoUri.parseEditionIndex(uri));
            assertEquals(expected[i],IsoMediaSource.parseEditionIndex(uri));
        }
        Uri uri=Uri.parse("https://media.invalid/movie.iso");
        try {IsoUri.withEditionIndex(uri,-2);fail("negative accepted");}
        catch(IllegalArgumentException expectedError){}
        try {IsoUri.withEditionIndex(Uri.parse("mailto:a@example.invalid"),1);fail("opaque accepted");}
        catch(IllegalArgumentException expectedError){}
    }

    @Test public void actualIsoMediaSourceFactoryConsumesEdition() {
        Uri uri=Uri.parse("https://media.invalid/movie.iso?token=%2F");
        IsoMediaSource.Factory factory=new IsoMediaSource.Factory(()->new ByteArrayDataSource(new byte[]{1,2,3}));
        IsoMediaSource first=(IsoMediaSource)factory.createMediaSource(new MediaItem.Builder().setUri(uri).build());
        assertEquals(C.INDEX_UNSET,first.getSelectedMediaEditionIndex());
        Uri selected=IsoUri.withEditionIndex(uri,17);
        IsoMediaSource second=(IsoMediaSource)factory.createMediaSource(new MediaItem.Builder().setUri(selected).build());
        assertEquals(17,second.getSelectedMediaEditionIndex());
        assertEquals(selected,second.getMediaItem().localConfiguration.uri);
        assertEquals(uri.getEncodedQuery(),second.getMediaItem().localConfiguration.uri.getEncodedQuery());
    }
}
