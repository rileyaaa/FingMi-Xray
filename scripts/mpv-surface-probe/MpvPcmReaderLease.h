#pragma once
#include "fingmi593_pcm_tap.h"
#include <array>
#include <atomic>
#include <climits>
#include <memory>
#include <mutex>
#include <optional>
#include <utility>

namespace fingmi593 {
using OwnedPcmTap = std::unique_ptr<mpv_fingmi593_pcm_tap, decltype(&mpv_fingmi593_pcm_release)>;
struct PcmScope { uint64_t media, seek; int64_t entry, track; };

class PcmReaderGate {
public:
    explicit PcmReaderGate(OwnedPcmTap tap) : tap_(std::move(tap)) {}
    ~PcmReaderGate() { mpv_fingmi593_pcm_enable(tap_.get(), 0); }
    struct Binding { uint32_t serial, epoch; };

    std::optional<Binding> activate() {
        // Control only; never used by the audio producer. No JNI or blocking
        // reader copy is executed while this short lock is held.
        std::lock_guard<std::mutex> lock(control_);
        stopLocked();
        if (closed_ || issued_ == UINT32_MAX) return {};
        const auto epoch = mpv_fingmi593_pcm_enable(tap_.get(), 1);
        if (!epoch) return {};
        activeEpoch_.store(epoch, std::memory_order_release);
        active_.store(++issued_, std::memory_order_release);
        return Binding{issued_, epoch};
    }
    void invalidate() {
        std::lock_guard<std::mutex> lock(control_);
        stopLocked();
    }
    void shutdown() {
        std::lock_guard<std::mutex> lock(control_);
        closed_ = true;
        stopLocked();
    }
    void close(Binding b) {
        std::lock_guard<std::mutex> lock(control_);
        if (active_.load(std::memory_order_relaxed) == b.serial) stopLocked();
    }
    bool current(Binding b) const {
        return b.serial && active_.load(std::memory_order_acquire) == b.serial &&
               mpv_fingmi593_pcm_epoch(tap_.get()) == b.epoch;
    }
    int tailState() const {
        if (active_.load(std::memory_order_acquire) == 0) return 0;
        return mpv_fingmi593_pcm_eof_state(tap_.get(), activeEpoch_.load(std::memory_order_acquire));
    }
    bool authorizeDrain() {
        std::lock_guard<std::mutex> lock(control_);
        const auto serial = active_.load(std::memory_order_relaxed);
        if (!serial || tailState() < 2) return false;
        authorized_.store(serial, std::memory_order_release);
        return true;
    }
    bool beginDrain(Binding b) {
        std::lock_guard<std::mutex> lock(control_);
        if (authorized_.load(std::memory_order_acquire) != b.serial || !current(b)) return false;
        draining_.store(b.serial, std::memory_order_release);
        return true;
    }
    bool tailCurrent(Binding b) const {
        return authorized_.load(std::memory_order_acquire) == b.serial && current(b) &&
               mpv_fingmi593_pcm_eof_state(tap_.get(), b.epoch) >= 2 && current(b);
    }
    bool drained(Binding b) const {
        return draining_.load(std::memory_order_acquire) == b.serial && current(b) &&
               mpv_fingmi593_pcm_eof_state(tap_.get(), b.epoch) == 3 && current(b);
    }
    bool read(Binding b, PcmScope scope, mpv_fingmi593_pcm_packet &packet) {
        // All generations share a single reader claim, including two
        // independently scheduled Java threads during the lease hand-off.
        if (!current(b) || reader_.test_and_set(std::memory_order_acq_rel)) return false;
        const auto eof = mpv_fingmi593_pcm_eof_state(tap_.get(), b.epoch);
        const bool canRead = !eof || (eof >= 2 && draining_.load(std::memory_order_acquire) == b.serial);
        const bool got = canRead && current(b) && mpv_fingmi593_pcm_read(tap_.get(), b.epoch, &packet);
        reader_.clear(std::memory_order_release);
        return got && current(b) && packet.epoch == b.epoch &&
            packet.playlist_entry == scope.entry && packet.audio_track == scope.track &&
            packet.bytes > 0 && packet.bytes <= FINGMI593_PCM_BYTES;
    }
private:
    void stopLocked() {
        if (active_.exchange(0, std::memory_order_acq_rel))
            mpv_fingmi593_pcm_enable(tap_.get(), 0);
        authorized_.store(0, std::memory_order_release);
        draining_.store(0, std::memory_order_release);
        activeEpoch_.store(0, std::memory_order_release);
    }
    const OwnedPcmTap tap_;
    std::mutex control_;
    std::atomic<uint32_t> active_{0}, activeEpoch_{0}, authorized_{0}, draining_{0};
    std::atomic_flag reader_ = ATOMIC_FLAG_INIT;
    uint32_t issued_ = 0;
    bool closed_ = false;
};

struct PcmReaderLease {
    const std::shared_ptr<PcmReaderGate> gate;
    const PcmReaderGate::Binding binding;
    const PcmScope scope;
    bool current() const { return gate->current(binding); }
    bool beginDrain() const { return gate->beginDrain(binding); }
    bool drained() const { return gate->drained(binding); }
    bool tailCurrent() const { return gate->tailCurrent(binding); }
    void close() const { gate->close(binding); }
    bool read(mpv_fingmi593_pcm_packet &packet) const { return gate->read(binding, scope, packet); }
};

class PcmReaderTable {
public:
    uint64_t open(const std::shared_ptr<PcmReaderGate> &gate, PcmScope scope) {
        if (!gate || !scope.media || scope.entry <= 0 || scope.track <= 0 || scope.track > INT32_MAX)
            return 0;
        auto binding = gate->activate();
        if (!binding) return 0;
        try {
            auto lease = std::make_shared<PcmReaderLease>(PcmReaderLease{gate, *binding, scope});
            std::lock_guard<std::mutex> lock(mutex_);
            for (auto &slot : slots_) {
                if (slot.lease && !slot.lease->current()) slot = {};
                if (!slot.lease && next_ < INT64_MAX) {
                    slot = {++next_, std::move(lease)};
                    return next_;
                }
            }
        } catch (...) {
            gate->close(*binding);
            return 0;
        }
        gate->close(*binding);
        return 0;
    }
    std::shared_ptr<const PcmReaderLease> find(uint64_t number, bool *contended = nullptr) {
        if (!number) return {};
        std::unique_lock<std::mutex> lock(mutex_, std::try_to_lock);
        if (!lock.owns_lock()) {
            if (contended) *contended = true;
            return {};
        }
        for (const auto &slot : slots_)
            if (slot.number == number) return slot.lease;
        return {};
    }
    // Completion proof on the independent callback looper only. No audio
    // producer, PCM copy, or Player code runs while this table lock is held.
    std::shared_ptr<const PcmReaderLease> findForTailPublication(uint64_t number) {
        std::lock_guard<std::mutex> lock(mutex_);
        for (const auto &slot : slots_)
            if (number && slot.number == number) return slot.lease;
        return {};
    }
    void close(uint64_t number) {
        if (!number) return;
        std::shared_ptr<PcmReaderLease> retired;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            for (auto &slot : slots_) {
                if (slot.number != number) continue;
                retired = std::move(slot.lease);
                slot = {};
                break;
            }
        }
        // Never nest the table lock with the lease control lock.
        if (retired) retired->close();
    }
private:
    struct Slot { uint64_t number = 0; std::shared_ptr<PcmReaderLease> lease; };
    std::array<Slot,16> slots_{};
    std::mutex mutex_;
    uint64_t next_ = 0;
};

PcmReaderTable &pcmReaderTable();
} // namespace fingmi593
