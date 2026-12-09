#pragma once
#include <mpv/client.h>
#include <cstdint>
#include <cstring>

namespace fingmi593 {

// Owned by the native render worker. A load reply which accepts the command
// does not establish that the corresponding playlist entry started/loaded.
class PresentationReceipt {
public:
    void expect(uint64_t media) {
        expectedMedia_ = media;
        matchingEntry_ = 0;
        started_ = unloaded();
        loaded_ = false;
        hasDecoded_ = false;
        announcedSurface_ = 0;
    }

    bool loadFixture(mpv_handle *player, uint64_t media, const char *fixture) {
        expect(media);
        mpv_node args[3]{};
        char name[] = "loadfile";
        char replace[] = "replace";
        args[0].format = args[1].format = args[2].format = MPV_FORMAT_STRING;
        args[0].u.string = name;
        args[1].u.string = const_cast<char *>(fixture);
        args[2].u.string = replace;
        mpv_node_list list{3, args, nullptr};
        mpv_node command{};
        command.format = MPV_FORMAT_NODE_ARRAY;
        command.u.list = &list;
        return mpv_command_node_async(player, media, &command) >= 0;
    }

    void consume(const mpv_event &event) {
        switch (event.event_id) {
        case MPV_EVENT_COMMAND_REPLY:
            if (expectedMedia_ && event.reply_userdata == expectedMedia_) {
                matchingEntry_ = event.error >= 0 ? acceptedEntry(event) : 0;
                if (!matchingEntry_) hasDecoded_ = false;
            }
            break;
        case MPV_EVENT_START_FILE: {
            auto *start = static_cast<const mpv_event_start_file *>(event.data);
            started_ = start ? start->playlist_entry_id : unloaded();
            loaded_ = false;
            hasDecoded_ = false;
            break;
        }
        case MPV_EVENT_FILE_LOADED:
            loaded_ = started_ != unloaded();
            break;
        case MPV_EVENT_END_FILE: {
            auto *end = static_cast<const mpv_event_end_file *>(event.data);
            if (!end || end->playlist_entry_id == started_) {
                started_ = unloaded();
                loaded_ = false;
                hasDecoded_ = false;
            }
            break;
        }
        case MPV_EVENT_QUEUE_OVERFLOW:
        case MPV_EVENT_SHUTDOWN: {
            // Without exact order, do not attribute frames to any previous
            // receipt (or any command already in the queue).
            expect(0);
            break;
        }
        default:
            break;
        }
    }

    void invalidateDrawableFrame() { hasDecoded_ = false; }

    // 'decoded' means libmpv queued a real new frame, not an OSD redraw.
    // This function must only be called AFTER a successful actual EGL swap.
    uint64_t swapped(uint64_t surface, bool decoded) {
        if (!surface || !expectedMedia_ || !matchingEntry_ || !loaded_ || started_ != matchingEntry_)
            return 0;
        if (decoded) hasDecoded_ = true;
        if (!hasDecoded_ || announcedSurface_ == surface)
            return 0;
        announcedSurface_ = surface;
        return expectedMedia_;
    }

private:
    static int64_t unloaded() { return 0; }
    static int64_t acceptedEntry(const mpv_event &event) {
        auto *reply = static_cast<const mpv_event_command *>(event.data);
        if (!reply || reply->result.format != MPV_FORMAT_NODE_MAP || !reply->result.u.list) return 0;
        auto *map = reply->result.u.list;
        for (int i = 0; i < map->num; ++i) {
            const auto &value = map->values[i];
            if (std::strcmp(map->keys[i], "playlist_entry_id") == 0 &&
                    value.format == MPV_FORMAT_INT64 && value.u.int64 > 0) return value.u.int64;
        }
        return 0;
    }
    uint64_t expectedMedia_ = 0;
    int64_t matchingEntry_ = 0, started_ = 0;
    bool loaded_ = false, hasDecoded_ = false;
    uint64_t announcedSurface_ = 0;
};

} // namespace fingmi593
