#pragma once
#include "MpvPresentationReceipt.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <optional>
#include <utility>

namespace fingmi593 {

enum class PlaybackPhase { Idle, Buffering, Ready, Ended, Error };

struct PlaybackState {
    uint64_t media = 0;
    PlaybackPhase phase = PlaybackPhase::Idle;
    bool paused = true;
    bool pausedForCache = false;
    int64_t positionMs = -1; // Undefined until a real native property sample.
    int64_t durationMs = -1;
    uint64_t completedSeek = 0;
    uint64_t rejectedSeek = 0;
    uint64_t completedPause = 0;
    uint64_t rejectedPause = 0;
    int error = 0;
    int pcmTail = 0; // Supplemental publication state, not inferred from Player phase.
    uint64_t sequence = 0;
};

// All methods run on one native event owner. Requests never use the
// position, EOF, or clock sample of a preceding playlist entry.
class PlaybackClock {
public:
    static constexpr uint64_t kPause = 1, kPosition = 2, kDuration = 3, kCache = 4;
    static constexpr uint64_t kFirstSeek = uint64_t{1} << 48;

    bool observe(mpv_handle *p) {
        return mpv_observe_property(p, kPause, "pause", MPV_FORMAT_FLAG) >= 0 &&
            mpv_observe_property(p, kPosition, "time-pos", MPV_FORMAT_DOUBLE) >= 0 &&
            mpv_observe_property(p, kDuration, "duration", MPV_FORMAT_DOUBLE) >= 0 &&
            mpv_observe_property(p, kCache, "paused-for-cache", MPV_FORMAT_FLAG) >= 0;
    }

    bool load(mpv_handle *p, uint64_t media, const char *file) {
        if (!media || media >= kFirstSeek || media <= state_.media) return false;
        expect(media);
        // A track selected for the previous fixture must never become the new
        // file's preference just because libmpv reuses small aid/sid values.
        auto options = fileOptions();
        mpv_node index{}, args = options.node;
        index.format = MPV_FORMAT_INT64;
        index.u.int64 = -1;
        mpv_node command[] = {text("loadfile"), text(file), text("replace"), index, args};
        if (send(p, media, command, 5)) return true;
        failed(MPV_ERROR_COMMAND);
        return false;
    }

    bool pause(mpv_handle *p, uint64_t id, bool enabled) {
        if (!id || id <= priorPause_) return false;
        priorPause_ = id;
        state_.sequence++;
        pause_.reset();
        int value = enabled;
        if (mpv_set_property_async(p, id, "pause", MPV_FORMAT_FLAG, &value) < 0) {
            state_.rejectedPause = id;
            return false;
        }
        pause_ = Pause{id, enabled, false};
        return true;
    }

    bool seek(mpv_handle *p, uint64_t id, int64_t ms) {
        if (id < kFirstSeek || id <= priorSeek_ || ms < 0 ||
                (state_.phase != PlaybackPhase::Ready && state_.phase != PlaybackPhase::Ended &&
                 state_.phase != PlaybackPhase::Buffering) || !mounted()) return false;
        priorSeek_ = id;
        if (state_.durationMs >= 0) ms = std::min(ms, state_.durationMs);
        if (seek_) {
            next_ = Request{id, ms}; // Coalesce only requests not yet submitted to libmpv.
            return true;
        }
        return submitSeek(p, {id, ms});
    }

    void consume(mpv_handle *p, const mpv_event &e) {
        if (e.event_id == MPV_EVENT_NONE || e.event_id == MPV_EVENT_LOG_MESSAGE) return;
        state_.sequence++;
        switch (e.event_id) {
        case MPV_EVENT_COMMAND_REPLY:
            if (state_.media && e.reply_userdata == state_.media) {
                if (e.error < 0 || !(accepted_ = mpvAcceptedPlaylistEntry(e))) {
                    failed(e.error < 0 ? e.error : MPV_ERROR_COMMAND);
                } else {
                    applyReady();
                }
            } else if (seek_ && e.reply_userdata == seek_->request.id) {
                if (e.error < 0) {
                    state_.rejectedSeek = seek_->request.id;
                    seek_.reset();
                    applyReady();
                    advanceSeek(p);
                } else {
                    seek_->ack = true;
                    finishSeek(p);
                }
            }
            break;
        case MPV_EVENT_SET_PROPERTY_REPLY:
            if (pause_ && e.reply_userdata == pause_->id) {
                if (e.error < 0) {
                    state_.rejectedPause = pause_->id;
                    pause_.reset();
                } else {
                    pause_->acknowledged = true;
                    finishPause();
                }
            }
            break;
        case MPV_EVENT_START_FILE: {
            const auto *start = static_cast<const mpv_event_start_file *>(e.data);
            entry_ = start ? start->playlist_entry_id : 0;
            loaded_ = restarted_ = false;
            break;
        }
        case MPV_EVENT_FILE_LOADED:
            loaded_ = entry_ != 0;
            break;
        case MPV_EVENT_SEEK:
            if (mounted() && seek_) {
                seek_->sawSeek = true;
                seek_->position = -1;
            }
            break;
        case MPV_EVENT_PLAYBACK_RESTART:
            restarted_ = loaded_;
            if (mounted() && seek_ && seek_->sawSeek) {
                seek_->restarted = true;
                finishSeek(p);
            } else {
                applyReady();
            }
            break;
        case MPV_EVENT_PROPERTY_CHANGE:
            takeProperty(p, e);
            break;
        case MPV_EVENT_END_FILE: {
            const auto *end = static_cast<const mpv_event_end_file *>(e.data);
            if (!end || !state_.media || accepted_ <= 0 || end->playlist_entry_id != accepted_) break;
            switch (end->reason) {
            case MPV_END_FILE_REASON_EOF:
                state_.phase = PlaybackPhase::Ended;
                break;
            case MPV_END_FILE_REASON_ERROR:
                failed(end->error);
                break;
            case MPV_END_FILE_REASON_REDIRECT:
                failed(MPV_ERROR_UNSUPPORTED); // The bounded fixture has no redirected playlist.
                break;
            default: // STOP/QUIT is not ordinary completion and must not announce EOF.
                state_.phase = PlaybackPhase::Idle;
                break;
            }
            loaded_ = restarted_ = false;
            seek_.reset();
            next_.reset();
            break;
        }
        case MPV_EVENT_QUEUE_OVERFLOW:
            failed(MPV_ERROR_EVENT_QUEUE_FULL);
            accepted_ = 0;
            break;
        default:
            break;
        }
    }

    const PlaybackState &state() const { return state_; }
    bool isSeeking() const { return seek_.has_value(); }
    int64_t endedPlaylistEntry() const {
        return state_.phase == PlaybackPhase::Ended && accepted_ == entry_ ? accepted_ : 0;
    }

    int64_t trackPlaylistEntry() const {
        return mounted() && (state_.phase == PlaybackPhase::Ready || state_.phase == PlaybackPhase::Buffering)
            ? accepted_ : 0;
    }

private:
    struct Request { uint64_t id; int64_t ms; };
    struct Pause { uint64_t id; bool enabled, acknowledged; };
    struct Seek {
        Request request;
        bool ack = false, sawSeek = false, restarted = false;
        int64_t position = -1;
    };

    static mpv_node text(const char *s) {
        mpv_node n{};
        n.format = MPV_FORMAT_STRING;
        n.u.string = const_cast<char *>(s);
        return n;
    }

    // mpv copies the command during async submission; these options outlive that call.
    struct LoadOptions {
        mpv_node values[2]{text("auto"), text("auto")};
        char *keys[2]{const_cast<char *>("aid"), const_cast<char *>("sid")};
        mpv_node_list list{2, values, keys};
        mpv_node node{};

        LoadOptions() {
            node.format = MPV_FORMAT_NODE_MAP;
            node.u.list = &list;
        }
        LoadOptions(const LoadOptions &) = delete;
    };

    static LoadOptions fileOptions() { return LoadOptions(); }

    static bool send(mpv_handle *p, uint64_t id, mpv_node *nodes, int length) {
        mpv_node_list list{length, nodes, nullptr};
        mpv_node node{};
        node.format = MPV_FORMAT_NODE_ARRAY;
        node.u.list = &list;
        return mpv_command_node_async(p, id, &node) >= 0;
    }

    static int64_t ms(double seconds) {
        if (!std::isfinite(seconds) || seconds < 0 || seconds > 1000000000000.0) return -1;
        return std::llround(seconds * 1000);
    }

    void expect(uint64_t media) {
        const auto sequence = state_.sequence + 1;
        state_ = {};
        state_.sequence = sequence;
        state_.media = media;
        state_.paused = actualPause_;
        state_.phase = PlaybackPhase::Buffering;
        accepted_ = entry_ = 0;
        pause_.reset();
        loaded_ = restarted_ = false;
        seek_.reset();
        next_.reset();
    }

    void finishPause() {
        if (pause_ && pause_->acknowledged && state_.paused == pause_->enabled) {
            state_.completedPause = pause_->id;
            pause_.reset();
        }
    }

    bool mounted() const { return loaded_ && accepted_ > 0 && entry_ == accepted_; }

    void applyReady() {
        if (mounted() && restarted_ && !seek_ && state_.phase == PlaybackPhase::Buffering)
            state_.phase = PlaybackPhase::Ready;
    }

    void failed(int code) {
        state_.phase = PlaybackPhase::Error;
        state_.error = code < 0 ? code : MPV_ERROR_GENERIC;
        pause_.reset();
        seek_.reset();
        next_.reset();
    }

    bool submitSeek(mpv_handle *p, Request r) {
        mpv_node arg{};
        arg.format = MPV_FORMAT_DOUBLE;
        arg.u.double_ = r.ms / 1000.0;
        mpv_node nodes[] = {text("seek"), arg, text("absolute+exact")};
        if (!send(p, r.id, nodes, 3)) {
            state_.rejectedSeek = r.id;
            return false;
        }
        seek_ = Seek{r};
        state_.phase = PlaybackPhase::Buffering;
        return true;
    }

    void advanceSeek(mpv_handle *p) {
        auto next = std::exchange(next_, {});
        if (next) submitSeek(p, *next);
    }

    void finishSeek(mpv_handle *p) {
        if (!seek_ || !seek_->ack || !seek_->sawSeek || !seek_->restarted || seek_->position < 0) return;
        state_.positionMs = seek_->position;
        if (!next_) state_.completedSeek = seek_->request.id;
        seek_.reset();
        advanceSeek(p);
        if (!seek_) applyReady();
    }

    void takeProperty(mpv_handle *p, const mpv_event &e) {
        const auto *prop = static_cast<const mpv_event_property *>(e.data);
        if (!prop || !prop->data) return;
        if (e.reply_userdata == kPause && prop->format == MPV_FORMAT_FLAG) {
            state_.paused = actualPause_ = *static_cast<const int *>(prop->data) != 0;
            finishPause();
        } else if (mounted() && e.reply_userdata == kCache && prop->format == MPV_FORMAT_FLAG) {
            state_.pausedForCache = *static_cast<const int *>(prop->data) != 0;
        } else if (mounted() && prop->format == MPV_FORMAT_DOUBLE) {
            const int64_t sample = ms(*static_cast<const double *>(prop->data));
            if (e.reply_userdata == kDuration) state_.durationMs = sample;
            if (e.reply_userdata == kPosition && sample >= 0) {
                if (!seek_) {
                    state_.positionMs = sample;
                } else if (seek_->sawSeek && std::llabs(sample - seek_->request.ms) <= 160) {
                    seek_->position = sample;
                    finishSeek(p);
                }
            }
        }
    }

    PlaybackState state_;
    int64_t entry_ = 0, accepted_ = 0;
    bool loaded_ = false, restarted_ = false, actualPause_ = true;
    uint64_t priorSeek_ = 0, priorPause_ = 0;
    std::optional<Pause> pause_;
    std::optional<Seek> seek_;
    std::optional<Request> next_;
};

} // namespace fingmi593
