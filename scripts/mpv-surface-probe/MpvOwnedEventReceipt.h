#pragma once

#include "MpvPresentationReceipt.h"

namespace fm593_stream {

// Lives on the same client/event worker as the owned mpv handle.
// A successful submission or a naked FILE_LOADED event is never a media receipt.
class EventReceipt final {
    uint64_t request_ = 0;
    int64_t accepted_ = 0;
    int64_t started_ = 0;
    bool loaded_ = false;
    bool replied_ = false;
    bool poisoned_ = false;

public:
    bool usable() const noexcept { return !poisoned_; }
    uint64_t active_request() const noexcept { return request_; }

    void submitted(uint64_t request) noexcept {
        // Start/load may arrive before the matching load receipt, but no state
        // observed BEFORE this new command can be used for it.
        request_ = request;
        accepted_ = started_ = 0;
        loaded_ = replied_ = false;
    }

    void retired() noexcept { submitted(0); }

    int64_t ready(uint64_t request) const noexcept {
        return usable() && request && request == request_ && replied_ &&
                loaded_ && accepted_ > 0 && accepted_ == started_ ? accepted_ : 0;
    }

    void consume(const mpv_event &event) noexcept {
        if (event.event_id == MPV_EVENT_QUEUE_OVERFLOW || event.event_id == MPV_EVENT_SHUTDOWN) {
            // With a gap, abandoning only this request is unsafe. An old queued
            // event must not make any later request on this handle appear ready.
            retired();
            poisoned_ = true;
            return;
        }
        if (!usable() || !request_) return;
        switch (event.event_id) {
        case MPV_EVENT_COMMAND_REPLY:
            if (event.reply_userdata == request_) {
                if (replied_ || event.error < 0 ||
                        !(accepted_ = fingmi593::mpvAcceptedPlaylistEntry(event))) {
                    retired();
                } else {
                    replied_ = true;
                }
            }
            break;
        case MPV_EVENT_START_FILE: {
            auto *start = static_cast<const mpv_event_start_file *>(event.data);
            // Even a replay of the same playlist ID is a new start, not the
            // one-shot owned request which previously earned this receipt.
            if (ready(request_)) {
                retired();
                break;
            }
            started_ = start && start->playlist_entry_id > 0 ? start->playlist_entry_id : 0;
            loaded_ = false;
            break;
        }
        case MPV_EVENT_FILE_LOADED:
            loaded_ = started_ > 0;
            break;
        case MPV_EVENT_END_FILE: {
            auto *end = static_cast<const mpv_event_end_file *>(event.data);
            if (!end || (accepted_ > 0 && end->playlist_entry_id == accepted_)) {
                retired();
            } else if (end->playlist_entry_id == started_) {
                started_ = 0;
                loaded_ = false;
            }
            break;
        }
        default:
            break;
        }
    }
};
} // namespace fm593_stream
