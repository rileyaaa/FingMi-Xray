package com.fongmi.android.tv.player.sabr;

import androidx.media3.common.C;
import androidx.media3.common.ParserException;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.util.Util;
import androidx.media3.datasource.DataSourceException;
import androidx.media3.exoplayer.source.chunk.ChunkIndexReader;
import androidx.media3.extractor.ChunkIndex;

import com.github.catvod.runtime.NewPipeRuntime.Track;

import java.io.IOException;

final class SabrIndex {

    private final ChunkIndex chunks;

    private SabrIndex(ChunkIndex chunks) {
        this.chunks = chunks;
    }

    static SabrIndex parse(Track track, byte[] header) throws IOException {
        if (track.initEnd() >= header.length) throw ParserException.createForMalformedContainer("Invalid SABR initialization range", null);
        return new SabrIndex(ChunkIndexReader.readAfterInitialization(header, track.indexStart(), track.indexEnd() + 1, track.mimeType()));
    }

    int sequence(long position) throws DataSourceException {
        int low=0, high=chunks.length-1, index=C.INDEX_UNSET;
        while(low<=high) {
            int middle=(low+high)>>>1;
            if(chunks.offsets[middle]<=position) { index=middle; low=middle+1; } else high=middle-1;
        }
        if(index!=C.INDEX_UNSET && position-chunks.offsets[index]>=chunks.sizes[index]) index=C.INDEX_UNSET;
        if (index == C.INDEX_UNSET) throw new DataSourceException(PlaybackException.ERROR_CODE_IO_READ_POSITION_OUT_OF_RANGE);
        return index + 1;
    }

    long time(int sequence) {
        return Util.usToMs(chunks.timesUs[sequence - 1]);
    }

    long offset(int sequence) {
        return chunks.offsets[sequence - 1];
    }

    long size(int sequence) {
        return sequence < 1 || sequence > chunks.length ? C.LENGTH_UNSET : chunks.sizes[sequence - 1];
    }

    long length() {
        return chunks.length == 0 ? 0 : Math.addExact(chunks.offsets[chunks.length-1],chunks.sizes[chunks.length-1]);
    }
}
