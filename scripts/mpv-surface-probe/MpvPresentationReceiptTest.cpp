#include "MpvPresentationReceipt.h"
#include <cassert>
#include <iostream>

static void reply(fingmi593::PresentationReceipt &gate, uint64_t command, int64_t entry,
                  int error = 0) {
    char field[] = "playlist_entry_id";
    char *keys[] = {field};
    mpv_node value{};
    value.format = MPV_FORMAT_INT64;
    value.u.int64 = entry;
    mpv_node_list list{1, &value, keys};
    mpv_event_command result{};
    result.result.format = MPV_FORMAT_NODE_MAP;
    result.result.u.list = &list;
    gate.consume({MPV_EVENT_COMMAND_REPLY, error, command, &result});
}

static void start(fingmi593::PresentationReceipt &gate, int64_t id) {
    mpv_event_start_file file{id};
    gate.consume({MPV_EVENT_START_FILE, 0, 0, &file});
}

static void end(fingmi593::PresentationReceipt &gate, int64_t id) {
    mpv_event_end_file file{};
    file.playlist_entry_id = id;
    gate.consume({MPV_EVENT_END_FILE, 0, 0, &file});
}

int main() {
    fingmi593::PresentationReceipt gate;
    const mpv_event loaded{MPV_EVENT_FILE_LOADED, 0, 0, nullptr};
    gate.expect(9);
    reply(gate, 8, 100);
    start(gate, 100);
    gate.consume(loaded);
    assert(gate.swapped(10, true) == 0);
    reply(gate, 9, 101);
    assert(gate.swapped(10, true) == 0);
    start(gate, 101);
    assert(gate.swapped(10, true) == 0);
    gate.consume(loaded);
    assert(gate.swapped(10, false) == 0);
    assert(gate.swapped(10, true) == 9);
    assert(gate.swapped(10, true) == 0);
    end(gate, 100); // Late close of the replaced media cannot consume the current frame.
    assert(gate.swapped(11, false) == 9);
    gate.invalidateDrawableFrame();
    assert(gate.swapped(12, false) == 0);
    assert(gate.swapped(12, true) == 9);
    end(gate, 101);
    assert(gate.swapped(13, false) == 0);
    gate.expect(15);
    reply(gate, 15, 102, MPV_ERROR_COMMAND);
    start(gate, 102);
    gate.consume(loaded);
    assert(gate.swapped(13, true) == 0);
    gate.consume({MPV_EVENT_QUEUE_OVERFLOW, 0, 0, nullptr});
    reply(gate, 15, 102);
    start(gate, 102);
    gate.consume(loaded);
    assert(gate.swapped(13, true) == 0);
    gate.expect(16);
    // mpv can publish load events before the asynchronous command receipt.
    start(gate, 103);
    gate.consume(loaded);
    assert(gate.swapped(13, true) == 0);
    reply(gate, 16, 103);
    assert(gate.swapped(13, true) == 16);
    std::cout << "PASS: matched libmpv product events, after-swap, errors, stale media and overflows\n";
}
