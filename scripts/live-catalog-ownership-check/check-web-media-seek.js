// SPDX-License-Identifier: GPL-3.0-only
// Execute the actual embedded scripts on synthetic HTML-video substitutes only.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../../app/src/main/java/com/fongmi/android/tv/ui/custom/BrowserScripts.java"), "utf8");
function script(name, value) {
    const text = source.split("static final String " + name + ' = """')[1]?.split('"""')[0];
    assert.ok(text, "missing " + name);
    return text.replace("%s", String(value));
}
function run(kind, connected, duration, position, paused, commands, expected) {
    const element = {
        isConnected: connected, duration, currentTime: position, paused,
        play() { throw new Error("seeking must not start video"); },
        pause() { throw new Error("seeking must not pause video"); },
    };
    const context = vm.createContext({window: {__fongmiPlaybackTarget: {kind, element}}});
    assert.deepEqual(commands.map(([name, value]) => {
        const result = vm.runInContext(script(name, value), context, {timeout: 100});
        return [result, element.currentTime];
    }), expected);
    assert.equal(element.currentTime, expected.at(-1)[1]);
    assert.equal(element.paused, paused);
}
for (const paused of [false, true]) {
    run("video", true, 92, 42, paused,
        [["SEEK_BY", 10], ["SEEK_BY", 10]], [[52, 52], [62, 62]]);
    run("video", true, 92, 42, paused,
        [["SEEK_BY", 10], ["SEEK_BY", 10], ["SEEK_BY", -10]], [[52, 52], [62, 62], [52, 52]]);
    run("video", true, 92, 3, paused,
        [["SEEK_BY", -10], ["SEEK_BY", 10]], [[0, 0], [10, 10]]);
    run("video", true, 92, 90, paused,
        [["SEEK_BY", 10], ["SEEK_BY", -10]], [[92, 92], [82, 82]]);
    run("video", true, 92, 42, paused, [["SEEK", 14]], [[true, 14]]);
}
for (const [kind, connected, duration, position] of [
    ["frame", true, 92, 42], ["video", false, 92, 42], ["video", true, 0, 0],
    ["video", true, Infinity, 42], ["video", true, NaN, 42], ["video", true, 92, NaN],
]) run(kind, connected, duration, position, true, [["SEEK_BY", 10]], [[null, position]]);
console.log("WEB_VIDEO_MEDIA_SEEK_JS 16/16; relative bursts, exact boundaries, unchanged pause and absolute arrows");
