#include "MpvWindowRetirement.h"
#include "SurfaceMailbox.h"
#include <atomic>
#include <cassert>
#include <chrono>
#include <functional>
#include <future>
#include <iostream>
#include <memory>
#include <thread>

using namespace std::chrono_literals;
struct Ref {
    std::function<void()> nativeRelease;
    ~Ref() { nativeRelease(); }
};
using Window = fingmi593::TrackedWindow<std::unique_ptr<Ref>>;
using Fence = fingmi593::WindowRetirement;
using Mailbox = fingmi593::SurfaceMailbox<Window>;

static void testHeldAndCancelled() {
    auto held = std::make_shared<Fence>();
    auto cancelled = std::make_shared<Fence>();
    auto closed = std::make_shared<Fence>();
    Mailbox mailbox;
    std::atomic<int> released{0};
    auto physical = [&] {
        // A native ref decrement may re-enter status; do not dispose under the mailbox mutex.
        (void)mailbox.status();
        released++;
    };
    assert(mailbox.replace(Window(std::unique_ptr<Ref>(new Ref{physical}), held), 1));
    auto use = mailbox.wait();
    assert(use.update && use.update->generation == 1);
    assert(released == 0);
    auto waiting = std::async(std::launch::async, [held] { held->wait(); });
    assert(waiting.wait_for(20ms) == std::future_status::timeout);
    assert(mailbox.replace(Window(std::unique_ptr<Ref>(new Ref{physical}), cancelled), 2));
    auto cancelledWait = std::async(std::launch::async, [cancelled] { cancelled->wait(); });
    assert(cancelledWait.wait_for(20ms) == std::future_status::timeout);
    assert(mailbox.replace(Window(std::unique_ptr<Ref>(new Ref{physical}), closed), 3));
    assert(cancelledWait.wait_for(1s) == std::future_status::ready);
    assert(released == 1);
    mailbox.close(); // The queued (never bound) ref retires; the worker-held one does not.
    auto closedWait = std::async(std::launch::async, [closed] { closed->wait(); });
    assert(closedWait.wait_for(1s) == std::future_status::ready);
    assert(waiting.wait_for(20ms) == std::future_status::timeout);
    assert(released == 2);
    use.update->window.reset();
    assert(waiting.wait_for(1s) == std::future_status::ready);
    assert(released == 3);
    assert(mailbox.wait().stopped);
}

int main() {
    testHeldAndCancelled();
    std::cout << "PASS: per-window retirement after actual ref release; replacement, cancellation, close and lock reentry\n";
}
