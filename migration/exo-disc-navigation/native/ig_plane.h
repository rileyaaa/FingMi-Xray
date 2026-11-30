// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <libbluray/overlay.h>
#include <algorithm>
#include <cstdint>
#include <cstddef>
#include <deque>
#include <stdexcept>
#include <utility>
#include <vector>

namespace fingmi {
// Only the interactive graphics plane. PG stays on the normal subtitle path.
// The owner serializes all calls with its libbluray VM operations.
class IgPlane {
public:
    struct Frame {
        int64_t pts;
        std::vector<int32_t> data; // x,y,w,h, followed by straight alpha/Y/Cr/Cb
    };
    static constexpr int64_t kPtsMask = (INT64_C(1) << 33) - 1;
    static constexpr std::size_t kMaxPixels = 1920 * 1080;
    bool failed() const { return failed_; }
    void event(const BD_OVERLAY* ov) noexcept {
        if (failed_ || !ov || ov->plane != BD_OVERLAY_IG) return;
        try {
            switch (ov->cmd) {
                case BD_OVERLAY_INIT:
                    if (!ov->w || !ov->h || std::size_t(ov->w) * ov->h > kMaxPixels)
                        throw std::runtime_error("IG plane size");
                    x_ = ov->x; y_ = ov->y; w_ = ov->w; h_ = ov->h;
                    work_.assign(std::size_t(w_) * h_, 0);
                    // INIT and CLOSE are immediate, unlike DRAW/WIPE/CLEAR.
                    pending_.clear(); publish(-1, false); break;
                case BD_OVERLAY_CLOSE:
                    work_.clear(); w_ = h_ = 0;
                    pending_.clear(); publish(-1, false); break;
                case BD_OVERLAY_CLEAR:
                case BD_OVERLAY_HIDE:
                    std::fill(work_.begin(), work_.end(), 0); break;
                case BD_OVERLAY_WIPE:
                    region(*ov, false); break;
                case BD_OVERLAY_DRAW:
                    region(*ov, true); break;
                case BD_OVERLAY_FLUSH:
                    publish(ov->pts, true); break;
                default: throw std::runtime_error("unknown IG command");
            }
        } catch (...) {
            // The C callback must never unwind through libbluray. Do not hide
            // corrupt/over-budget frames and pretend navigation is usable.
            failed_ = true; pending_.clear(); work_.clear();
        }
    }
    const Frame* ready(int64_t pts) const {
        if (failed_ || pending_.empty()) return nullptr;
        const auto& f = pending_.front();
        if (f.pts < 0) return &f;
        if (pts < 0 || pts > kPtsMask) return nullptr;
        // Compare timestamps on the MPEG 33-bit grid, not playlist time.
        const uint64_t distance = (uint64_t(pts) - uint64_t(f.pts)) & uint64_t(kPtsMask);
        return distance < (UINT64_C(1) << 32) ? &f : nullptr;
    }
    void consume() { pending_.pop_front(); }
    // Called before checked seek, not after new-position callbacks have run.
    void discardPending() { pending_.clear(); }
private:
    int x_=0, y_=0, w_=0, h_=0;
    bool failed_=false;
    std::vector<int32_t> work_;
    std::deque<Frame> pending_;
    void publish(int64_t pts, bool pixels) {
        if (pts < -1 || pts > kPtsMask) throw std::runtime_error("IG timestamp");
        // A complete immediate snapshot supersedes older queued snapshots.
        // Otherwise keep timed snapshots in source-clock order, including wrap.
        if (pts == -1) pending_.clear();
        else if (!pending_.empty() && pending_.back().pts >= 0) {
            const auto previous = pending_.back().pts;
            if (previous == pts) pending_.pop_back();
            else if (((uint64_t(pts)-uint64_t(previous)) & uint64_t(kPtsMask)) >= (UINT64_C(1)<<32))
                throw std::runtime_error("IG timestamp order");
        }
        if (pending_.size() >= 4) throw std::runtime_error("IG queue budget");
        Frame f{pts, {pixels ? x_ : 0, pixels ? y_ : 0,
                      pixels ? w_ : 0, pixels ? h_ : 0}};
        if (pixels) f.data.insert(f.data.end(), work_.begin(), work_.end());
        pending_.push_back(std::move(f));
    }
    void region(const BD_OVERLAY& ov, bool draw) {
        if (!w_ || !h_ || !ov.w || !ov.h ||
            int(ov.x) + ov.w > w_ || int(ov.y) + ov.h > h_)
            throw std::runtime_error("IG region outside plane");
        const std::size_t total = std::size_t(ov.w) * ov.h;
        if (!draw) {
            for (std::size_t row=0; row<ov.h; ++row)
                std::fill_n(work_.begin() + (ov.y+row)*w_+ov.x, ov.w, 0);
            return;
        }
        if (!ov.img || !ov.palette) throw std::runtime_error("IG bitmap absent");
        // The public ABI supplies no array length. libbluray owns the decoded
        // RLE array and validates the total. Runs may cross scanlines; never
        // retain the library's pointers. One zero-length EOL per scanline
        // is legal; repeated/mid-line zero runs fail rather than loop.
        std::size_t pos=0, runIndex=0, lastEol=0;
        while (pos<total) {
            const auto& run=ov.img[runIndex++];
            if (!run.len) {
                if (pos==lastEol || pos%ov.w || run.color!=0)
                    throw std::runtime_error("IG RLE EOL invalid");
                lastEol=pos;
                continue;
            }
            if (run.len>total-pos || run.color>255)
                throw std::runtime_error("IG RLE invalid");
            const auto& p=ov.palette[run.color];
            const int32_t value=run.color==255 ? 0 : static_cast<int32_t>(
                (uint32_t(p.T)<<24)|(uint32_t(p.Y)<<16)|(uint32_t(p.Cr)<<8)|p.Cb);
            for (std::size_t end=pos+run.len; pos<end; ++pos)
                work_[(ov.y+pos/ov.w)*w_+ov.x+pos%ov.w]=value;
        }
    }
};
} // namespace fingmi
