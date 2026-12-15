async function runDownloadDismissFixture(source) {
    const assert = (ok, msg) => { if (!ok) throw Error(msg); };
    const wait = async () => { for (let i = 0; i < 24; i++) await Promise.resolve(); };
    class Target {
        constructor() {
            this.handlers = new Map();
            this.attributes = new Map();
            this.hidden = false;
            this.disabled = false;
        }
        addEventListener(name, fn) { this.handlers.set(name, [...(this.handlers.get(name) || []), fn]); }
        removeAttribute(name) { this.attributes.delete(name); }
        click() {
            if (this.hidden || this.disabled) return false;
            this.dispatch('click');
            return true;
        }
        dispatch(name, event = {}) {
            for (const fn of this.handlers.get(name) || []) fn(event);
        }
    }
    const id = '00000000-0000-4000-8000-000000000001';
    const state = (name, downloaded = 21) => ({
        id, name: 'Synthetic clip', path: '/', state: name, total: 100,
        downloaded, error: null, speed: name === 'downloading' ? 1 : 0
    });
    const reply = (body, status = 200) => ({status, ok: status === 200, text: async () => {
        return status === 200 ? JSON.stringify(body) : body;
    }});
    class LocalParams {
        constructor() { this.entries = new Map(); }
        append(k, v) { this.entries.set(k, v); }
        get(k) { return this.entries.get(k) ?? null; }
    }
    class LocalAbort {
        constructor() { this.signal = {aborted: false}; }
        abort() { this.signal.aborted = true; }
    }
    function deferred() {
        let resolve;
        const promise = new Promise(done => { resolve = done; });
        return {promise, resolve};
    }
    async function open(initial) {
        const dom = new Map(), timers = new Map(), calls = [], next = [];
        const window = new Target();
        let t = 0;
        const doc = {
            getElementById(name) {
                if (!dom.has(name)) {
                    const el = new Target();
                    el.hidden = ['download_status', 'download_pause', 'download_resume', 'download_cancel', 'download_dismiss'].includes(name);
                    dom.set(name, el);
                }
                return dom.get(name);
            }
        };
        const fetch = (url, options) => {
            const entry = next.shift();
            assert(entry && url === '/download/' + entry.action, 'unexpected request: ' + url);
            assert(options.method === 'POST' && !options.signal.aborted && options.body.get('id') === entry.id,
                'unexpected request options');
            calls.push(entry.action + (entry.id ? ':current' : ':latest'));
            return entry.promise;
        };
        const clock = (fn, delay) => { timers.set(++t, {fn, delay}); return t; };
        const advance = async () => {
            const due = [...timers].filter(([, v]) => v.delay === 500);
            assert(due.length === 1, 'expected exactly one status timer, got ' + due.length);
            timers.delete(due[0][0]);
            await due[0][1].fn();
        };
        const expect = (action, forCurrent = true) => {
            const item = {...deferred(), action, id: forCurrent ? id : null};
            next.push(item);
            return (body, code) => item.resolve(reply(body, code));
        };
        const first = expect('status', false);
        new Function('window', 'document', 'fetch', 'URLSearchParams', 'AbortController', 'setTimeout', 'clearTimeout',
            't', 'transferDetail', 'transferError', '"use strict";\n' + source)(
            window, doc, fetch, LocalParams, LocalAbort, clock, i => timers.delete(i), key => key,
            (total, downloaded) => downloaded + '/' + total, message => message);
        first(initial);
        await wait();
        const byID = n => doc.getElementById('download_' + n);
        assert(window.deviceDownload.current?.id === id && !byID('status').hidden, 'startup did not restore current transfer');
        return {window, withID: byID, poll: advance, calls, transfer: window.deviceDownload, expect};
    }
    const tests = {
        async 'closing during resume does not abandon the in-flight download state'() {
            const f = await open(state('paused'));
            const finish = f.expect('resume');
            assert(f.withID('resume').click(), 'resume unavailable');
            const cancelledView = f.withID('dismiss').click();
            finish(state('downloading', 26));
            await wait();
            assert(!cancelledView && !f.transfer.pending && f.transfer.current.state === 'downloading',
                'dismiss=' + cancelledView + ' pending=' + f.transfer.pending + ' state=' + f.transfer.current.state);
            const observed = f.expect('status');
            observed(state('downloading', 43));
            await f.poll();
            assert(f.transfer.current.downloaded === 43, 'poll not recovered after resume');
        },
        async 'closing during cancel keeps the real cancellation acknowledgement'() {
            const f = await open(state('paused'));
            const finish = f.expect('cancel');
            assert(f.withID('cancel').click(), 'cancel unavailable');
            const cancelledView = f.withID('dismiss').click();
            finish(state('cancelled'));
            await wait();
            assert(!cancelledView && !f.transfer.pending && f.transfer.current.state === 'cancelled',
                'dismiss=' + cancelledView + ' pending=' + f.transfer.pending + ' state=' + f.transfer.current.state);
            assert(f.withID('dismiss').click() && f.withID('status').hidden, 'completed update should remain dismissible');
        },
        async 'defensive dismiss listener ignores script events during a command'() {
            const f = await open(state('paused'));
            const finish = f.expect('resume');
            f.withID('resume').click();
            f.withID('dismiss').dispatch('click');
            finish(state('downloading'));
            await wait();
            assert(!f.withID('status').hidden && !f.transfer.pending, 'in-flight generation invalidated');
        },
        async 'paused transfer can still be dismissed with no request'() {
            const f = await open(state('paused'));
            assert(f.withID('dismiss').click() && f.withID('status').hidden && f.calls.join() === 'status:latest',
                'ordinary dismiss changed request behavior');
        },
        async 'idle acknowledgement is restored on a normal browser reconnect'() {
            const f = await open(state('paused'));
            f.withID('dismiss').click();
            const finish = f.expect('status', false);
            f.window.dispatch('online');
            finish(state('paused', 28));
            await wait();
            assert(f.transfer.current.downloaded === 28 && !f.withID('status').hidden, 'reconnect not rendered');
        },
        async 'failed resume re-enables dismiss without pretending download started'() {
            const f = await open(state('paused'));
            const finish = f.expect('resume');
            f.withID('resume').click();
            finish('Synthetic transient failure', 503);
            await wait();
            assert(!f.transfer.pending && f.transfer.current.state === 'paused' && !f.withID('error').hidden,
                'real failed command was suppressed');
            assert(f.withID('dismiss').click() && f.withID('status').hidden, 'dismiss still locked after failure');
        }
    };
    const outcome = [];
    for (const [name, check] of Object.entries(tests)) {
        try { await check(); outcome.push({name, pass: true}); }
        catch (error) { outcome.push({name, pass: false, proof: error.message}); }
    }
    return outcome;
}
if (typeof module !== 'undefined') module.exports = {runDownloadDismissFixture};
if (typeof require === 'function' && require.main === module) {
    const fs = require('node:fs');
    const path = require('node:path');
    const source = fs.readFileSync(process.argv[2] || path.join(__dirname, '../src/main/assets/js/download.js'), 'utf8');
    runDownloadDismissFixture(source).then(results => {
        for (const {name, pass, proof} of results) console.log((pass ? 'PASS ' : 'FAIL ') + name + (proof ? ': ' + proof : ''));
        const passed = results.filter(result => result.pass).length;
        console.log('Download status dismiss: ' + passed + '/' + results.length);
        if (passed !== results.length) process.exitCode = 1;
    }).catch(error => {
        console.error(error);
        process.exitCode = 1;
    });
}
