#include "MpvOwnedEventReceipt.h"

#include <cassert>
#include <iostream>

using fm593_stream::EventReceipt;

static void reply(EventReceipt &receipt, uint64_t request, int64_t entry, int error = 0) {
    char key[] = "playlist_entry_id";
    char *keys[] = {key};
    mpv_node node{};
    node.format = MPV_FORMAT_INT64;
    node.u.int64 = entry;
    mpv_node_list list{1, &node, keys};
    mpv_event_command data{};
    data.result.format = MPV_FORMAT_NODE_MAP;
    data.result.u.list = &list;
    receipt.consume({MPV_EVENT_COMMAND_REPLY, error, request, &data});
}
static void start(EventReceipt &receipt, int64_t entry) {
    mpv_event_start_file data{entry};
    receipt.consume({MPV_EVENT_START_FILE, 0, 0, &data});
}
static void loaded(EventReceipt &receipt) { receipt.consume({MPV_EVENT_FILE_LOADED, 0, 0, nullptr}); }
static void end(EventReceipt &receipt, int64_t entry) {
    mpv_event_end_file data{};
    data.playlist_entry_id = entry;
    receipt.consume({MPV_EVENT_END_FILE, 0, 0, &data});
}

int main() {
    EventReceipt g;
    g.submitted(10);
    reply(g, 10, 101);
    loaded(g);
    assert(!g.ready(10)); // standalone FILE_LOADED, even after command ack
    start(g, 99);
    loaded(g);
    assert(!g.ready(10)); // different entry
    start(g, 101);
    assert(!g.ready(10)); // command + start without actual load
    loaded(g);
    assert(g.ready(10) == 101 && !g.ready(9));
    end(g, 99);
    assert(g.ready(10) == 101); // late unrelated EOF
    start(g, 101);
    loaded(g);
    assert(!g.ready(10)); // same playlist ID replay isn't another valid grant

    g.submitted(11);
    start(g, 102);
    loaded(g);
    assert(!g.ready(11)); // events can come before their command reply
    reply(g, 10, 101);
    assert(!g.ready(11));
    reply(g, 11, 102);
    assert(g.ready(11) == 102);
    end(g, 102);
    assert(!g.ready(11));
    loaded(g);
    assert(!g.ready(11));

    g.submitted(12);
    reply(g, 12, 103, MPV_ERROR_COMMAND);
    start(g, 103);
    loaded(g);
    assert(!g.ready(12));
    g.submitted(13);
    g.consume({MPV_EVENT_COMMAND_REPLY, 0, 13, nullptr});
    start(g, 104);
    loaded(g);
    assert(!g.ready(13));

    g.submitted(14);
    start(g, 105);
    end(g, 105);
    reply(g, 14, 105);
    loaded(g);
    assert(!g.ready(14)); // late command receipt after actual end

    g.submitted(15);
    reply(g, 15, 106);
    g.retired(); // stop before native queue delivers START/LOADED
    start(g, 106);
    loaded(g);
    assert(!g.ready(15));

    g.submitted(16);
    reply(g, 16, 107);
    start(g, 107);
    loaded(g);
    assert(g.ready(16) == 107);
    g.consume({MPV_EVENT_QUEUE_OVERFLOW, 0, 0, nullptr});
    assert(!g.usable() && !g.ready(16));
    g.submitted(17);
    reply(g, 17, 108);
    start(g, 108);
    loaded(g);
    assert(!g.ready(17));
    std::cout << "PASS exact event receipt ordering with replay, unrelated entry, early end, retirement, missing payload and overflow\n";
}
