package com.fongmi.android.tv.browse;

import android.text.TextUtils;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaMetadata;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.api.LiveApi;
import com.fongmi.android.tv.api.config.LiveConfig;
import com.fongmi.android.tv.bean.Channel;
import com.fongmi.android.tv.bean.Epg;
import com.fongmi.android.tv.bean.EpgData;
import com.fongmi.android.tv.bean.Group;
import com.fongmi.android.tv.bean.Keep;
import com.fongmi.android.tv.bean.Live;
import com.fongmi.android.tv.bean.Result;
import com.fongmi.android.tv.db.AppDatabase;
import com.fongmi.android.tv.playback.live.LivePlayRequest;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.google.common.collect.ImmutableList;

import java.util.ConcurrentModificationException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.BooleanSupplier;
import java.util.stream.IntStream;

class LiveBrowse {

    static final String LIVE_GROUP = "LG:";
    static final String LIVE_CH = "LC:";

    @NonNull
    static ImmutableList<MediaItem> getGroups() {
        return providers(liveHome()).entrySet().stream()
                .map(row -> BrowseTree.folder(LIVE_GROUP + row.getKey(), row.getValue().getName(), R.drawable.ic_browse_folder))
                .collect(ImmutableList.toImmutableList());
    }

    static List<MediaItem> search(String keyword) {
        ImmutableList.Builder<MediaItem> items = ImmutableList.builder();
        Live live = liveHome();
        for (Map.Entry<String, Group> row : providers(live).entrySet()) {
            List<Channel> channels = row.getValue().getChannel();
            for (int i = 0; i < channels.size(); i++) {
                Channel channel = channels.get(i);
                if (!BrowseSearch.key(channel.getName()).contains(keyword) && !BrowseSearch.key(channel.getShow()).contains(keyword) && !BrowseSearch.key(channel.getNumber()).contains(keyword)) continue;
                // Browse IDs retain the provider and row. Equal display names
                // can represent different streams; don't drop either result.
                items.add(channelItem(live, row.getKey(), channel, i));
            }
        }
        return items.build();
    }

    @NonNull
    static ImmutableList<MediaItem> getFavorites() {
        Set<String> names = new HashSet<>();
        Set<String> keeps = new HashSet<>();
        Keep.getLive().forEach(keep -> keeps.add(keep.getKey()));
        ImmutableList.Builder<MediaItem> items = ImmutableList.builder();
        Live live = liveHome();
        for (Map.Entry<String, Group> row : providers(live).entrySet()) {
            List<Channel> channels = row.getValue().getChannel();
            for (int i = 0; i < channels.size(); i++) {
                Channel channel = channels.get(i);
                if (keeps.contains(channel.getName()) && names.add(channel.getName())) items.add(channelItem(live, row.getKey(), channel, i));
            }
        }
        return items.build();
    }

    @Nullable
    static BrowseTree.LiveGuide captureGuide(String mediaId) {
        LiveEntry entry = lookupGuide(mediaId);
        return entry == null ? null : guideFor(mediaId, entry);
    }

    private static Guide guideFor(String mediaId, LiveEntry entry) {
        LiveConfig source = LiveConfig.get();
        return new Guide(mediaId, entry, source.currentLoad(source.getConfig()));
    }

    // An LC identifier describes a position, not a station. Never reload the catalog to refresh it.
    @Nullable
    private static LiveEntry lookupGuide(String mediaId) {
        try {
            return findEntry(mediaId, false);
        } catch (IndexOutOfBoundsException | ConcurrentModificationException changed) {
            return null;
        }
    }

    private record Guide(String id, LiveEntry entry, BooleanSupplier owner) implements BrowseTree.LiveGuide {
        @Override
        public boolean current() {
            if (!owner.getAsBoolean()) return false;
            LiveEntry selected = lookupGuide(id);
            return selected != null && selected.live == entry.live && selected.group == entry.group
                    && selected.channel == entry.channel;
        }

        @Nullable
        @Override
        public MediaMetadata load() {
            if (!current()) return null;
            Live live = entry.live;
            Channel channel = entry.channel;
            boolean empty;
            synchronized (channel) {
                empty = channel.getData(live.getZoneId()).getList().isEmpty();
            }
            if (empty && !live.getEpgXml().isEmpty()) LiveApi.parseXml(live);
            if (!current() || Thread.currentThread().isInterrupted()) return null;
            LiveApi.getEpg(channel, live.getZoneId());
            return current() ? metadata(live, channel) : null;
        }
    }

    private static MediaMetadata metadata(Live live, Channel channel) {
        EpgData data;
        synchronized (channel) {
            Epg epg = channel.getData(live.getZoneId());
            int current = epg.getInRange();
            data = current < 0 ? null : epg.getList().get(current);
        }
        return MediaItemFactory.buildLiveMetadata(channel.getShow(), data, BrowseTree.artwork(channel.getLogo(), R.drawable.ic_browse_tv)).buildUpon().setIsBrowsable(false).setIsPlayable(true).build();
    }

    @NonNull
    static ImmutableList<MediaItem> getChannels(@NonNull String parentId) {
        Live live = liveHome();
        String key = parentId.substring(LIVE_GROUP.length());
        Group group = findGroup(live, key);
        if (group == null) return ImmutableList.of();
        List<Channel> channels = group.getChannel();
        return IntStream.range(0, channels.size()).mapToObj(i -> channelItem(live, key, channels.get(i), i)).collect(ImmutableList.toImmutableList());
    }

    private static MediaItem channelItem(Live live, String groupKey, Channel channel, int index) {
        String id = LIVE_CH + groupKey + '|' + index;
        String title = channel.getNumber() + " " + channel.getShow();
        return new MediaItem.Builder().setMediaId(id)
                .setMediaMetadata(metadata(live, channel).buildUpon().setTitle(title).setDisplayTitle(title).build()).build();
    }

    @Nullable
    static MediaItem getItem(@NonNull String mediaId) {
        if (mediaId.startsWith(LIVE_GROUP)) {
            Group group = findGroup(liveHome(), mediaId.substring(LIVE_GROUP.length()));
            return group == null ? null : BrowseTree.folder(mediaId, group.getName(), R.drawable.ic_browse_folder);
        }
        LiveEntry entry = findEntry(mediaId);
        if (entry == null) return null;
        return channelItem(entry.live, entry.key, entry.channel, entry.index);
    }

    @Nullable
    static MediaItem resolve(@NonNull String mediaId) throws Exception {
        LiveEntry entry = findEntry(mediaId);
        return entry == null ? null : resolveChannel(entry, mediaId);
    }

    @Nullable
    private static LiveEntry findEntry(@NonNull String mediaId) {
        return findEntry(mediaId, true);
    }

    @Nullable
    private static LiveEntry findEntry(@NonNull String mediaId, boolean load) {
        if (!mediaId.startsWith(LIVE_CH)) return null;
        int separator = mediaId.lastIndexOf('|');
        if (separator < LIVE_CH.length()) return null;
        Live live = load ? liveHome() : LiveConfig.get().getHome();
        String key = mediaId.substring(LIVE_CH.length(), separator);
        Group group = findGroup(live, key);
        if (group == null) return null;
        int index;
        try {
            index = Integer.parseInt(mediaId.substring(separator + 1));
        } catch (NumberFormatException e) {
            return null;
        }
        List<Channel> channels = group.getChannel();
        return index < 0 || index >= channels.size() ? null : new LiveEntry(live, key, group, channels.get(index), index);
    }

    // TXT and JSON can contain distinct sections with identical labels and sizes.
    // Preserve every literal provider name (including labels containing pipes), and
    // only give subsequent occurrences a private disambiguator, never a new title.
    private static Map<String, Group> providers(Live live) {
        Map<String, Group> rows = new LinkedHashMap<>();
        Set<String> reserved = new HashSet<>();
        Group[] groups = live.getGroups().toArray(new Group[0]);
        for (Group group : groups) if (group != null) reserved.add(group.getName());
        Map<String, Integer> occurrences = new HashMap<>();
        for (Group group : groups) {
            if (group == null || group.isKeep()) continue;
            String key = group.getName();
            int position = occurrences.merge(key, 1, Integer::sum);
            if (group.isHidden()) continue;
            if (rows.containsKey(key)) {
                key += "|#" + position;
                while (reserved.contains(key)) key += "|";
            }
            rows.put(key, group);
        }
        return rows;
    }

    @Nullable
    private static Group findGroup(Live live, String name) {
        // Browsing lists provider groups. A localized Favorites row is inserted
        // first and may have the same name; use it only for legacy keep-only IDs.
        Group saved = null;
        for (Group group : live.getGroups()) {
            if (group == null || group.isHidden() || !group.getName().equals(name)) continue;
            if (!group.isKeep()) return group;
            if (saved == null) saved = group;
        }
        if (saved != null) return saved;
        return name.contains("|#") ? providers(live).get(name) : null;
    }

    @Nullable
    static MediaItem navigate(@NonNull String mediaId, int delta) throws Exception {
        if (mediaId.startsWith(LIVE_CH)) return navigateChannel(mediaId, delta);
        String liveId = ensureLoaded();
        if (liveId != null) return navigateChannel(liveId, delta);
        return null;
    }

    @Nullable
    private static MediaItem navigateChannel(@NonNull String mediaId, int delta) throws Exception {
        LiveEntry current = findEntry(mediaId);
        if (current == null) return null;
        List<Channel> channels = current.group.getChannel();
        int target = BrowseTree.wrapIndex(current.index, delta, channels.size());
        String id = LIVE_CH + current.key + '|' + target;
        return resolveChannel(new LiveEntry(current.live, current.key, current.group, channels.get(target), target), id);
    }

    @Nullable
    private static String ensureLoaded() {
        Live live = liveHome();
        String keep = live.getKeep();
        if (TextUtils.isEmpty(keep)) return null;
        String[] splits = keep.split(AppDatabase.SYMBOL, 3);
        if (splits.length < 2) return null;
        // Bookmarks store the original group / station / optional source, not a browse ID.
        boolean unnamed = splits[1].isEmpty();
        String fallback = null;
        Map<String, Group> groups = providers(live);
        if (!groups.containsKey(splits[0])) {
            Group saved = findGroup(live, splits[0]);
            if (saved == null || !saved.isKeep()) return null;
            groups.put(splits[0], saved);
        }
        for (Map.Entry<String, Group> row : groups.entrySet()) {
            if (!row.getValue().getName().equals(splits[0])) continue;
            List<Channel> channels = row.getValue().getChannel();
            for (int i = 0; i < channels.size(); i++) {
                Channel channel = channels.get(i);
                if (!channel.getName().equals(splits[1])) continue;
                String id = LIVE_CH + row.getKey() + '|' + i;
                boolean exact = splits.length == 3 && channel.findSavedLine(splits[2]) >= 0;
                if (unnamed) {
                    if (!exact) continue;
                    if (fallback != null) return null; // two unnamed rows with the same source
                } else if (exact) {
                    return id;
                }
                if (fallback == null) fallback = id;
            }
        }
        return fallback;
    }

    @Nullable
    private static MediaItem resolveChannel(LiveEntry entry, @NonNull String mediaId) throws Exception {
        Channel channel = entry.channel;
        if (TextUtils.isEmpty(channel.getCurrent())) return null;
        Guide guide = guideFor(mediaId, entry);
        // A line switch may update the original Channel object in place.
        LivePlayRequest source = LivePlayRequest.live(channel, 0);
        BooleanSupplier owner = () -> guide.current() && source.matches(channel);
        if (!owner.getAsBoolean()) return null;
        Result result = LiveApi.getUrl(channel);
        if (!owner.getAsBoolean() || TextUtils.isEmpty(result.getRealUrl())) return null;
        BrowsePlayback selection = new BrowsePlayback(mediaId, result, null, channel.getName(), owner);
        return BrowseTree.stream(selection, channel.getShow(), null, channel.getLogo()).buildUpon().setMediaMetadata(metadata(entry.live, channel)).build();
    }

    private static Live liveHome() {
        LiveConfig.get().ensureLoaded();
        return LiveConfig.get().getHome();
    }

    private record LiveEntry(Live live, String key, Group group, Channel channel, int index) {
    }
}
