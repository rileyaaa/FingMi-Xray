// The worker supplies only bounded numeric TV controls. No custom graphs, paths or commands.
#pragma once

#include <cmath>
#include <cstring>
#include <string>
#include <algorithm>

namespace fingmi593 {
inline std::string tvFraction(int hundredths) {
    int magnitude = std::abs(hundredths);
    return std::string(hundredths < 0 ? "-" : "") + std::to_string(magnitude / 100) + "." +
           std::to_string((magnitude / 10) % 10) + std::to_string(magnitude % 10);
}

inline bool tvAudioGraph(const int *n, int count, std::string &graph) {
    // Channels, sample rate, mode, net gain mB, center mB, balance %, stability %, loudness; then Hz/mB.
    if (count < 8 || count > 72 || count % 2 != 0) return false;
    int channels = n[0], rate = n[1], mode = n[2], gain = n[3], center = n[4];
    int balance = n[5], stability = n[6], loud = n[7];
    if (channels < 0 || channels > 64 || rate < 0 || rate > 768000 || mode < 0 || mode > 3 ||
        gain < -2400 || gain > 2000 || center < 0 || center > 1200 || balance < -100 || balance > 100 ||
        stability < 0 || stability > 100 || loud < 0 || loud > 1) return false;
    auto add = [&graph](const std::string &part) {
        if (!graph.empty()) graph += ",";
        graph += part;
    };
    if (gain != 0) add("volume=" + tvFraction(gain) + "dB");
    int last = 0;
    for (int i = 8; i < count; i += 2) {
        int frequency = n[i], level = n[i+1];
        if (frequency <= last || frequency > 96000 || level < -1200 || level > 1200) return false;
        last = frequency;
        if (level != 0 && frequency * 2 < rate)
            add("equalizer=f=" + std::to_string(frequency) + ":t=o:w=1:g=" + tvFraction(level));
    }
    if (channels == 2) center = 0;
    if ((channels == 2 || channels == 6 || channels == 8) && (mode || center || balance)) {
        const bool stereo = mode == 1 || mode == 2;
        if (mode == 2) balance = 0;
        const int boost = static_cast<int>(std::round(100 * std::pow(10.0, center / 2000.0)));
        // Join only matching FL/FR, center and rear/side channels. Do not mix LFE into dialogue.
        std::string pan = stereo ? "pan=stereo" : "pan=" + std::to_string(channels) + "c";
        for (int out = 0; out < (stereo ? 2 : channels); ++out) {
            pan += "|c" + std::to_string(out) + "=";
            if (out == 2 || out == 3) {
                pan += (out == 2 ? tvFraction(boost) + "*" : "") + std::string("c") + std::to_string(out);
                continue;
            }
            int scale = 100 - std::max(0, out % 2 ? -balance : balance);
            if (!stereo) {
                int index = mode == 3 ? (out ^ 1) : out;
                pan += tvFraction(scale) + "*c" + std::to_string(index);
                continue;
            }
            for (int side = 0; side < (mode == 2 ? 2 : 1); ++side) {
                int index = mode == 2 ? side : out;
                double norm = (mode == 2 ? 0.5 : 1.0) / (channels == 2 ? 1 : (channels == 6 ? 2.414 : 3.121));
                auto mix = [&](int c, double multiplier) {
                    if (pan.back() != '=') pan += "+";
                    pan += tvFraction(static_cast<int>(std::round(scale * multiplier * norm))) + "*c" + std::to_string(c);
                };
                mix(index, 1);
                if (channels >= 6) {
                    if (!side) mix(2, boost * 0.00707 * (mode == 2 ? 2 : 1));
                    mix(4 + index, 0.707);
                    if (channels == 8) mix(6 + index, 0.707);
                }
            }
        }
        add(pan);
    }
    if (loud || stability)
        add("acompressor=threshold=0.18:ratio=" + tvFraction(100 + 4 * stability + 100 * loud) +
            (loud ? ":makeup=1.6" : "") + ":attack=15:release=225");
    if (!graph.empty()) add("alimiter=latency=1:level=0");
    return true;
}

inline bool tvGraph(const int *n, int count, bool video, int dolby,
                    std::string &option, std::string &readback) {
    std::string graph;
    if (!video) {
        if (!tvAudioGraph(n, count, graph)) return false;
    } else {
        if (count != 1 || (n[0] && n[0] != 60 && n[0] != 120) || dolby < 0 || dolby > 2) return false;
        if (dolby == 1 && n[0]) return false;
        if (dolby == 2) option = readback = "format=dolbyvision=no";
        if (n[0]) graph = "minterpolate=fps=" + std::to_string(n[0]) + ":mi_mode=blend";
    }
    if (!graph.empty()) {
        if (!option.empty()) { option += ","; readback += ","; }
        option += "lavfi=[" + graph + "]";
        readback += "lavfi=graph=%" + std::to_string(graph.size()) + "%" + graph;
    }
    return true;
}
} // namespace fingmi593
