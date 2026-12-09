#pragma once
#include "MpvPcmReaderLease.h"
#include "MpvTrackCatalog.h"

namespace fingmi593 {

// Owned by a single worker's control lock. Ties short Java acquisitions to
// applied, observable native state, not request submission or UI optimism.
class PcmEligibility {
public:
    struct Candidate {
        std::shared_ptr<PcmReaderGate> gate;
        PcmScope scope;
        uint64_t version;
    };

    void install(std::shared_ptr<PcmReaderGate> gate) {
        if (closed_) { if (gate) gate->shutdown(); }
        else gate_ = std::move(gate);
    }
    void mediaRequest(uint64_t next) {
        requestedMedia_ = next;
        seeking_ = pausing_ = selecting_ = 0;
        reset();
    }
    void pauseRequest(uint64_t id) { pausing_ = id; reset(); }
    void seekRequest(uint64_t id) { seeking_ = id; reset(); }
    void pauseRejected(uint64_t id) { if (pausing_ == id) pausing_ = 0; }
    void seekRejected(uint64_t id) { if (seeking_ == id) seeking_ = 0; }
    void audioRequest(uint64_t id, int track) {
        selecting_ = id;
        wanted_ = track;
        replied_ = rejected_ = false;
        reset();
    }
    void audioReply(uint64_t id, bool ok) {
        if (selecting_ && selecting_ == id) {
            replied_ = true;
            rejected_ = !ok;
        }
    }

    // 1: native teardown may hide tracks before the receipt; 2: matching natural end accepted.
    int publish(const PlaybackClock &clock, const FixtureTracks &tracks) {
        if (closed_) return 0;
        const auto &state = clock.state();
        if (state.media != requestedMedia_) return 0;
        const int tail = scope_ && gate_ ? gate_->tailState() : 0;
        if (tail != 0 && !seeking_ && !pausing_ && !selecting_) {
            if (state.phase == PlaybackPhase::Ended) {
                if (tail >= 2 && clock.endedPlaylistEntry() == scope_->entry &&
                        state.completedSeek == scope_->seek && gate_->authorizeDrain())
                    return 2;
                reset();
                return 0;
            }
            if (state.phase != PlaybackPhase::Idle && state.phase != PlaybackPhase::Error) return 1;
        }
        if (seeking_ && (state.completedSeek == seeking_ || state.rejectedSeek == seeking_))
            seeking_ = 0;
        if (pausing_ && (state.completedPause == pausing_ || state.rejectedPause == pausing_))
            pausing_ = 0;
        int activeTrack = 0;
        if (tracks.media == state.media)
            for (const auto &entry : tracks.entries)
                if (entry.type == FixtureTrackType::Audio && entry.selected())
                    activeTrack = activeTrack ? -1 : entry.id;
        if (selecting_ && replied_ && (rejected_ || activeTrack == wanted_))
            selecting_ = 0;
        std::optional<PcmScope> next;
        if (gate_ && state.phase == PlaybackPhase::Ready && !state.paused && !state.pausedForCache &&
                !seeking_ && !pausing_ && !selecting_ && clock.trackPlaylistEntry() > 0 && activeTrack > 0)
            next = PcmScope{state.media, state.completedSeek, clock.trackPlaylistEntry(), activeTrack};
        if (!scope_ && !next) return 0;
        if (scope_ && next && scope_->media == next->media && scope_->entry == next->entry &&
                scope_->seek == next->seek && scope_->track == next->track) return 0;
        reset();
        scope_ = next;
        return 0;
    }

    std::optional<Candidate> candidate(uint64_t media) const {
        if (closed_ || !scope_ || !gate_ || scope_->media != media || gate_->tailState() != 0) return {};
        return Candidate{gate_, *scope_, version_};
    }
    bool matches(const Candidate &candidate) const {
        return !closed_ && scope_ && version_ == candidate.version && candidate.gate == gate_ && gate_->tailState() == 0;
    }
    void shutdown() {
        if (closed_) return;
        closed_ = true;
        scope_.reset();
        if (gate_) gate_->shutdown();
    }
private:
    void reset() {
        scope_.reset();
        ++version_;
        if (gate_) gate_->invalidate();
    }
    std::shared_ptr<PcmReaderGate> gate_;
    std::optional<PcmScope> scope_;
    uint64_t requestedMedia_ = 0, version_ = 0;
    uint64_t seeking_ = 0, pausing_ = 0, selecting_ = 0;
    int wanted_ = 0;
    bool replied_ = false, rejected_ = false, closed_ = false;
};

} // namespace fingmi593
