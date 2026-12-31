async function runRemoteStatusRetryFixture(source) {
    const check = (condition, why) => { if (!condition) throw Error(why); };
    const state = (playing = true) => ({active: true, canSetSpeed: true, speed: 1,
        mediaKey: 'a'.repeat(32), title: 'Synthetic', subtitle: '', artwork: '', position: 1000,
        duration: 65000, state: 3, playWhenReady: playing, repeatOne: false,
        live: false, canNavigate: true, canSeek: true});
    class LocalAbort {
        constructor() { this.signal = {aborted: false, listeners: []}; }
        abort() { this.signal.aborted = true; this.signal.listeners.forEach(fn => fn()); }
    }
    const successful = (data = state()) => ({
        status: 200, ok: true, json: async () => data, headers: {has: () => false}
    });
    const httpError = (status, hasRetryAfter = false) => ({
        status, ok: false, headers: {has(name) { return name === 'Retry-After' && hasRetryAfter; }}
    });
    const fail = () => { throw new TypeError('Synthetic connection failure'); };
    function configure(responses) {
        let seq = 0;
        const timers = new Map(), trace = [], observed = [];
        const setTimeout = (fn, delay) => { timers.set(++seq, {fn, delay}); return seq; };
        const clearTimeout = key => timers.delete(key);
        class Params {
            constructor(data) { this.data = data; }
            set(key, value) { this.data[key] = value; }
            toString() { return Object.entries(this.data).map(([k, v]) => k + '=' + v).join('&'); }
        }
        async function fetch(path, options) {
            check(path === '/remote' && options.cache === 'no-store', 'network scope changed');
            trace.push(options.method + (options.body ? ' ' + options.body : ''));
            const next = responses.shift();
            check(next, 'unexpected network operation');
            return typeof next === 'function' ? next(options) : next;
        }
        const fire = async delay => {
            const selected = [...timers.entries()].filter(([, timer]) => timer.delay === delay);
            check(selected.length === 1, 'expected one ' + delay + 'ms timer, got ' + selected.length + ' ; ' + trace.join());
            timers.delete(selected[0][0]);
            await selected[0][1].fn();
        };
        const box = {exports: {}};
        new Function('module', 'setTimeout', 'clearTimeout', 'fetch', 'AbortController', 'URLSearchParams',
            '"use strict";\n' + source)(box, setTimeout, clearTimeout, fetch, LocalAbort, Params);
        const c = new box.exports.RemoteControl(() => observed.push({error: c.error, stale: c.stale, active: !!c.state.active}));
        return {c, timers, trace, fire, observed};
    }
    const tests = {
        async 'reconnects after one connection failure without focus or extra input'() {
            const {c, fire, trace, observed} = configure([fail, successful()]);
            await c.request();
            check(c.error && c.stale && trace.join() === 'GET', 'masking offline before verified response');
            await fire(2000);
            check(c.state.active && !c.error && !c.stale && trace.join() === 'GET,GET' &&
                observed.some(x => x.error && x.stale), 'read recovery failed');
        },
        async 'regular status request can recover from an aborted request'() {
            const timingOut = ({signal}) => new Promise((_, reject) => {
                signal.listeners.push(() => reject(Object.assign(new Error('timeout'), {name: 'AbortError'})));
            });
            const {c, fire, trace} = configure([timingOut, successful()]);
            const p = c.request();
            await fire(5000);
            await p;
            await fire(2000);
            check(!c.error && c.state.active && trace.join() === 'GET,GET', 'timeout never recovered');
        },
        async 'a bad gateway earns a single bounded status re-read'() {
            const {c, fire, trace, timers} = configure([httpError(502), httpError(504)]);
            await c.request();
            await fire(2000);
            check(c.error && trace.join() === 'GET,GET' && timers.size === 0, 'persistent errors caused more retries');
        },
        async 'healthy poll resets the retry budget for a later interruption'() {
            const {c, fire, trace} = configure([fail, successful(), httpError(504), successful()]);
            await c.request();
            await fire(2000);
            await fire(1000);
            await fire(2000);
            check(!c.error && trace.join() === 'GET,GET,GET,GET', 'successful status did not reset retry budget');
        },
        async 'hiding the playback tab drops the retry and sends nothing else'() {
            const {c, trace, timers} = configure([fail]);
            await c.request();
            check(timers.size === 1, 'no retry was pending');
            c.setVisible(false);
            check(trace.join() === 'GET' && timers.size === 0 && c.stale, 'a hidden tab retained a retry');
        },
        async 'rate limits and Retry-After are never automatically retried'() {
            for (const reply of [httpError(429), httpError(429, true), httpError(502, true), httpError(503, true)]) {
                const {c, trace, timers} = configure([reply]);
                await c.request();
                check(c.error && timers.size === 0 && trace.join() === 'GET', 'automatically ignored a limit or Retry-After');
            }
        },
        async 'auth failures and invalid replies stay failed without automatic traffic'() {
            for (const reply of [httpError(401), httpError(403), successful(null), {
                ...successful(), json: async () => { throw new SyntaxError('Synthetic malformed JSON'); }
            }]) {
                const {c, trace, timers} = configure([reply]);
                await c.request();
                check(c.error && c.stale && timers.size === 0 && trace.join() === 'GET', 'an invalid response was retried or accepted');
            }
        },
        async 'an uncertain pause command is not replayed or reported as success'() {
            const {c, trace, timers} = configure([successful(), fail]);
            await c.request();
            await c.request('pause');
            check(c.error && c.stale && c.state.playWhenReady && timers.size === 0 &&
                trace.join() === 'GET,POST type=pause&key=' + 'a'.repeat(32), 'control command was replayed or promoted to success');
        },
        async 'controls stay blocked until a genuine fresh status returns'() {
            const {c, fire, trace} = configure([successful(), fail, successful(), successful(state(false))]);
            await c.request();
            await fire(1000);
            await c.request('pause');
            check(c.stale && trace.join() === 'GET,GET', 'stale playback unlocked commands');
            await fire(2000);
            await c.request('pause');
            check(!c.stale && !c.error && !c.state.playWhenReady &&
                trace.join() === 'GET,GET,GET,POST type=pause&key=' + 'a'.repeat(32), 'fresh state did not unlock a deliberate command');
        }
    };
    const outcomes = [];
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); outcomes.push({name, pass: true}); }
        catch (error) { outcomes.push({name, pass: false, proof: error.message}); }
    }
    return outcomes;
}
if (typeof module !== 'undefined') module.exports = {runRemoteStatusRetryFixture};
if (typeof require === 'function' && require.main === module) {
    const fs = require('node:fs');
    const path = require('node:path');
    const source = fs.readFileSync(process.argv[2] || path.join(__dirname, '../src/main/assets/js/remote.js'), 'utf8');
    runRemoteStatusRetryFixture(source).then(results => {
        for (const {name, pass, proof} of results) console.log((pass ? 'PASS ' : 'FAIL ') + name + (proof ? ': ' + proof : ''));
        const passed = results.filter(result => result.pass).length;
        console.log('Remote status re-read: ' + passed + '/' + results.length);
        if (passed !== results.length) process.exitCode = 1;
    }).catch(error => {
        console.error(error);
        process.exitCode = 1;
    });
}
