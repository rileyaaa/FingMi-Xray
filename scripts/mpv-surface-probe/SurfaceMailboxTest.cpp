#include "SurfaceMailbox.h"
#include <atomic>
#include <cassert>
#include <chrono>
#include <functional>
#include <future>
#include <iostream>
#include <memory>
#include <thread>
using fingmi593::SurfaceState;
using namespace std::chrono_literals;
struct Ref {
    int token;
    std::function<void()> release;
    ~Ref() { release(); }
};
using Window = std::unique_ptr<Ref>;
using Mailbox = fingmi593::SurfaceMailbox<Window>;
Window ref(int token, std::function<void()> on_release) {
    return Window(new Ref{token, std::move(on_release)});
}

static void latest_replace_and_reentrant_release() {
    Mailbox mailbox;
    int retired = 0;
    auto observe = [&] {
        // This would deadlock if a window destructor ran under the mailbox lock.
        (void) mailbox.status();
        retired++;
    };
    assert(mailbox.replace(ref(101, observe), 1));
    assert(mailbox.replace(ref(102, observe), 2));
    assert(retired == 1);
    assert(!mailbox.replace(ref(103, observe), 1));
    assert(retired == 2);
    auto work = mailbox.wait();
    assert(work.update && work.update->window->token == 102);
    assert(!mailbox.publish(1, SurfaceState::Bound));
    assert(mailbox.publish(2, SurfaceState::Bound));
    assert(mailbox.status().generation == 2);
    assert(mailbox.status().state == SurfaceState::Bound);
    assert(mailbox.replace(nullptr, 3));
    assert(!mailbox.isCurrent(2));
    assert(!mailbox.publish(2, SurfaceState::Bound));
    auto detach = mailbox.wait();
    assert(detach.update && !detach.update->window);
    work.update.reset();
    assert(retired == 3);
    assert(mailbox.publish(3, SurfaceState::Detached));
}

static void in_flight_old_owner_and_close() {
    Mailbox mailbox;
    std::atomic<int> released{0};
    auto retire = [&] { (void)mailbox.status(); released++; };
    std::promise<void> started;
    std::promise<void> superseded;
    std::promise<void> accepted;
    std::promise<void> shutdown;
    auto startedResult = started.get_future();
    auto supersededResult = superseded.get_future();
    auto acceptedResult = accepted.get_future();
    auto shutdownResult = shutdown.get_future();
    assert(mailbox.replace(ref(201, retire), 1));
    std::thread actor([&] {
        auto held = mailbox.wait();
        assert(held.update && mailbox.isCurrent(1));
        started.set_value();
        assert(supersededResult.wait_for(2s) == std::future_status::ready);
        assert(!mailbox.isCurrent(1));
        assert(!mailbox.publish(1, SurfaceState::Bound));
        assert(released == 0);
        held.update.reset();
        assert(released == 1);
        auto latest = mailbox.wait();
        assert(latest.update && latest.update->generation == 2 && latest.update->window->token == 202);
        accepted.set_value();
        assert(shutdownResult.wait_for(2s) == std::future_status::ready);
        assert(!mailbox.publish(2, SurfaceState::Bound));
        assert(!mailbox.isCurrent(2));
        assert(mailbox.wait().stopped);
    });
    assert(startedResult.wait_for(2s) == std::future_status::ready);
    assert(mailbox.replace(ref(202, retire), 2));
    assert(mailbox.status().state == SurfaceState::Pending);
    superseded.set_value();
    assert(acceptedResult.wait_for(2s) == std::future_status::ready);
    mailbox.close();
    mailbox.wake(); // Model a callback arriving after shutdown was requested.
    assert(mailbox.status().state == SurfaceState::Closed);
    assert(!mailbox.load("/test/stale.mkv", 1));
    shutdown.set_value();
    actor.join();
    assert(released == 2);
}

static void callbacks_only_wake() {
    Mailbox mailbox;
    assert(mailbox.load("/fixtures/old.mkv", 1));
    assert(mailbox.load("/fixtures/current.mkv", 2));
    auto work = mailbox.wait();
    assert(work.file && work.file->path == "/fixtures/current.mkv" && work.file->generation == 2);
    assert(!work.update && !work.stopped);
    mailbox.wake();
    work = mailbox.wait();
    assert(!work.update && !work.file && !work.stopped);
    assert(mailbox.replace(nullptr, 4));
    mailbox.close();
    mailbox.close();
    work = mailbox.wait();
    assert(work.stopped && !work.update && !work.file);
}
int main() {
    latest_replace_and_reentrant_release();
    in_flight_old_owner_and_close();
    callbacks_only_wake();
    std::cout << "PASS: latest generation, reentrant retirement, in-flight replacement, detach, close, late wake\n";
}
