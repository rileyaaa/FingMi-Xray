#pragma once
#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <optional>
#include <string>
#include <utility>

namespace fingmi593 {

enum class SurfaceState : uint8_t { Detached, Pending, Bound, Error, Closed };
struct SurfaceStatus { uint64_t generation; SurfaceState state; };

template<class Window>
class SurfaceMailbox {
public:
    struct Update { uint64_t generation; Window window; };
    struct Load { uint64_t generation; std::string path; };
    struct Work {
        std::optional<Update> update;
        std::optional<Load> file;
        bool stopped = false;
    };

    bool replace(Window window, uint64_t generation) {
        std::optional<Update> retired;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            if (closed_ || !generation || generation <= status_.generation) return false;
            retired.swap(update_);
            update_.emplace(Update{generation, std::move(window)});
            status_ = {generation, SurfaceState::Pending};
        }
        // Destroy a displaced native-window reference outside the state lock.
        changed_.notify_one();
        return true;
    }

    bool load(std::string path, uint64_t generation) {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            if (closed_ || !generation || generation <= media_) return false;
            media_ = generation;
            file_ = Load{generation, std::move(path)};
        }
        changed_.notify_one();
        return true;
    }

    void wake() {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            if (closed_) return;
            awake_ = true;
        }
        changed_.notify_one();
    }

    Work wait() {
        std::unique_lock<std::mutex> lock(mutex_);
        changed_.wait(lock, [&] { return closed_ || awake_ || update_ || file_; });
        Work work;
        work.stopped = closed_;
        if (!closed_) {
            work.update.swap(update_);
            work.file.swap(file_);
            awake_ = false;
        }
        return work;
    }

    void close() {
        std::optional<Update> retired;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            if (closed_) return;
            closed_ = true;
            retired.swap(update_);
            file_.reset();
            status_.state = SurfaceState::Closed;
        }
        changed_.notify_one();
    }

    bool isCurrent(uint64_t generation) const {
        std::lock_guard<std::mutex> lock(mutex_);
        return !closed_ && status_.generation == generation;
    }

    bool currentMedia(uint64_t media) const {
        std::lock_guard<std::mutex> lock(mutex_);
        return !closed_ && media != 0 && media_ == media;
    }

    bool currentPresentation(uint64_t surface, uint64_t media) const {
        std::lock_guard<std::mutex> lock(mutex_);
        return !closed_ && status_.generation == surface && status_.state == SurfaceState::Bound &&
            media != 0 && media_ == media;
    }

    bool publish(uint64_t generation, SurfaceState state) {
        std::lock_guard<std::mutex> lock(mutex_);
        if (closed_ || status_.generation != generation) return false;
        status_.state = state;
        return true;
    }

    SurfaceStatus status() const {
        std::lock_guard<std::mutex> lock(mutex_);
        return status_;
    }

private:
    mutable std::mutex mutex_;
    std::condition_variable changed_;
    bool closed_ = false;
    uint64_t media_ = 0;
    bool awake_ = false;
    SurfaceStatus status_{0, SurfaceState::Detached};
    std::optional<Update> update_;
    std::optional<Load> file_;
};

} // namespace fingmi593
