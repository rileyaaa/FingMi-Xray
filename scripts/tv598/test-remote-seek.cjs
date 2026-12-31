/* Exercises the actual initRemote() browser entry with a synthetic player. No sockets or Android. */
async function runRemoteSeekFixture(source) {
    const expect = (ok, why) => { if (!ok) throw new Error(why); };
    const settle = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
    class Element {
        constructor() {
            this.handlers = new Map();
            this.attribs = new Map();
            this.dataset = {};
            this.value = '0';
            this.max = '1';
            this.disabled = false;
            this.hidden = false;
            this.style = {
                props: new Map(),
                getPropertyValue(key) { return this.props.get(key) || ''; },
                setProperty(key, value) { this.props.set(key, value); },
                removeProperty(key) { this.props.delete(key); }
            };
            this.classList = {contains: name => name === 'active' && !!this.active};
        }
        addEventListener(event, handler) {
            this.handlers.set(event, [...(this.handlers.get(event) || []), handler]);
        }
        async fire(event, extra = {}) {
            const handlers = this.handlers.get(event) || [];
            const e = {type: event, preventDefault() { this.prevented = true; }, ...extra};
            for (const handler of handlers) await handler.call(this, e);
            return e;
        }
        getAttribute(name) { return this.attribs.get(name) ?? null; }
        setAttribute(name, value) { this.attribs.set(name, String(value)); }
        removeAttribute(name) { this.attribs.delete(name); }
        querySelector(selector) {
            expect(selector === 'use', 'unexpected selector');
            return this.icon ?? (this.icon = new Element());
        }
        querySelectorAll(selector) {
            expect(selector === 'button', 'unexpected selector list');
            const item = new Element();
            item.value = '1.25';
            return [item];
        }
    }
    class LocalParams {
        constructor(values) { this.values = values; }
        set(key, value) { this.values[key] = value; }
        toString() {
            return Object.entries(this.values).map(([k, v]) => encodeURIComponent(k) + '=' + encodeURIComponent(String(v))).join('&');
        }
    }
    class LocalAbort {
        constructor() { this.signal = {aborted: false}; }
        abort() { this.signal.aborted = true; }
    }
    const a = 'a'.repeat(32), b = 'b'.repeat(32);
    const player = (key, position = 1000, duration = 120000) => ({
        active: true, canSetSpeed: true, speed: 1, mediaKey: key, title: 'Episode',
        subtitle: '', artwork: '', position, duration, state: 3, playWhenReady: true,
        repeatOne: false, live: false, canNavigate: true, canSeek: true
    });
    async function setup() {
        const dom = new Map(), timers = new Map(), wire = [];
        const document = new Element(), window = new Element();
        document.getElementById = id => {
            if (!dom.has(id)) dom.set(id, new Element());
            return dom.get(id);
        };
        let seq = 0, state = player(a);
        const time = (cb, delay) => { timers.set(++seq, {cb, delay}); return seq; };
        const cancelTime = id => timers.delete(id);
        const fetch = async (route, options) => {
            expect(route === '/remote' && ['GET', 'POST'].includes(options.method), 'unexpected request');
            expect(options.cache === 'no-store' && !options.signal.aborted, 'unexpected request state');
            if (options.method === 'GET') wire.push('GET');
            else {
                const m = /^type=seek&key=([0-9a-f]{32})&position=([0-9]+)$/.exec(options.body);
                expect(m && m[1] === state.mediaKey, 'unexpected POST or stale media key');
                wire.push('POST ' + state.mediaKey[0] + ':' + m[2]);
                state = {...state, position: Number(m[2])};
            }
            const body = {...state};
            return {ok: true, json: async () => body};
        };
        document.getElementById('panel2').active = true;
        const bar = document.getElementById('remote_bar');
        const read = () => Number(bar.value);
        const drag = async position => {
            expect(!bar.disabled, 'slider disabled before input');
            bar.value = String(position);
            await bar.fire('input');
        };
        const commit = () => bar.fire('change');
        const switchTo = async next => {
            if (typeof next === 'string') state = player(next, next === b ? 3000 : 1000);
            else state = next;
            const polls = [...timers].filter(([, t]) => t.delay === 1000);
            expect(polls.length === 1, 'expected exactly one next poll');
            timers.delete(polls[0][0]);
            await polls[0][1].cb();
        };
        const post = () => wire.filter(x => x.startsWith('POST'));
        // Omit module intentionally: exactly the browser page's auto-init branch.
        new Function('window', 'document', 'fetch', 'AbortController', 'URLSearchParams', 't', 'setTimeout', 'clearTimeout',
            '"use strict";\n' + source)(
            window, document, fetch, LocalAbort, LocalParams, key => key, time, cancelTime);
        await settle();
        expect(wire.join() === 'GET' && read() === 1000, 'normal initial render missing');
        return {state: read, drag, commit, switchTo, post, wire, window, document, bar, makeState: player};
    }
    const cases = {
        async 'same item slider retains requested position'(f) {
            await f.drag(70000);
            await f.switchTo(f.makeState(a, 6500));
            expect(f.state() === 70000, 'same item preview lost');
            await f.commit();
            expect(f.post().join() === 'POST a:70000' && f.state() === 70000, f.wire.join());
        },
        async 'new item clears an old drag even when visible title is identical'(f) {
            await f.drag(70000);
            await f.switchTo(b);
            const seen = f.state();
            await f.commit();
            expect(seen === 3000 && f.post().length === 0 && f.state() === 3000, 'render=' + seen + ' ' + f.wire.join());
        },
        async 'fresh input after item change still seeks'(f) {
            await f.drag(70000);
            await f.switchTo(b);
            await f.bar.fire('pointerdown', {button: 0, isPrimary: true});
            await f.drag(9000);
            await f.commit();
            expect(f.post().join() === 'POST b:9000', f.wire.join());
        },
        async 'continuing the same pointer drag cannot retarget a new episode'(f) {
            await f.bar.fire('pointerdown', {button: 0, isPrimary: true});
            await f.drag(70000);
            await f.switchTo(b);
            await f.drag(72000);
            await f.bar.fire('pointerup', {button: 0, isPrimary: true});
            await f.commit();
            expect(f.state() === 3000 && !f.post().length, f.wire.join());
        },
        async 'pointer contact before the first input belongs to the old episode'(f) {
            await f.bar.fire('pointerdown', {button: 0, isPrimary: true});
            await f.switchTo(b);
            await f.drag(74000);
            await f.commit();
            expect(f.state() === 3000 && !f.post().length, f.wire.join());
        },
        async 'a non-primary pointer cannot restart an invalidated seek'(f) {
            await f.drag(70000);
            await f.switchTo(b);
            await f.bar.fire('pointerdown', {button: 0, isPrimary: false});
            await f.drag(76000);
            await f.commit();
            expect(f.state() === 3000 && !f.post().length, f.wire.join());
        },
        async 'A to B to A does not revive a discarded drag'(f) {
            await f.drag(70000);
            await f.switchTo(b);
            await f.switchTo(a);
            const seen = f.state();
            await f.commit();
            expect(seen === 1000 && f.post().length === 0, 'render=' + seen + ' ' + f.wire.join());
        },
        async 'keyboard seeks from the newly rendered episode'(f) {
            await f.drag(70000);
            await f.switchTo(b);
            const e = await f.bar.fire('keydown', {key: 'ArrowRight'});
            await settle();
            expect(e.prevented && f.post().join() === 'POST b:8000', f.wire.join());
        },
        async 'same item shorter duration is clamped'(f) {
            await f.drag(70000);
            await f.switchTo(f.makeState(a, 8000, 25000));
            expect(f.state() === 25000, 'position exceeds updated duration');
            await f.commit();
            expect(f.post().join() === 'POST a:25000', f.wire.join());
        },
        async 'fine-grained position updates do not cancel an in-progress drag'(f) {
            await f.drag(70000);
            await f.switchTo({...f.makeState(a, 2500), title: 'Revised display title'});
            expect(f.state() === 70000, 'titles were treated as media identity');
            await f.commit();
            expect(f.post().join() === 'POST a:70000', f.wire.join());
        },
        async 'lost focus clears an unsent drag'(f) {
            await f.drag(70000);
            await f.bar.fire('blur');
            await f.commit();
            expect(f.state() === 1000 && !f.post().length, f.wire.join());
        },
        async 'capability change invalidates an unsent drag'(f) {
            await f.drag(70000);
            await f.switchTo({...f.makeState(a, 1500), canSeek: false});
            expect(f.bar.disabled, 'unexpected enabled slider');
            await f.commit();
            await f.switchTo(f.makeState(a, 2300));
            await f.commit();
            expect(f.state() === 2300 && !f.post().length, f.wire.join());
        },
        async 'return from hidden page does not keep old drag'(f) {
            await f.drag(70000);
            f.document.hidden = true;
            await f.document.fire('visibilitychange');
            f.document.hidden = false;
            await f.document.fire('visibilitychange');
            await settle();
            await f.commit();
            expect(f.state() === 1000 && !f.post().length, f.wire.join());
        }
    };
    const result = [];
    for (const [scenario, test] of Object.entries(cases)) {
        try { await test(await setup()); result.push({scenario, pass: true}); }
        catch (error) { result.push({scenario, pass: false, proof: error.message}); }
    }
    return result;
}
if (typeof module !== 'undefined') module.exports = {runRemoteSeekFixture};
if (typeof require === 'function' && require.main === module) {
    const fs = require('node:fs');
    const path = require('node:path');
    const source = fs.readFileSync(process.argv[2] || path.join(__dirname, '../src/main/assets/js/remote.js'), 'utf8');
    runRemoteSeekFixture(source).then(results => {
        for (const {scenario, pass, proof} of results) console.log((pass ? 'PASS ' : 'FAIL ') + scenario + (proof ? ': ' + proof : ''));
        const passed = results.filter(result => result.pass).length;
        console.log('Remote slider: ' + passed + '/' + results.length);
        if (passed !== results.length) process.exitCode = 1;
    }).catch(error => {
        console.error(error);
        process.exitCode = 1;
    });
}
