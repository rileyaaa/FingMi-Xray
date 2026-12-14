#pragma once
#include "MpvPlaybackClock.h"
#include <cstdint>
#include <cstring>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>

namespace fingmi593 {

// Internal wire values; no ABI identifier is shared across media generations.
enum class FixtureTrackType : uint8_t { Video = 1, Audio = 2, Subtitle = 3 };

struct FixtureTrack {
    FixtureTrackType type;
    int id, channels, sampleRate, width, height, flags;
    std::string codec, language, title;

    auto fields() const {
        return std::tie(type, id, channels, sampleRate, width, height, flags, codec, language, title);
    }
    bool operator==(const FixtureTrack &other) const { return fields() == other.fields(); }
    bool selected() const { return (flags & 1) != 0; }
};

struct FixtureTracks {
    uint64_t media = 0, revision = 0;
    std::vector<FixtureTrack> entries;

    const FixtureTrack *find(FixtureTrackType type, int id) const {
        for (const auto &track : entries) if (track.type == type && track.id == id) return &track;
        return nullptr;
    }

    std::vector<uint8_t> bytes(bool dual = false) const {
        constexpr unsigned kWireVersion = 1;
        std::vector<uint8_t> out;
        auto write = [&](uint64_t n, size_t size) {
            for (size_t i = size; i > 0; --i)
                out.push_back(static_cast<uint8_t>(n >> (8 * (i - 1))));
        };
        auto string = [&](const std::string &s) {
            write(s.size(), 1);
            out.insert(out.end(), s.begin(), s.end());
        };
        write(dual ? 2 : kWireVersion, 1);
        write(media, 8);
        write(revision, 8);
        write(entries.size(), 1);
        for (const auto &t : entries) {
            write(static_cast<uint8_t>(t.type), 1);
            write(t.id, 4);
            write(t.flags, 1);
            write(t.channels, 4);
            write(t.sampleRate, 4);
            write(t.width, 4);
            write(t.height, 4);
            string(t.codec); string(t.language); string(t.title);
        }
        return out;
    }
};

class MpvTrackCatalog {
public:
    static constexpr uint64_t kObserveTracks = 6;

    bool observe(mpv_handle *p) const {
        // An unkeyed property event is only a dirty notification. Its payload
        // cannot prove which playlist entry owned the metadata.
        return mpv_observe_property(p, kObserveTracks, "track-list", MPV_FORMAT_NONE) >= 0;
    }
    void consume(mpv_handle *p, const PlaybackClock &clock, const mpv_event &e) {
        if ((e.event_id == MPV_EVENT_PROPERTY_CHANGE && e.reply_userdata == kObserveTracks) ||
            e.event_id == MPV_EVENT_START_FILE || e.event_id == MPV_EVENT_FILE_LOADED ||
            e.event_id == MPV_EVENT_END_FILE || e.event_id == MPV_EVENT_SET_PROPERTY_REPLY)
            dirty_ = true;
        if (e.event_id != MPV_EVENT_GET_PROPERTY_REPLY || !pending_ || pending_ != e.reply_userdata)
            return;
        pending_ = 0;
        if (!entry_ || entry_ != clock.trackPlaylistEntry() || state_.media != clock.state().media) return;
        const auto *prop = static_cast<const mpv_event_property *>(e.data);
        if (e.error < 0 || !prop || prop->format != MPV_FORMAT_NODE || !prop->data) return;
        const auto &node = *static_cast<const mpv_node *>(prop->data);
        if (step_ == Step::Before) {
            if (playingEntry(node) != entry_) { replace({}); return; }
            ask(p, Step::Catalog);
        } else if (step_ == Step::Catalog) {
            staged_ = parse(node);
            ask(p, Step::After);
        } else if (step_ == Step::After) {
            if (playingEntry(node) == entry_) replace(std::move(staged_));
            else replace({});
            staged_.clear();
        }
    }

    void refresh(mpv_handle *p, const PlaybackClock &clock) {
        const auto media = clock.state().media;
        const auto entry = clock.trackPlaylistEntry();
        if (state_.media != media || entry != entry_) {
            entry_ = entry;
            pending_ = 0;
            staged_.clear();
            dirty_ = true;
            if (state_.media != media) {
                state_.media = media;
                state_.revision++;
            }
            replace({});
        }
        if (dirty_ && entry_ && !pending_) {
            dirty_ = false;
            ask(p, Step::Before);
        }
    }

    bool select(mpv_handle *p, const PlaybackClock &clock, uint64_t media, uint64_t receipt,
                FixtureTrackType type, int id) const {
        const char *property = type == FixtureTrackType::Audio ? "aid" :
                               type == FixtureTrackType::Subtitle ? "sid" : nullptr;
        if (!property || !receipt || state_.media != media || clock.state().media != media ||
            !state_.find(type, id) || !entry_ || entry_ != clock.trackPlaylistEntry()) return false;
        int64_t value = id;
        return mpv_set_property_async(p, receipt, property, MPV_FORMAT_INT64, &value) >= 0;
    }

    const FixtureTracks &state() const { return state_; }

private:
    enum class Step { Before, Catalog, After };

    void ask(mpv_handle *p, Step step) {
        // These property calls are asynchronous because the owner also renders
        // libmpv video. A synchronous property get can deadlock the renderer.
        if (next_ == (uint64_t{1} << 60)) return;
        const auto id = next_++;
        const char *property = step == Step::Catalog ? "track-list" : "playlist";
        if (mpv_get_property_async(p, id, property, MPV_FORMAT_NODE) >= 0) {
            pending_ = id;
            step_ = step;
        }
    }

    void replace(std::vector<FixtureTrack> tracks) {
        if (state_.entries != tracks) {
            state_.entries = std::move(tracks);
            state_.revision++;
        }
    }

    static int64_t playingEntry(const mpv_node &node) {
        if (node.format != MPV_FORMAT_NODE_ARRAY || !node.u.list || node.u.list->num != 1 ||
                !node.u.list->values) return 0;
        const auto &entry = node.u.list->values[0]; // Only one local fixture, not general playlist URLs.
        const auto *id = field(entry, "id");
        return flag(entry, "playing") && id && id->format == MPV_FORMAT_INT64 ? id->u.int64 : 0;
    }

    static const mpv_node *field(const mpv_node &map, std::string_view key) {
        if (map.format != MPV_FORMAT_NODE_MAP || !map.u.list || !map.u.list->keys) return nullptr;
        for (int i = 0; i < map.u.list->num; ++i)
            if (map.u.list->keys[i] && key == map.u.list->keys[i]) return &map.u.list->values[i];
        return nullptr;
    }

    static int number(const mpv_node &map, std::string_view key, int absent = -1) {
        const auto *n = field(map, key);
        return n && n->format == MPV_FORMAT_INT64 && n->u.int64 >= 0 &&
                n->u.int64 <= 2147483647 ? static_cast<int>(n->u.int64) : absent;
    }

    static bool flag(const mpv_node &map, std::string_view key) {
        const auto *n = field(map, key);
        return n && n->format == MPV_FORMAT_FLAG && n->u.flag;
    }

    static std::string string(const mpv_node &map, std::string_view key) {
        const auto *n = field(map, key);
        if (!n || n->format != MPV_FORMAT_STRING || !n->u.string) return {};
        const size_t len = strnlen(n->u.string, 97);
        if (len > 96) return {}; // No truncated UTF-8 or unrestricted native metadata.
        return {n->u.string, len};
    }

public:
    // The open player can preserve both main-selection indices in wire v2.
    static std::vector<FixtureTrack> parse(const mpv_node &array, bool dual = false) {
        if (array.format != MPV_FORMAT_NODE_ARRAY || !array.u.list ||
            !array.u.list->values || array.u.list->num > 48) return {};
        std::vector<FixtureTrack> result;
        for (int i = 0; i < array.u.list->num; ++i) {
            const auto &node = array.u.list->values[i];
            const auto t = string(node, "type");
            const int id = number(node, "id");
            if (id <= 0) return {};
            FixtureTrackType type;
            if (t == "audio") type = FixtureTrackType::Audio;
            else if (t == "video") type = FixtureTrackType::Video;
            else if (t == "sub") type = FixtureTrackType::Subtitle;
            else continue;
            if (flag(node, "image") || flag(node, "albumart")) continue;
            auto codec = string(node, "codec");
            if (flag(node, "external")) {
                // Only V2 owned captions that came from the in-memory WebVTT renderer.
                // Do not copy the URI, original file name or cue payload into the track list.
                const auto *path = field(node, "external-filename");
                constexpr char prefix[] = "memory://WEBVTT\n\n";
                if (!dual || type != FixtureTrackType::Subtitle || codec != "webvtt" ||
                        !path || path->format != MPV_FORMAT_STRING || !path->u.string ||
                        std::strncmp(path->u.string, prefix, sizeof(prefix) - 1) ||
                        string(node, "title").find("fm593-vtt:") != 0) continue;
                codec = "fm593-vtt";
            } else if (codec == "fm593-vtt") continue;
            for (const auto &existing : result)
                if (existing.type == type && existing.id == id) return {};
            const bool selected = flag(node, "selected") && number(node, "main-selection") == 0;
            const bool secondary = dual && type == FixtureTrackType::Subtitle && flag(node, "selected") &&
                                   number(node, "main-selection") == 1;
            const int flags = (secondary ? 8 : 0) + (selected ? 1 : 0) + (flag(node, "default") ? 2 : 0) +
                              (flag(node, "forced") ? 4 : 0);
            result.push_back({type, id, number(node, "demux-channel-count"), number(node, "demux-samplerate"),
                              number(node, "demux-w"), number(node, "demux-h"), flags,
                              codec, string(node, "lang"), string(node, "title")});
        }
        return result;
    }

private:
    bool dirty_ = true;
    int64_t entry_ = 0;
    uint64_t pending_ = 0, next_ = uint64_t{1} << 59;
    Step step_ = Step::Before;
    std::vector<FixtureTrack> staged_;
    FixtureTracks state_;
};

} // namespace fingmi593
