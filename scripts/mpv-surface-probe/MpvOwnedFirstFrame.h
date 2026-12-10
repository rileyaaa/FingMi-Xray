#pragma once

#include "fingmi593_owned_frame.h"

namespace fingmi593 {

struct OwnedDrawable {
    uint64_t request;
    int64_t entry;
    uint64_t surface;
};

// Called after a successful actual swap. New loads must earn an original
// image. A rebind can present the previous image only for its same entry.
class OwnedFirstFrame {
    uint64_t request_ = 0;
    int64_t entry_ = 0;
    uint64_t last_frame_ = 0;
    uint64_t announced_surface_ = 0;

public:
    bool swapped(OwnedDrawable bound, const mpv_fingmi593_owned_frame &image) noexcept {
        if (!bound.request || !bound.surface || bound.entry <= 0 ||
                bound.request < request_ || image.entry != bound.entry ||
                !image.frame || !(image.flags & FM593_FRAME_RENDERED)) return false;
        if (bound.request > request_) {
            request_ = bound.request;
            entry_ = bound.entry;
            last_frame_ = announced_surface_ = 0;
        }
        if (entry_ != bound.entry || bound.surface < announced_surface_) return false;
        if (image.flags & FM593_FRAME_NEW) {
            if (image.frame <= last_frame_) return false;
            last_frame_ = image.frame;
        } else if (!last_frame_ || image.frame != last_frame_) {
            return false;
        }
        if (bound.surface == announced_surface_) return false;
        announced_surface_ = bound.surface;
        return true;
    }
};
} // namespace fingmi593
