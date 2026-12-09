#pragma once
#include <condition_variable>
#include <memory>
#include <mutex>
#include <utility>

namespace fingmi593 {

class WindowRetirement {
public:
    void arrive() {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            retired_ = true;
        }
        ready_.notify_all();
    }

    void wait() {
        std::unique_lock<std::mutex> lock(mutex_);
        ready_.wait(lock, [this] { return retired_; });
    }

private:
    std::mutex mutex_;
    std::condition_variable ready_;
    bool retired_ = false;
};

// The rendering actor destroys its EGL drawable before resetting the bound
// Window. A pending never-bound Window also owns its own independent fence.
template<class Ref>
class TrackedWindow {
public:
    TrackedWindow() = default;
    explicit TrackedWindow(Ref ref, std::shared_ptr<WindowRetirement> retirement = {})
        : ref_(std::move(ref)), retirement_(std::move(retirement)) {}
    TrackedWindow(TrackedWindow &&other) noexcept
        : ref_(std::move(other.ref_)), retirement_(std::move(other.retirement_)) {}
    TrackedWindow &operator=(TrackedWindow &&other) noexcept {
        if (this != &other) {
            reset();
            ref_ = std::move(other.ref_);
            retirement_ = std::move(other.retirement_);
        }
        return *this;
    }
    ~TrackedWindow() { reset(); }

    explicit operator bool() const { return static_cast<bool>(ref_); }
    auto get() const { return ref_.get(); }

    void reset() {
        ref_.reset(); // Release the held native reference BEFORE allowing OS destruction.
        if (auto completion = std::exchange(retirement_, {})) completion->arrive();
    }

private:
    Ref ref_;
    std::shared_ptr<WindowRetirement> retirement_;
};

} // namespace fingmi593
