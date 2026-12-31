package com.fongmi.android.tv.playback.live;

public interface LiveDataSource {

    void getUrl(LivePlayRequest request);

    void cancelUrl();

    // The ordinary ViewModel owns its URL work across screen changes.
    // The TV adapter additionally binds each extraction to one screen.
    default boolean ownsPendingUrl(LivePlayRequest request) {
        return true;
    }
}
