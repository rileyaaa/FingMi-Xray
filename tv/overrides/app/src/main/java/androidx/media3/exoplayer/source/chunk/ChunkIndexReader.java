package androidx.media3.exoplayer.source.chunk;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.exoplayer.analytics.PlayerId;
import androidx.media3.extractor.ChunkIndex;
import androidx.media3.extractor.DefaultExtractorInput;
import java.io.EOFException;
import java.io.IOException;
import java.util.List;

/** Read the actual initialization/index bytes through the stock MP4/WebM extractors. */
public final class ChunkIndexReader {
    private ChunkIndexReader() {}
    public static ChunkIndex readAfterInitialization(byte[] header, long indexStart, long indexEnd, String mime) throws IOException {
        if (header == null || indexStart < 0 || indexEnd <= indexStart || indexEnd > header.length ||
                indexEnd > 32 * 1024 * 1024) throw new IOException("Invalid media index range");
        Format format = new Format.Builder().setContainerMimeType(mime).build();
        int type = MimeTypes.isAudio(mime) ? C.TRACK_TYPE_AUDIO : C.TRACK_TYPE_VIDEO;
        ChunkExtractor extractor = new BundledChunkExtractor.Factory().createProgressiveMediaExtractor(
                type,format,false,List.of(),null,PlayerId.UNSET);
        if (extractor == null) throw new IOException("Unsupported indexed container");
        final int[] cursor = {0};
        DefaultExtractorInput input = new DefaultExtractorInput((target,offset,length) -> {
            int count = Math.min(length,(int)indexEnd-cursor[0]);
            if (count == 0) return C.RESULT_END_OF_INPUT;
            System.arraycopy(header,cursor[0],target,offset,count);cursor[0]+=count;return count;
        },0,C.LENGTH_UNSET);
        try {
            extractor.init(null,C.TIME_UNSET,C.TIME_UNSET);
            while (extractor.getChunkIndex() == null && extractor.read(input)) {
                if (Thread.currentThread().isInterrupted()) throw new java.io.InterruptedIOException();
            }
            ChunkIndex result = extractor.getChunkIndex();
            if (result == null || result.length == 0) throw new IOException("Missing media chunk index");
            long previousEnd = 0;
            for (int i=0;i<result.length;i++) {
                if (result.sizes[i] <= 0 || result.offsets[i] < previousEnd ||
                        result.offsets[i] > Long.MAX_VALUE-result.sizes[i])
                    throw new IOException("Invalid media chunk bounds");
                previousEnd = result.offsets[i]+result.sizes[i];
            }
            return result;
        } catch (EOFException truncated) { throw new IOException("Truncated media index",truncated); }
        finally { extractor.release(); }
    }
}
