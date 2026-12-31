// SPDX-License-Identifier: GPL-3.0-only
// Ordinary media operations only, with the actual Java-produced script bytes.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const vm = require('node:vm');

function video(state = {}) {
    return {
        isConnected: true, paused: false, ended: false, error: null, readyState: 4,
        duration: 92, currentTime: 42, currentSrc: 'blob:fixture-a', sourceAttribute: 'blob:fixture-a',
        srcObject: null, videoWidth: 640, videoHeight: 480, plays: 0, pauses: 0, listeners: {},
        getRootNode: () => ({}),
        getBoundingClientRect: () => ({width: 640, height: 480}),
        getAttribute(name) { assert.equal(name, 'src'); return this.sourceAttribute; },
        addEventListener(name, listener) { this.listeners[name] = listener; },
        requestVideoFrameCallback() {},
        emit(name) { this.listeners[name]?.(); },
        pause() { this.pauses++; this.paused = true; },
        play() {
            this.plays++;
            if (this.ended) this.currentTime = 0;
            this.paused = false;
            this.ended = false;
            return Promise.resolve();
        },
        ...state,
    };
}
const scenarios = [
    ['running-same-video', {}, ['background', 'return'], 1, false, 42, 1],
    ['queued-pre-park-play-event', {}, ['background', 'stale-play-event', 'return'], 1, false, 42, 1],
    ['DOM-replacement-same-source-no-dirty', {}, ['background', 'swap-layout-without-observer', 'return'], 0, true, 42, 1, 0],
    ['video-ended-after-park', {}, ['background', 'page-completes', 'return'], 0, true, 92, 1],
    ['video-error-after-park', {}, ['background', 'page-error', 'return'], 0, true, 42, 1],
    ['page-play-pause-beats-old-park', {}, ['background', 'page-play-then-pause', 'return'], 1, true, 42, 1],

    ['DOM-replacement-while-playing', {}, ['background', 'insert-visible-video', 'return'], 0, true, 42, 1, 0],
    ['DOM-replacement-while-paused', {paused: true}, ['background', 'insert-visible-video', 'return'], 0, true, 42, 1, 0],

    ['buffering-same-video', {readyState: 1}, ['background', 'return'], 1, false, 42, 1],
    ['HTML-controls-paused', {paused: true}, ['background', 'return'], 0, true, 42, 1],
    ['natural-end-keeps-position', {paused: true, ended: true, currentTime: 92}, ['background', 'return'], 0, true, 92, 1],
    ['cannot-resume-error', {paused: true, error: {code: 3}}, ['background', 'return'], 0, true, 42, 1],
    ['same-url-reload', {}, ['background', 'reload', 'return'], 0, true, 42, 1],
    ['same-url-media-emptied', {}, ['background', 'empty', 'return'], 0, true, 42, 1],
    ['source-switched', {}, ['background', 'source-switched', 'return'], 0, true, 42, 1],
    ['source-change-pending', {}, ['background', 'source-attr-switched', 'return'], 0, true, 42, 1],
    ['srcObject-replaced', {srcObject: {}}, ['background', 'object-switched', 'return'], 0, true, 42, 1],
    ['detached', {}, ['background', 'detach', 'return'], 0, true, 42, 1],
    ['replaced-element', {}, ['background', 'new-element', 'return'], 0, true, 42, 1],
    ['replaced-with-frame', {}, ['background', 'frame', 'return'], 0, true, 42, 1],
    ['already-playing-on-return', {}, ['background', 'page-play', 'return'], 0, false, 42, 1],
    ['repeated-lifecycle', {}, ['background', 'background', 'return', 'return'], 1, false, 42, 1],
    ['explicit-control-pause-cancels', {}, ['background', 'manual-pause', 'return'], 0, true, 42, 0],
    ['explicit-pause-already-set', {}, ['manual-pause', 'background', 'return'], 0, true, 42, 0],
    ['manual-play-after-return', {paused: true}, ['background', 'return', 'manual-play'], 1, false, 42, 2],
    ['manual-play-at-end-rewinds-as-before', {paused: true, ended: true, currentTime: 92}, ['manual-play'], 1, false, 0, 1],
    ['finishing-does-not-resume', {}, ['finish', 'background', 'return'], 0, true, 42, 0],
    ['lost-binding-does-not-resume', {}, ['background', 'lose-binding', 'return'], 0, true, 42, 0],
    ['binding-reclaim-one-restore', {}, ['background', 'lose-binding', 'return', 'claim-binding', 'return'], 1, false, 42, 1],
    ['native-replacement-still-stops-native', {}, ['background', 'native-replaced', 'return'], 1, false, 42, 1, 1],
];
const tokens = execFileSync(process.env.JAVA || 'java', [process.argv[2], ...scenarios.flatMap(([, , ops]) => ['|', ...ops])],
    {encoding: 'utf8', timeout: 20000, maxBuffer: 2 ** 20}).trim().split('\n');
const scriptText = line => Buffer.from(line.split(' ', 2)[1], 'base64').toString('utf8');
assert.ok(tokens[0]?.startsWith('activate '));
const activate = scriptText(tokens.shift());
let bad = 0;
for (const [label, state, ops, expectedCalls, expectedPaused, expectedTime, scanCount, nativeStop = 0] of scenarios) {
    assert.equal(tokens.shift(), 'end |');
    const element = video(state);
    const target = {kind: 'video', element, containers: [element], fullscreen: false};
    const window = {innerWidth: 640, innerHeight: 480, __fongmiPlaybackTarget: target, __fongmiPlaybackScanAt: Date.now()};
    const realRescan = label.startsWith('DOM-replacement-');
    let observer, domVideos = [element];
    const flatNode = () => ({
        isConnected: true, nodeType: 1, style: {setProperty() {}},
        getAttribute(name) { return name === 'src' ? this.sourceAttribute ?? null : null; },
        setAttribute() {}, removeAttribute() {}, querySelectorAll() {return [];},
        matches() {return false;}, getRootNode() {return {};},
    });
    const setVideo = node => Object.assign(node, {
        ...flatNode(),
        matches(selector) { return selector === 'video,iframe'; },
        getBoundingClientRect() { return {left:0,top:0,right:640,bottom:480,width:640,height:480}; },
        ownerDocument: document,
    });
    class MutationObserver {
        constructor(cb) { observer = cb; }
        observe() {}
    }
    const document = {documentElement:flatNode(),body:flatNode(),defaultView:window,
        querySelectorAll(selector) {
            if (selector !== 'video' && selector !== 'iframe') return [];
            return domVideos.filter(node => node.isConnected && Boolean(node.fixtureFrame) === (selector === 'iframe'));
        }};
    setVideo(element);
    window.MutationObserver = MutationObserver;
    window.getComputedStyle = e => ({display: e.fixtureHidden ? 'none' : 'block', visibility: 'visible', opacity: '1'});
    const context = vm.createContext({window, document, MutationObserver});
    const evalScript = js => vm.runInContext(js, context, {timeout: 100});
    let scans = 0, nativeStops = 0, replacement = null;
    if (label === 'DOM-replacement-same-source-no-dirty') {
        replacement = setVideo(video({paused:true,fixtureHidden:true}));
        domVideos.push(replacement);
    }
    evalScript(activate);
    for (const op of ops) {
        switch (op) {
            case 'reload': element.emit('loadstart'); break;
            case 'empty': element.emit('emptied'); break;
            case 'source-switched': element.currentSrc = 'blob:fixture-b'; break;
            case 'source-attr-switched': element.sourceAttribute = 'blob:fixture-b'; break;
            case 'object-switched': element.srcObject = {}; break;
            case 'detach': element.isConnected = false; break;
            case 'new-element':
                replacement = setVideo(video({paused: true}));
                domVideos = [replacement];
                window.__fongmiPlaybackTarget = {...target, element: replacement, containers: [replacement]};
                break;
            case 'frame':
                element.fixtureFrame = true;
                window.__fongmiPlaybackTarget = {...target, kind: 'frame'};
                break;
            case 'page-play': element.paused = false; break;
            case 'stale-play-event':
                assert.equal(element.paused, true);
                element.emit('play');
                break;
            case 'page-completes':
                element.currentTime = 92;
                element.ended = true;
                break;
            case 'page-error': element.error = {code:3}; break;
            case 'page-play-then-pause':
                element.play();
                element.emit('play');
                element.emit('playing');
                element.pause();
                element.emit('pause');
                break;
            case 'swap-layout-without-observer':
                // Both same-source elements were already attached. A CSS
                // layout/stylesheet change does not change src/hidden/class.
                element.fixtureHidden = true;
                replacement.fixtureHidden = false;
                assert.equal(window.__fongmiPlaybackDirty, false);
                assert.equal(window.__fongmiPlaybackTarget.element, element);
                break;
            case 'insert-visible-video':
                // Ordinary SPA page swap: the old element stays connected,
                // and the production MutationObserver marks selection dirty.
                element.fixtureHidden = true;
                replacement = setVideo(video({paused:true,sourceAttribute:'blob:fixture-b',currentSrc:'blob:fixture-b'}));
                domVideos.push(replacement);
                observer([{type:'childList',addedNodes:[replacement],removedNodes:[]}]);
                assert.equal(window.__fongmiPlaybackDirty, true);
                assert.equal(window.__fongmiPlaybackTarget.element, element);
                break;
        }
        let token;
        while ((token = tokens.shift()) !== 'end ' + op) {
            assert.ok(token, 'missing operation ' + op);
            if (token.startsWith('js ')) evalScript(scriptText(token));
            else if (token === 'scan') {
                scans++;
                evalScript(activate);
            }
            else if (token === 'stopNative') nativeStops++;
            else assert.fail(token);
        }
    }
    const actual = [element.plays, element.paused, element.currentTime, scans, nativeStops, replacement?.plays ?? 0];
    const expected = [expectedCalls, expectedPaused, expectedTime, scanCount, nativeStop, realRescan ? 1 : 0];
    if (realRescan) {
        actual.push(window.__fongmiPlaybackTarget.element === replacement);
        expected.push(true);
        console.log('REAL_ACTIVATE_RESCAN', label, 'old plays', element.plays, 'old paused', element.paused, 'new plays', replacement.plays);
    }
    if (actual.some((part, i) => part !== expected[i])) {
        bad++;
        console.log(`FAIL ${label}: actual=${actual.join('/')} expected=${expected.join('/')}`);
    }
}
assert.equal(tokens.length, 0);
console.log(`WEB_VIDEO_PLAYBACK_RESTORE ${scenarios.length - bad}/${scenarios.length}; production Java→JS, device not run`);
process.exitCode = bad ? 1 : 0;
