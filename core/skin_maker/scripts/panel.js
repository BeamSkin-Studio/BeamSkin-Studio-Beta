// What the pages of Photoshop's panels find beside the web: for today's ones (UXP) require("photoshop") and require("uxp") out of photoshop.js (WORLD),
// for the older ones (CEP) window.__adobe_cep__, window.cep and some of Node. It runs before the page's own scripts.
// Every wish is a request to an address that only the Skin Maker answers (gui/skin_maker/script_panels.py), one after the other.
(function (ABOUT, WORLD) {
"use strict";
var window_ = window, here = location.origin + "/~/", own = {fetch: window.fetch.bind(window), Request: XMLHttpRequest, later: window.setTimeout.bind(window)};

// ------------------------------------------------------------- asking
function address(name, given) { return here + name + "?" + encodeURIComponent(JSON.stringify(given || [])); }
function wish(name, given, body, binary) {
    var ask = new own.Request(), small = body === undefined;
    ask.open("POST", small ? here + name : address(name, given), false);
    if (binary) ask.overrideMimeType("text/plain; charset=x-user-defined");
    ask.send(small ? JSON.stringify(given || []) : body);
    if (!ask.status && !ask.responseText && ask.status !== 200) { if (binary) return new ArrayBuffer(0); }
    if (!binary) return ask.responseText;
    var text = ask.responseText, out = new Uint8Array(text.length);
    for (var i = 0; i < text.length; i++) out[i] = text.charCodeAt(i);
    return out.buffer;
}
function wishLater(name, given, body) { return own.fetch(body === undefined ? here + name : address(name, given), {method: "POST", body: body === undefined ? JSON.stringify(given || []) : body}); }
function failed(found) { var e = new Error(found.$x); if (found.$code) { e.code = found.$code; e.errno = found.$number; } if (found.number) e.number = found.number; return e; }
function read(text) { var found = text ? JSON.parse(text) : undefined; if (found && typeof found === "object" && found.$x !== undefined) throw failed(found); return found === null ? undefined : found; }
function windowDoes(what) { return wishLater("window", [what, Array.prototype.slice.call(arguments, 1)]).then(function (r) { return r.text(); }).then(read); }

// ------------------------------------------------------------- the web: Photoshop asks it itself, so there are no rules of browsers about who may ask whom
function away(url) { try { url = new URL(url, document.baseURI); } catch (e) { return ""; } return /^https?:$/.test(url.protocol) ? url.href : ""; }
function opened(data) { var n = new DataView(data).getUint32(0), head = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, n))); return {head: head, body: data.slice(4 + n)}; }
function responseOf(found, url) {
    var empty = /^(101|204|205|304)$/.test(found.head.status), made = new Response(empty ? null : found.body, {status: found.head.status, statusText: found.head.text, headers: found.head.headers});
    Object.defineProperty(made, "url", {value: found.head.url || url}); Object.defineProperty(made, "redirected", {value: found.head.url !== url});
    return made;
}
window.fetch = async function (what, o) {
    var url = away(typeof what === "object" && what && what.url || what);
    if (!url) return own.fetch(what, o);
    var asked = new Request(what, Object.assign({}, o, o && o.body instanceof ReadableStream ? {duplex: "half"} : null)), signal = o && o.signal || asked.signal, headers = {};
    asked.headers.forEach(function (v, key) { headers[key] = v; });
    if (o && o.headers && !(o.headers instanceof Headers)) (Array.isArray(o.headers) ? o.headers : Object.entries(o.headers)).forEach(function (one) { headers[String(one[0]).toLowerCase()] = String(one[1]); });
    var body = await asked.arrayBuffer(), stopped = new Promise(function (_good, bad) { function stop() { bad(signal.reason || new DOMException("The request was aborted.", "AbortError")); } if (signal) { if (signal.aborted) stop(); else signal.addEventListener("abort", stop); } });
    var found = opened(await Promise.race([wishLater("net", [asked.method, url, headers], body).then(function (r) { return r.arrayBuffer(); }), stopped]));
    if (found.head.$x) throw new TypeError("Failed to fetch: " + found.head.$x);
    return responseOf(found, url);
};
class Asked extends EventTarget {                       // XMLHttpRequest
    constructor() { super(); this.readyState = 0; this.status = 0; this.statusText = ""; this.response = ""; this.responseType = ""; this.responseURL = ""; this.timeout = 0; this.withCredentials = false; this.upload = new EventTarget(); this.$ = {headers: {}, found: {}, turn: 0}; }
    open(method, url, later) { this.$ = {method: String(method).toUpperCase(), url: away(url), near: String(url), now: later === false, headers: {}, found: {}, turn: this.$.turn + 1, type: ""}; this.status = 0; this.response = ""; this.__go(1); }
    setRequestHeader(name, v) { name = String(name).toLowerCase(); this.$.headers[name] = this.$.headers[name] ? this.$.headers[name] + ", " + v : String(v); }
    overrideMimeType(v) { this.$.type = v; }
    getResponseHeader(name) { var v = this.$.found[String(name).toLowerCase()]; return v === undefined ? null : v; }
    getAllResponseHeaders() { var found = this.$.found; return Object.keys(found).map(function (key) { return key + ": " + found[key] + "\r\n"; }).join(""); }
    abort() { this.$.turn++; if (this.readyState > 0 && this.readyState < 4) { this.__go(4); this.__say("abort"); this.__say("loadend"); } this.readyState = 0; }
    get responseText() { return typeof this.response === "string" ? this.response : ""; }
    get responseXML() { return this.responseType === "document" ? this.response : /xml/.test(this.getResponseHeader("content-type") || "") ? new DOMParser().parseFromString(this.responseText, "text/xml") : null; }
    __go(state) { this.readyState = state; this.__say("readystatechange"); }
    __say(name, more) { var event = Object.assign(new ProgressEvent(name, more)), work = this["on" + name]; if (typeof work === "function") work.call(this, event); this.dispatchEvent(event); }
    __take(status, text, url, headers, data) {
        this.status = status; this.statusText = text; this.responseURL = url; this.$.found = headers; this.__go(2); this.__go(3);
        var kind = /charset=([\w-]+)/i.exec(this.$.type || headers["content-type"] || ""), type = this.responseType, words;
        if (/x-user-defined/i.test(this.$.type)) { words = ""; var all = new Uint8Array(data); for (var i = 0; i < all.length; i++) words += String.fromCharCode(all[i] < 128 ? all[i] : 0xf700 + all[i]); }
        else if (!/arraybuffer|blob/.test(type)) { try { words = new TextDecoder(kind ? kind[1] : "utf-8").decode(data); } catch (e) { words = new TextDecoder().decode(data); } }
        this.response = type === "arraybuffer" ? data : type === "blob" ? new Blob([data], {type: headers["content-type"] || ""}) : type === "json" ? (function () { try { return JSON.parse(words); } catch (e) { return null; } })() : type === "document" ? new DOMParser().parseFromString(words, /xml/.test(headers["content-type"] || "") ? "text/xml" : "text/html") : words;
        this.__go(4); this.__say("progress", {lengthComputable: true, loaded: data.byteLength, total: data.byteLength}); this.__say("load", {loaded: data.byteLength, total: data.byteLength}); this.__say("loadend");
    }
    send(body) {
        var one = this, it = this.$, turn = it.turn, given = body === undefined || body === null || /^(GET|HEAD)$/.test(it.method) ? null : body instanceof Document ? new XMLSerializer().serializeToString(body) : body;
        if (given !== null && !it.headers["content-type"]) { var type = new Response(given).headers.get("content-type"); if (type) it.headers["content-type"] = type; }
        if (it.now) {
            if (!it.url) { var near = new own.Request(); near.open(it.method, it.near, false); near.overrideMimeType("text/plain; charset=x-user-defined"); near.send(); return this.__take(near.status, near.statusText, near.responseURL, {"content-type": near.getResponseHeader("content-type") || ""}, Uint8Array.from(near.responseText, function (c) { return c.charCodeAt(0) & 255; }).buffer); }
            var found = opened(wish("net", [it.method, it.url, it.headers], given === null ? new ArrayBuffer(0) : bytesOf(given), true));
            if (found.head.$x) { this.__go(4); this.__say("error"); this.__say("loadend"); throw new DOMException(found.head.$x, "NetworkError"); }
            return this.__take(found.head.status, found.head.text, found.head.url, found.head.headers, found.body);
        }
        if (this.timeout) own.later(function () { if (turn === one.$.turn && one.readyState < 4) { one.$.turn++; one.__go(4); one.__say("timeout"); one.__say("loadend"); } }, this.timeout);
        this.__say("loadstart");
        window.fetch(it.url || it.near, {method: it.method, headers: it.headers, body: given}).then(function (r) { return r.arrayBuffer().then(function (data) { if (turn === one.$.turn) { var headers = {}; r.headers.forEach(function (v, key) { headers[key] = v; }); one.__take(r.status, r.statusText, r.url, headers, data); } }); }).catch(function (e) { if (turn === one.$.turn && one.readyState < 4) { console.warn(e); one.__go(4); one.__say("error"); one.__say("loadend"); } });
    }
}
["UNSENT", "OPENED", "HEADERS_RECEIVED", "LOADING", "DONE"].forEach(function (name, i) { Asked[name] = Asked.prototype[name] = i; });
window.XMLHttpRequest = Asked;

var told = {};                                          // what the Skin Maker calls
Object.defineProperty(window, "__skinMaker", {value: told});
function safely(work) { try { var made = work(); if (made && typeof made.catch === "function") made.catch(function (e) { console.error(e); }); return made; } catch (e) { console.error(e); } }

// ------------------------------------------------------------- things both kinds have
function listeners() {
    var all = [];
    return {add: function (names, work) { all.push({names: names, work: work}); }, remove: function (names, work) { all = all.filter(function (one) { return one.work !== work; }); }, tell: function (name, data) {
        all.slice().forEach(function (one) { if (!one.names || one.names.indexOf(name) >= 0 || one.names.indexOf("all") >= 0) safely(function () { return one.work(name, data); }); }); }};
}
function pathOf(v) { return decodeURIComponent(String(v && v.nativePath || v).replace(/^file:\/{2,3}(?=[A-Za-z]:)|^file:\/\//, "")).replace(/^plugin:\/+/, ABOUT.places.plugin + "/").replace(/^plugin-data:\/+/, ABOUT.places.data + "/").replace(/^plugin-temp:\/+/, ABOUT.places.temp + "/"); }
function bytesOf(data) { return typeof data === "string" ? new TextEncoder().encode(data) : data instanceof ArrayBuffer ? new Uint8Array(data) : ArrayBuffer.isView(data) ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength) : new TextEncoder().encode(String(data)); }
var path = (function () {
    function parts(text) { var out = []; text.split("/").forEach(function (one) { if (one === "..") { if (out.length && out[out.length - 1] !== "..") out.pop(); else out.push(".."); } else if (one && one !== ".") out.push(one); }); return out; }
    function normalize(text) { text = String(text).replace(/\\/g, "/"); var root = /^([A-Za-z]:)?\//.exec(text), rest = parts(root ? text.slice(root[0].length) : text).join("/"); return (root ? root[0] : "") + rest || "."; }
    var made = {sep: "/", delimiter: ABOUT.windows ? ";" : ":", normalize: normalize, join: function () { return normalize(Array.prototype.slice.call(arguments).filter(Boolean).join("/")); }, isAbsolute: function (p) { return /^([A-Za-z]:)?[\\/]/.test(p); },
        resolve: function () { var out = ""; Array.prototype.slice.call(arguments).forEach(function (one) { one = String(one); out = made.isAbsolute(one) ? one : out + "/" + one; }); return normalize(made.isAbsolute(out) ? out : ABOUT.places.plugin + "/" + out); },
        basename: function (p, ending) { var name = String(p).replace(/[\\/]+$/, "").split(/[\\/]/).pop(); return ending && name.slice(-ending.length) === ending ? name.slice(0, -ending.length) : name; }, dirname: function (p) { var at = normalize(p).replace(/\/?[^\/]*$/, ""); return at || "."; },
        extname: function (p) { var m = /[^.\\/](\.[^.\\/]*)$/.exec(String(p)); return m ? m[1] : ""; }, relative: function (from, to) { var a = parts(normalize(from)), b = parts(normalize(to)); while (a.length && b.length && a[0] === b[0]) { a.shift(); b.shift(); } return a.map(function () { return ".."; }).concat(b).join("/"); },
        parse: function (p) { var base = made.basename(p), ext = made.extname(p); return {root: "", dir: made.dirname(p), base: base, ext: ext, name: ext ? base.slice(0, -ext.length) : base}; }, format: function (o) { return (o.dir ? o.dir + "/" : "") + (o.base || (o.name || "") + (o.ext || "")); }};
    made.posix = made.win32 = made;
    return made;
})();
function Events() { this.__on = {}; }
Events.prototype = {constructor: Events, on: function (name, work) { (this.__on[name] = this.__on[name] || []).push(work); return this; }, once: function (name, work) { var own = this; return this.on(name, function one() { own.off(name, one); work.apply(own, arguments); }); },
    off: function (name, work) { this.__on[name] = (this.__on[name] || []).filter(function (one) { return one !== work; }); return this; }, emit: function (name) { var given = Array.prototype.slice.call(arguments, 1), all = this.__on[name] || []; all.slice().forEach(function (work) { work.apply(this, given); }, this); return all.length > 0; },
    removeAllListeners: function (name) { if (name) delete this.__on[name]; else this.__on = {}; return this; }, listeners: function (name) { return (this.__on[name] || []).slice(); }, setMaxListeners: function () { return this; }};
Events.prototype.addListener = Events.prototype.on; Events.prototype.removeListener = Events.prototype.off; Events.EventEmitter = Events;

// Node's files, as far as they can be had here: f(path) at once, fs.f(path, callback) and fs.promises.f(path)
var files = (function () {
    function text(o) { var form = typeof o === "string" ? o : o && o.encoding; return form && !/^(buffer|binary)$/i.test(form) ? form : ""; }
    function ask(what, given, body) { return read(wish("files/" + what, given, body)); }
    function stat(v) { return {size: v.size, mtimeMs: v.mtimeMs, ctimeMs: v.ctimeMs, mtime: new Date(v.mtimeMs), ctime: new Date(v.ctimeMs), birthtime: new Date(v.ctimeMs), isFile: function () { return !v.folder; }, isDirectory: function () { return v.folder; }, isSymbolicLink: function () { return false; }}; }
    var now = {
        readFile: function (p, o) { p = pathOf(p); ask("stat", [p]); var found = new Uint8Array(wish("files/read", [p], undefined, true)), form = text(o); if (found.length < 400 && found[0] === 123 && found[1] === 34 && found[2] === 36) read(new TextDecoder().decode(found)); return /^(base64|hex|latin1|ascii)$/i.test(form) ? Buffer_.from(found).toString(form) : form ? new TextDecoder().decode(found) : Buffer_.from(found); },
        writeFile: function (p, data, o) { var form = text(o); ask("write", [pathOf(p), /^a/.test(o && o.flag || "")], typeof data === "string" && form ? Buffer_.from(data, form) : bytesOf(data)); }, appendFile: function (p, data) { ask("write", [pathOf(p), true], bytesOf(data)); },
        readdir: function (p, o) { p = pathOf(p); var names = ask("list", [p]) || []; return o && o.withFileTypes ? names.map(function (name) { var s = stat(ask("stat", [p + "/" + name])); return {name: name, isFile: s.isFile, isDirectory: s.isDirectory}; }) : names; }, stat: function (p) { return stat(ask("stat", [pathOf(p)])); },
        lstat: function (p) { return stat(ask("stat", [pathOf(p)])); }, access: function (p) { ask("stat", [pathOf(p)]); }, mkdir: function (p, o) { ask("mkdir", [pathOf(p), !!(o && o.recursive)]); }, unlink: function (p) { ask("remove", [pathOf(p)]); }, rmdir: function (p) { ask("rmdir", [pathOf(p)]); }, rm: function (p) { ask("remove", [pathOf(p)]); },
        rename: function (p, to) { ask("rename", [pathOf(p), pathOf(to)]); }, copyFile: function (p, to) { ask("copy", [pathOf(p), pathOf(to)]); }, realpath: function (p) { return pathOf(p); }};
    var fs = {constants: {F_OK: 0, R_OK: 4, W_OK: 2, X_OK: 1}, promises: {}, existsSync: function (p) { return !!ask("exists", [pathOf(p)]); }, exists: function (p, work) { var found = fs.existsSync(p); own.later(function () { work(found); }, 0); }, watch: function () { return {close: function () {}}; }};
    Object.keys(now).forEach(function (name) {
        fs[name + "Sync"] = now[name];
        fs.promises[name] = function () { var given = arguments; return new Promise(function (good) { good(now[name].apply(null, given)); }); };
        fs[name] = function () {
            var given = Array.prototype.slice.call(arguments), work = typeof given[given.length - 1] === "function" ? given.pop() : null, made = fs.promises[name].apply(null, given);
            if (!work) return made;
            made.then(function (v) { work(null, v); }, function (e) { work(e); });
        };
    });
    return fs;
})();
function Buffer_(v) { return Buffer_.from(v); }
Buffer_.prototype = Object.create(Uint8Array.prototype);
Buffer_.from = function (v, form) {
    form = String(form || "utf8").toLowerCase();
    var made = typeof v !== "string" ? v instanceof ArrayBuffer ? new Uint8Array(v) : Uint8Array.from(v) : form === "base64" ? Uint8Array.from(atob(v.replace(/-/g, "+").replace(/_/g, "/").replace(/[^A-Za-z0-9+\/]/g, "")), function (c) { return c.charCodeAt(0); })
        : form === "hex" ? Uint8Array.from(v.match(/../g) || [], function (c) { return parseInt(c, 16); }) : form === "latin1" || form === "binary" || form === "ascii" ? Uint8Array.from(v, function (c) { return c.charCodeAt(0); }) : new TextEncoder().encode(v);
    return Object.setPrototypeOf(made, Buffer_.prototype);
};
Buffer_.alloc = function (n) { return Buffer_.from(new Uint8Array(n)); }; Buffer_.isBuffer = function (v) { return v instanceof Buffer_; }; Buffer_.byteLength = function (v, form) { return Buffer_.from(v, form).length; };
Buffer_.concat = function (list) { var out = new Uint8Array(list.reduce(function (n, one) { return n + one.length; }, 0)), at = 0; list.forEach(function (one) { out.set(one, at); at += one.length; }); return Buffer_.from(out); };
Buffer_.prototype.toString = function (form) { form = String(form || "utf8").toLowerCase(); if (form === "hex") return Array.from(this, function (v) { return (v + 256).toString(16).slice(1); }).join(""); if (form === "utf8" || form === "utf-8") return new TextDecoder().decode(this); var out = ""; for (var i = 0; i < this.length; i += 8192) out += String.fromCharCode.apply(null, this.subarray(i, i + 8192)); return form === "base64" ? btoa(out) : out; };
Buffer_.prototype.slice = function (a, b) { return Buffer_.from(Uint8Array.prototype.slice.call(this, a, b)); };

var system = {platform: function () { return ABOUT.windows ? "win32" : "linux"; }, type: function () { return ABOUT.windows ? "Windows_NT" : "Linux"; }, arch: function () { return "x64"; }, release: function () { return "10.0.0"; }, homedir: function () { return ABOUT.places.documents; }, tmpdir: function () { return ABOUT.places.temp; }, EOL: ABOUT.windows ? "\r\n" : "\n",
    hostname: function () { return "computer"; }, userInfo: function () { return {username: "user", homedir: ABOUT.places.documents}; }, cpus: function () { return new Array(navigator.hardwareConcurrency || 4).fill({model: "", speed: 0}); }, totalmem: function () { return 8589934592; }, freemem: function () { return 4294967296; }, networkInterfaces: function () { return {}; }};
function missing(what) { return function () { throw new Error(what + " isn't available to panels here."); }; }

// a module beside the page: with its own folder for what it brings in itself
var modules = {}, builtin = {};
function requireFrom(folder) {
    return function (name) {
        name = String(name).replace(/^node:/, "");
        if (builtin[name]) return builtin[name].v || (builtin[name].v = builtin[name].make());
        if (path.isAbsolute(name)) name = "./" + path.relative(ABOUT.places.plugin + (folder ? "/" + folder : ""), name);
        var found = read(wish("module", [folder, name]));
        if (modules[found.path]) return modules[found.path].exports;
        var module = modules[found.path] = {exports: {}, id: found.path, filename: ABOUT.places.plugin + "/" + found.path, loaded: false}, there = found.path.replace(/\/?[^\/]*$/, "");
        if (/\.json$/i.test(found.path)) module.exports = JSON.parse(found.text);
        else new Function("module", "exports", "require", "__filename", "__dirname", found.text + "\n//# sourceURL=" + location.origin + "/" + found.path).call(module.exports, module, module.exports, requireFrom(there), module.filename, ABOUT.places.plugin + (there ? "/" + there : ""));
        module.loaded = true;
        return module.exports;
    };
}
builtin.path = {v: path}; builtin.fs = {v: files}; builtin["fs/promises"] = {v: files.promises}; builtin.os = {v: system}; builtin.events = {v: Events}; builtin.buffer = {v: {Buffer: Buffer_}};
builtin.url = {v: {URL: URL, URLSearchParams: URLSearchParams, parse: function (v) { var u = new URL(v, location.href); return {protocol: u.protocol, host: u.host, hostname: u.hostname, port: u.port, pathname: u.pathname, search: u.search, query: u.search.slice(1), hash: u.hash, href: u.href}; }, fileURLToPath: pathOf, pathToFileURL: function (p) { return new URL("file:///" + p); }}};
builtin.util = {v: {promisify: function (work) { return function () { var own = this, given = Array.prototype.slice.call(arguments); return new Promise(function (good, bad) { work.apply(own, given.concat(function (e, v) { if (e) bad(e); else good(v); })); }); }; }, inherits: function (a, b) { Object.setPrototypeOf(a.prototype, b.prototype); }, inspect: function (v) { return JSON.stringify(v); },
    format: function (text) { var given = Array.prototype.slice.call(arguments, 1); return String(text).replace(/%[sdj]/g, function () { return String(given.shift()); }); }, isArray: Array.isArray, TextEncoder: TextEncoder, TextDecoder: TextDecoder}};
builtin.timers = {v: {setTimeout: setTimeout.bind(window), setInterval: setInterval.bind(window), setImmediate: function (work) { return own.later(work, 0); }}}; builtin.crypto = {v: window.crypto}; builtin.process = {make: function () { return window.process; }};
builtin.child_process = {v: {exec: missing("Starting other programs"), execSync: missing("Starting other programs"), execFile: missing("Starting other programs"), spawn: missing("Starting other programs"), spawnSync: missing("Starting other programs"), fork: missing("Starting other programs")}};

// what a page says by itself
function question(name) { return function (text, value) { var found = read(wish("question", [name, text === undefined ? "" : String(text), value === undefined || value === null ? "" : String(value)])); return name === "prompt" ? found === undefined ? null : found : name === "confirm" ? !!found : undefined; }; }
window.alert = question("message"); window.confirm = question("confirm"); window.prompt = question("prompt");
function store(name) {                                  // (a page's own would be gone with the window)
    var kept = read(wish("store", [name])) || {}, late = 0;
    function save() { if (late) return; late = own.later(function () { late = 0; wishLater("store", [name, kept]); }, 200); }
    window.addEventListener("pagehide", function () { if (late) wish("store", [name, kept]); });
    var has = Object.prototype.hasOwnProperty, work = {getItem: function (key) { return has.call(kept, key) ? kept[key] : null; }, setItem: function (key, v) { kept[key] = String(v); save(); }, removeItem: function (key) { delete kept[key]; save(); }, clear: function () { kept = {}; save(); }, key: function (i) { var all = Object.keys(kept); return i < all.length ? all[i] : null; }};
    return new Proxy({}, {get: function (_t, key) { return key === "length" ? Object.keys(kept).length : has.call(work, key) ? work[key] : typeof key === "string" && has.call(kept, key) ? kept[key] : undefined; }, set: function (_t, key, v) { work.setItem(key, v); return true; }, deleteProperty: function (_t, key) { work.removeItem(key); return true; },
        has: function (_t, key) { return has.call(kept, key); }, ownKeys: function () { return Object.keys(kept); }, getOwnPropertyDescriptor: function (_t, key) { return has.call(kept, key) ? {configurable: true, enumerable: true, value: kept[key], writable: true} : undefined; }});
}
Object.defineProperty(window, "localStorage", {configurable: true, value: store("local")});
var clipboard = {writeText: function (text) { return windowDoes("copy", String(text)); }, readText: function () { return windowDoes("paste").then(function (v) { return v || ""; }); }, setContent: function (v) { return windowDoes("copy", String(v && (v["text/plain"] || v[Object.keys(v)[0]]) || v)); }, getContent: function () { return clipboard.readText().then(function (v) { return {"text/plain": v}; }); },
    write: function (v) { return v && v[0] && v[0].getType ? v[0].getType("text/plain").then(function (blob) { return blob.text(); }).then(clipboard.writeText) : clipboard.setContent(v); }, read: function () { return clipboard.getContent(); }, clearContent: function () { return windowDoes("copy", ""); }};
try { Object.defineProperty(navigator, "clipboard", {configurable: true, value: clipboard}); } catch (e) { console.warn(e); }

if (ABOUT.kind === "uxp") today(); else before();

// ============================================================= UXP
function today() {
    var bridge = {web: {modal: function (work, name, given) { return modal(function (context) { return work(given && given.suspendHistory ? context.hostControl : given); }, name); }}};
    ["methods", "make", "ask", "get", "set", "call", "log"].forEach(function (name) { bridge[name] = function () { return wish("b/" + name, Array.prototype.slice.call(arguments)); }; });
    bridge.has = function (h, key) { return JSON.parse(wish("b/has", [h, key])); };
    bridge.pixels = function (kind, text) { return wish("b/pixels", [kind, text]); }; bridge.taken = function () { return wish("b/taken", [], undefined, true); };
    bridge.put = function (kind, text, data) { return wish("b/put", [kind, text], data); }; bridge.writeBytes = function (file, data) { return wish("b/writeBytes", [file], data); };
    bridge.readBytes = function (file) { read(wish("files/stat", [file])); return wish("b/readBytes", [file], undefined, true); };
    bridge.windows = function () { return ABOUT.windows; }; bridge.stays = function () { return false; }; bridge.sleep = function () {}; bridge.prepared = function (text) { return text; };

    var inside = {Promise: Promise};
    var world = WORLD(bridge, inside);
    world.modern();
    var photoshop = inside.require("photoshop"), uxp = inside.require("uxp"), plain = world.plain, proxies = world.alive;

    // ---- one wish after the other, as one step of the history
    var deep = 0, stopping = [], context = null;
    async function modal(work, name, options) {
        if (!deep) read(await (await wishLater("begin", [String(name || options && options.commandName || "")])).text());
        deep++;
        if (!context) context = {isCancelled: false, onCancel: null, mode: "modal", uiMode: "never", reportProgress: function (d) { if (d && (d.value !== undefined || d.commandName)) wishLater("progress", [Number(d.value) || 0, String(d.commandName || "")]); }, hostControl: {
            suspendHistory: async function (o) { return {__id: 1, documentID: o && o.documentID}; }, resumeHistory: async function () {}, registerAutoCloseDocument: async function (id) { stopping.push(id); }, unregisterAutoCloseDocument: async function (id) { stopping = stopping.filter(function (one) { return one !== id; }); }}};
        try { return await work(context, options && options.descriptor); }
        finally {
            if (!--deep) {
                for (var id of stopping) safely(function () { var one = Array.from(photoshop.app.documents).find(function (d) { return d.id === id; }); return one && one.closeWithoutSaving(); });
                stopping = []; context = null;
                await wishLater("end");
            }
        }
    }
    told.cancel = function () { if (context) { context.isCancelled = true; if (typeof context.onCancel === "function") safely(context.onCancel); } };

    // ---- require("photoshop")
    var heard = listeners(), screen_ = listeners();
    function listen(names, work) { heard.add(Array.isArray(names) ? names.map(function (one) { return one && one.event || one; }) : null, typeof names === "function" ? names : work); windowDoes("listens"); return Promise.resolve(); }
    async function play(list, options) { list = typeof list === "string" ? JSON.parse(list) : list; var answer = read(await (await wishLater("b/ask", ["play", JSON.stringify([JSON.stringify(list)])])).text()); return proxies(answer); }
    var core = photoshop.core, action = photoshop.action;
    core.executeAsModal = function (work, options) { return modal(work, "", options); };
    core.isModal = function () { return deep > 0; };
    core.showAlert = function (v) { return Promise.resolve(alert(v && typeof v === "object" ? v.message : v)); };
    core.addNotificationListener = function (group, names, work) { if (group !== "UI" && group !== "OS") return listen(names, work); screen_.add(Array.isArray(names) ? names : null, typeof names === "function" ? names : work); return Promise.resolve(); };
    core.removeNotificationListener = function (_group, _names, work) { screen_.remove(null, work); heard.remove(null, work); return Promise.resolve(); };
    action.batchPlay = function (list, options) { return options && options.synchronousExecution ? read(wish("b/ask", ["play", JSON.stringify([JSON.stringify(list)])])) : play(list, options); };
    action.addNotificationListener = listen;
    action.removeNotificationListener = function (_names, work) { heard.remove(null, work); return Promise.resolve(); };
    told.event = function (name, data) { heard.tell(name, data || {}); };
    Object.defineProperty(photoshop.imaging, "encodeImageData", {value: async function (o) {
        var image = o.imageData, data = await image.getData(), w = image.width, h = image.height, n = image.components, c = document.createElement("canvas"); c.width = w; c.height = h;
        var on = c.getContext("2d"), to = on.createImageData(w, h), full = image.componentSize === 16 ? 32768 / 255 : image.componentSize === 32 ? 1 / 255 : 1;
        for (var i = 0; i < w * h; i++) { for (var k = 0; k < 3; k++) to.data[i * 4 + k] = data[i * n + (n < 3 ? 0 : k)] / full; to.data[i * 4 + 3] = n === 4 ? data[i * n + 3] / full : 255; }
        on.putImageData(to, 0, 0);
        var flat = document.createElement("canvas"); flat.width = w; flat.height = h; var f = flat.getContext("2d"); f.fillStyle = "#fff"; f.fillRect(0, 0, w, h); f.drawImage(c, 0, 0);
        var text = flat.toDataURL("image/jpeg", .9).split(",")[1];
        return o.base64 === false ? Array.from(atob(text), function (one) { return one.charCodeAt(0); }) : text;
    }});

    // ---- require("uxp")
    var setup = null, roots = {}, made = {}, shown = null, ready = false, waiting = [];
    uxp.entrypoints = {setup: function (o) { if (setup) throw new Error("entrypoints.setup() was called twice."); setup = o || {}; }, getPanel: function (id) { return panelOf(id); }, getCommand: function (id) { return setup && setup.commands && setup.commands[id]; }};
    uxp.shell = {openExternal: function (url) { return windowDoes("web", String(url)).then(function () { return ""; }); }, openPath: function (p) { return windowDoes("folder", pathOf(p)).then(function () { return ""; }); }};
    uxp.clipboard = clipboard; uxp.versions = {uxp: "uxp-8.0.2", plugin: ABOUT.version}; uxp.host = {name: "photoshop", version: "26.0.0", uiLocale: ABOUT.language};
    uxp.pluginManager = {plugins: new Set([{id: ABOUT.id, name: ABOUT.name, version: ABOUT.version, enabled: true, manifest: {}}])}; uxp.script = undefined;
    uxp.os = {platform: function () { return ABOUT.windows ? "win10" : "linux"; }, arch: system.arch, release: system.release, homedir: system.homedir, cpus: system.cpus, totalmem: system.totalmem, freemem: system.freemem};
    uxp.userInfo = {userId: function () { return "0"; }}; uxp.xmp = {XMPMeta: inside.XMPMeta, XMPConst: inside.XMPConst};
    uxp.storage.secureStorage = (function () { var all = null; function there() { return all || (all = store("secure")); } return {getItem: function (key) { var v = there().getItem(key); return Promise.resolve(v === null ? null : Uint8Array.from(atob(v), function (c) { return c.charCodeAt(0); })); }, setItem: function (key, v) { var text = ""; bytesOf(v).forEach(function (c) { text += String.fromCharCode(c); }); there().setItem(key, btoa(text)); return Promise.resolve(); },
        removeItem: function (key) { there().removeItem(key); return Promise.resolve(); }, clear: function () { there().clear(); return Promise.resolve(); }, key: function (i) { return there().key(i); }, get length() { return there().length; }}; })();
    var filesThere = uxp.storage.localFileSystem, makeUrl = filesThere.getEntryWithUrl;
    filesThere.getEntryWithUrl = function (url) { return makeUrl(pathOf(url)); }; var makeNew = filesThere.createEntryWithUrl; filesThere.createEntryWithUrl = function (url, o) { return makeNew(pathOf(url), o); };
    builtin.photoshop = {v: photoshop}; builtin.uxp = {v: uxp}; builtin.os = {v: uxp.os}; builtin.application = {v: {}}; builtin.scenegraph = {make: missing("Adobe XD")};
    Object.defineProperty(window, "require", {configurable: true, writable: true, value: requireFrom(ABOUT.beside)});
    Object.defineProperty(window, "ImageBlob", {value: class ImageBlob extends Blob {          // (texels as they are, for an <img>)
        constructor(data, o) {
            o = o || {};
            var w = o.width, h = o.height, n = o.components || (o.hasAlpha || /RGBA/.test(o.pixelFormat || "") ? 4 : Math.round(data.byteLength / w / h) || 4), from = bytesOf(data), out = new Uint8Array(122 + w * h * 4), head = new DataView(out.buffer);
            [[0, 0x4d42, 2], [2, out.length, 4], [10, 122, 4], [14, 108, 4], [18, w, 4], [22, -h, 4], [26, 1, 2], [28, 32, 2], [30, 3, 4], [34, w * h * 4, 4], [54, 0xff0000, 4], [58, 0xff00, 4], [62, 0xff, 4], [66, 0xff000000, 4], [70, 0x73524742, 4]].forEach(function (one) { if (one[2] === 2) head.setUint16(one[0], one[1], true); else head.setInt32(one[0], one[1] | 0, true); });
            for (var i = 0, a = 0, b = 122; i < w * h; i++, a += n, b += 4) { out[b + 2] = from[a]; out[b + 1] = from[a + (n > 2 ? 1 : 0)]; out[b] = from[a + (n > 2 ? 2 : 0)]; out[b + 3] = n === 4 ? from[a + 3] : n === 2 ? from[a + 1] : 255; }
            super([out], {type: "image/bmp"});
        }
    }});
    document.theme = {getCurrent: function () { return ABOUT.theme; }, onUpdated: {addListener: function (work) { screen_.add(["theme"], function () { work(ABOUT.theme); }); }, removeListener: function () {}}};

    // ---- windows of its own: a <dialog> gets a real one, and gives what it was closed with
    function showDialog(o) {
        var one = this, options = o && o.uxp ? o.uxp : o || {}, size = options.size || {};
        return new Promise(function (good) {
            var before = document.activeElement;
            one.__closed = function (v) { one.__closed = null; one.classList.remove("skin-maker-alone"); document.documentElement.classList.remove("skin-maker-dialog"); native_.close.call(one); windowDoes("dialog", false); if (before && before.focus) before.focus(); good(v); };
            if (!one.isConnected) document.body.appendChild(one);
            document.documentElement.classList.add("skin-maker-dialog"); one.classList.add("skin-maker-alone");
            native_.showModal.call(one);
            one.oncancel = function (event) { event.preventDefault(); one.close("reasonCanceled"); };
            own.later(function () { windowDoes("dialog", true, String(options.title || one.getAttribute("title") || ABOUT.name), Number(size.width) || Math.ceil(one.scrollWidth) || 300, Number(size.height) || Math.ceil(one.scrollHeight) || 200, options.resize || "none"); }, 0);
        });
    }
    var native_ = {showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close};
    HTMLDialogElement.prototype.uxpShowModal = HTMLDialogElement.prototype.showModal = HTMLDialogElement.prototype.show = showDialog;
    HTMLDialogElement.prototype.close = function (v) { if (v !== undefined) this.returnValue = v; if (this.__closed) { var event = new Event("close"); this.dispatchEvent(event); this.__closed(v === undefined ? "" : v); } };
    told.closeDialog = function () { var all = document.querySelectorAll("dialog.skin-maker-alone"), last = all[all.length - 1]; if (last) { var event = new Event("cancel", {cancelable: true}); last.dispatchEvent(event); if (last.__closed) last.close("reasonCanceled"); } };

    // ---- its panels and commands
    function panelOf(id) { var all = setup && setup.panels || {}; return all[id]; }
    function exported() { var m = window.module && window.module.exports; if (!setup && m && (m.panels || m.commands)) setup = m; }
    function menusOf(id) { var p = panelOf(id), list = p && p.menuItems; list = typeof list === "function" ? list() : list; return (list || []).map(function row(one) { return typeof one === "string" ? {id: one, label: one} : {id: one.id, label: one.label === undefined ? one.id : one.label, enabled: one.enabled !== false && one.isEnabled !== false, checked: !!(one.checked || one.isChecked), items: (one.submenu || one.items || []).map(row)}; }); }
    function start() {
        if (ready) return;
        ready = true;
        exported();
        if (setup && setup.plugin) { var p = setup.plugin, create = typeof p === "function" ? p : p.create; if (create) safely(function () { return create.call(p); }); }
        waiting.splice(0).forEach(function (work) { work(); });
        wishLater("window", ["ready", []]);
    }
    window.addEventListener("load", function () { own.later(start, 0); });
    told.show = function (id) {
        if (!ready) { waiting.push(function () { told.show(id); }); return; }
        var p = panelOf(id), old = shown;
        if (old !== null && old !== id) { var q = panelOf(old); if (q && q.hide) safely(function () { return q.hide(roots[old], {}); }); }
        shown = id;
        if (!p) { document.querySelectorAll("uxp-panel").forEach(function (one) { one.style.display = one.getAttribute("panelid") === id || !id ? "" : "none"; }); return; }
        if (!roots[id]) {
            var root = Array.from(document.querySelectorAll("uxp-panel")).find(function (one) { return one.getAttribute("panelid") === id; }), lone = Object.keys(setup.panels).length === 1;
            if (!root) { root = document.createElement("uxp-panel"); root.setAttribute("panelid", id); if (!lone) document.body.appendChild(root); else document.body.insertBefore(root, document.body.firstChild); }
            roots[id] = root;
            if (typeof p === "function") safely(function () { return p(root); });
            else if (p.create) safely(function () { return p.create(root, {}); });
        }
        document.querySelectorAll("uxp-panel").forEach(function (one) { one.style.display = one === roots[id] ? "" : "none"; });
        if (typeof p !== "function" && p.show) safely(function () { return p.show.length && p.create === undefined && !setup.plugin && window.module && setup === window.module.exports ? p.show({node: roots[id]}) : p.show(roots[id], {}); });
        safely(function () { windowDoes("menu", id, menusOf(id)); });
    };
    told.hide = function () { var p = shown !== null && panelOf(shown); if (p && p.hide) safely(function () { return p.hide(roots[shown], {}); }); shown = null; };
    told.menu = function (id) { var p = panelOf(shown); if (p && p.invokeMenu) safely(function () { return p.invokeMenu(id); }); else if (p) safely(function () { var one = (p.menuItems || []).find(function (x) { return x.id === id; }); return one && one.oninvoke && one.oninvoke(); }); safely(function () { windowDoes("menu", shown, menusOf(shown)); }); };
    told.run = function (id) {
        if (!ready) { waiting.push(function () { told.run(id); }); return; }
        var c = setup && setup.commands && setup.commands[id], m = window.module && window.module.exports;
        if (c === undefined && m) c = m[id] || m.commands && m.commands[id];
        if (c && typeof c !== "function") c = c.run || c.invoke;
        if (typeof c !== "function") { wishLater("window", ["nothing", [id]]); return; }
        Promise.resolve().then(function () { return c({}, {}); }).catch(function (e) { console.error(e); wishLater("window", ["failed", [String(e && e.message || e)]]); });
    };
    told.size = function () { screen_.tell("panelResized", {}); };
    window.module = {exports: {}}; window.exports = window.module.exports;
    inside.onunhandled = 0;
    window.addEventListener("unhandledrejection", function (event) { wishLater("window", ["failed", [String(event.reason && event.reason.message || event.reason)]]); });
    window.addEventListener("error", function (event) { if (event.message) wishLater("window", ["failed", [event.message + (event.lineno ? " (" + String(event.filename).split("/").pop() + ", line " + event.lineno + ")" : "")]]); });
    if (!ABOUT.ownControls) controls();
}

// ============================================================= CEP
function before() {
    var heard = {}, extension = ABOUT.extension;
    function call(work, v) { if (typeof work === "function") own.later(function () { work(v); }, 0); }
    window.__adobe_cep__ = {
        evalScript: function (text, work) { wishLater("script", [String(text)]).then(function (r) { return r.text(); }).then(function (v) { if (typeof work === "function") work(v); }); }, getHostEnvironment: function () { return JSON.stringify(ABOUT.host); }, getExtensions: function (ids) { return JSON.stringify(ABOUT.extensions.filter(function (one) { return !ids || !ids.length || ids.indexOf(one.id) >= 0; })); }, getNetworkPreferences: function () { return "{}"; },
        getExtensionId: function () { return extension; }, getSystemPath: function (name) { return "file:///" + encodeURI(read(wish("files/place", [name])) || "").replace(/^\//, ""); }, getScaleFactor: function () { return window.devicePixelRatio; }, getMonitorScaleFactor: function () { return window.devicePixelRatio; }, setScaleFactorChangedHandler: function () {}, getCurrentApiVersion: function () { return JSON.stringify({major: 11, minor: 2, micro: 0}); }, getCurrentImsUserId: function () { return ""; },
        addEventListener: function (name, work) { (heard[name] = heard[name] || []).push(work); if (/^document|Photoshop/.test(name)) windowDoes("listens"); }, removeEventListener: function (name, work) { heard[name] = (heard[name] || []).filter(function (one) { return one !== work; }); }, dispatchEvent: function (event) { wishLater("send", [{type: event.type, scope: event.scope || "APPLICATION", appId: event.appId || "PHXS", extensionId: event.extensionId || extension, data: event.data}]); return true; },
        closeExtension: function () { windowDoes("close"); }, requestOpenExtension: function (id, _params) { windowDoes("open", id); }, resizeContent: function (w, h) { windowDoes("size", w, h); }, setWindowTitle: function (text) { windowDoes("title", String(text)); }, getWindowTitle: function () { return ABOUT.name; }, registerInvalidCertificateCallback: function () {}, registerKeyEventsInterest: function () {}, analyticsLogging: function () {},
        invokeSync: function (name, data) { if (name === "setPanelFlyoutMenu" || name === "setContextMenu") { var menu = new DOMParser().parseFromString(String(data), "text/xml").documentElement; windowDoes("menu", "", (function rows(one) { return Array.from(one.children).map(function (x) { return {id: x.getAttribute("Id") || "", label: x.getAttribute("Label") || "", enabled: x.getAttribute("Enabled") !== "false", checked: x.getAttribute("Checked") === "true", items: rows(x)}; }); })(menu)); } return ""; }, invokeAsync: function (name, data, work) { window.__adobe_cep__.invokeSync(name, data); call(work, ""); },
        showOpenDialog: function () { return JSON.stringify(window.cep.fs.showOpenDialog.apply(null, arguments)); }, initResourceBundle: function () { return "{}"; }, dumpInstallationInfo: function () { return "{}"; }, loadSnapshot: function () {}, imsConnect: function () { return ""; }
    };
    told.event = function (name, data, more) {
        var event = Object.assign({type: name, scope: "APPLICATION", appId: "PHXS", extensionId: extension, data: data}, more || {});
        (heard[name] || []).slice().forEach(function (work) { safely(function () { return typeof work === "function" ? work(event) : work.handleEvent(event); }); });
    };
    told.menu = function (id) { told.event("com.adobe.csxs.events.flyoutMenuClicked", {menuId: id, menuName: id}); };
    told.show = function () { told.event("com.adobe.csxs.events.WindowVisibilityChanged", "true"); }; told.hide = function () { told.event("com.adobe.csxs.events.WindowVisibilityChanged", "false"); }; told.size = told.cancel = told.closeDialog = function () {};

    function result(work) { try { return {err: 0, data: work()}; } catch (e) { return {err: e.errno || 1, data: ""}; } }
    var encoding = {UTF8: "UTF-8", Base64: "Base64"};
    function pick(name) { return function (many, folder, title, start, kinds) { return result(function () { var found = read(wish("question", [folder ? "folder" : name === "save" ? "save" : many ? "files" : "file", String(title || ""), "", (kinds || []).map(function (one) { return "*." + String(one).replace(/^\*?\./, ""); })])); return name === "save" ? found || "" : !found ? [] : Array.isArray(found) ? found : [found]; }); }; }
    var open = pick("open"), save = pick("save");
    window.cep = {encoding: {UTF8: encoding.UTF8, Base64: encoding.Base64, convertion: {utf8_to_b64: function (v) { return Buffer_.from(v).toString("base64"); }, b64_to_utf8: function (v) { return Buffer_.from(v, "base64").toString(); }, binary_to_b64: btoa, b64_to_binary: atob, ascii_to_b64: btoa, b64_to_ascii: atob}},
        fs: {NO_ERROR: 0, ERR_UNKNOWN: 1, ERR_INVALID_PARAMS: 2, ERR_NOT_FOUND: 3, ERR_CANT_READ: 4, ERR_UNSUPPORTED_ENCODING: 5, ERR_CANT_WRITE: 6, ERR_OUT_OF_SPACE: 7, ERR_NOT_FILE: 8, ERR_NOT_DIRECTORY: 9, ERR_FILE_EXISTS: 10,
            showOpenDialog: open, showOpenDialogEx: open, showSaveDialogEx: function (title, start, kinds) { return save(false, false, title, start, kinds); }, readdir: function (p) { return result(function () { return files.readdirSync(p); }); }, makedir: function (p) { return result(function () { return files.mkdirSync(p, {recursive: true}); }); }, rename: function (p, to) { return result(function () { return files.renameSync(p, to); }); },
            stat: function (p) { return result(function () { return files.statSync(p); }); }, readFile: function (p, form) { return result(function () { return files.readFileSync(p, form === encoding.Base64 ? "base64" : "utf8"); }); }, writeFile: function (p, data, form) { return result(function () { files.writeFileSync(p, form === encoding.Base64 ? Buffer_.from(data, "base64") : data); }); }, deleteFile: function (p) { return result(function () { files.unlinkSync(p); }); }, chmod: function () { return {err: 0}; }},
        process: {createProcess: function () { return {err: 1, data: -1}; }, stdout: function () { return {err: 1}; }, stderr: function () { return {err: 1}; }, onquit: function () {}, isRunning: function () { return {err: 0, data: false}; }, terminate: function () { return {err: 0}; }}, util: {openURLInDefaultBrowser: function (url) { windowDoes("web", String(url)); return {err: 0}; }, DEFAULT_CHANGE_PERMISSION: 0, registerExtensionUnloadCallback: function (work) { window.addEventListener("pagehide", work); return {err: 0}; }, storeCustomData: function () { return {err: 0}; }}};
    window.process = Object.assign(new Events(), {platform: system.platform(), arch: "x64", env: {HOME: ABOUT.places.documents, USERPROFILE: ABOUT.places.documents, APPDATA: ABOUT.places.data, TEMP: ABOUT.places.temp}, version: "v17.7.1", versions: {node: "17.7.1", chrome: "99.0.0"}, argv: [], cwd: function () { return ABOUT.places.plugin; }, nextTick: function (work) { var given = Array.prototype.slice.call(arguments, 1); queueMicrotask(function () { work.apply(null, given); }); }, exit: function () { windowDoes("close"); }, uptime: function () { return performance.now() / 1000; }, hrtime: function () { var t = performance.now(); return [Math.floor(t / 1000), Math.floor(t % 1000 * 1e6)]; }, memoryUsage: function () { return {heapUsed: 0}; }});
    if (ABOUT.node) { window.require = requireFrom(ABOUT.beside); window.Buffer = Buffer_; window.__dirname = ABOUT.places.plugin + (ABOUT.beside ? "/" + ABOUT.beside : ""); window.__filename = ABOUT.places.plugin + "/" + ABOUT.page; if (!ABOUT.mixed) window.global = window; }
    window.cep_node = {require: requireFrom(ABOUT.beside), process: window.process, Buffer: Buffer_, global: window, __dirname: ABOUT.places.plugin};
    window.addEventListener("error", function (event) { if (event.message) wishLater("window", ["failed", [event.message + (event.lineno ? " (" + String(event.filename).split("/").pop() + ", line " + event.lineno + ")" : "")]]); });
    window.addEventListener("load", function () { wishLater("window", ["ready", []]); });
}

// ============================================================= Adobe's controls, which UXP has built in
function controls() {
    var define = customElements.define.bind(customElements);
    customElements.define = function (name, kind, o) { if (customElements.get(name) && name.slice(0, 3) === "sp-") return; define(name, kind, o); };     // (a plugin that brings its own)
    var LOOK = ":host{display:inline-block;box-sizing:border-box;font:inherit;color:inherit}:host([hidden]){display:none!important}:host([disabled]){opacity:.45;pointer-events:none}*{box-sizing:border-box}button,input,textarea,select{font:inherit;color:inherit;outline:none}";
    function element(name, look, inside, work) {
        class One extends HTMLElement {
            constructor() { super(); var root = this.attachShadow({mode: "open"}); root.innerHTML = "<style>" + LOOK + look + "</style>" + inside; this.$ = root.querySelector(".it"); if (work.made) work.made.call(this, root); }
            connectedCallback() { if (work.there) work.there.call(this); }
            attributeChangedCallback(key, old, v) { if (old !== v && work.changed) work.changed.call(this, key, v); }
            static get observedAttributes() { return work.keys || []; }
        }
        (work.flags || []).concat("disabled").forEach(function (key) { Object.defineProperty(One.prototype, key, {configurable: true, get: function () { return this.hasAttribute(key); }, set: function (v) { if (v) this.setAttribute(key, ""); else this.removeAttribute(key); }}); });
        (work.texts || []).forEach(function (key) { Object.defineProperty(One.prototype, key, {configurable: true, get: function () { return this.getAttribute(key) || ""; }, set: function (v) { if (v === null || v === undefined) this.removeAttribute(key); else this.setAttribute(key, v); }}); });
        Object.defineProperties(One.prototype, work.own ? Object.getOwnPropertyDescriptors(work.own) : {});
        define(name, One);
    }
    function says(one, name) { one.dispatchEvent(new Event(name, {bubbles: true, composed: true})); }
    function pressable(root) { var own = this; root.addEventListener("click", function (event) { if (own.disabled) { event.stopImmediatePropagation(); event.preventDefault(); } }, true); }
    var focus = function () { if (!this.hasAttribute("tabindex")) this.setAttribute("tabindex", "0"); if (!this.__keys) { this.__keys = 1; this.addEventListener("keydown", function (event) { if ((event.key === "Enter" || event.key === " ") && event.target === this) { event.preventDefault(); this.click(); } }); } };
    element("sp-button", ":host{cursor:pointer;vertical-align:middle;height:28px;border-radius:14px;border:2px solid var(--line);padding:0 14px;font-weight:600;white-space:nowrap;background:transparent}:host(:not([variant])),:host([variant=cta]),:host([variant=accent]){background:var(--accent);border-color:var(--accent);color:#fff}:host([variant=warning]),:host([variant=negative]){background:#d7373f;border-color:#d7373f;color:#fff}:host([quiet]){background:transparent;border-color:transparent;color:inherit}:host(:hover){filter:brightness(1.15)}:host(:focus-visible){outline:2px solid var(--accent);outline-offset:2px}.it{display:flex;align-items:center;justify-content:center;gap:6px;height:100%}",
        "<span class=it><slot name=icon></slot><slot></slot></span>", {made: pressable, there: focus, flags: ["quiet"], texts: ["variant"]});
    element("sp-action-button", ":host{cursor:pointer;vertical-align:middle;min-height:28px;min-width:28px;border-radius:4px;border:1px solid var(--line);padding:0 8px;background:var(--field)}:host([quiet]){background:transparent;border-color:transparent}:host([selected]){background:var(--accent);color:#fff}:host(:hover){filter:brightness(1.2)}:host(:focus-visible){outline:2px solid var(--accent)}.it{display:flex;align-items:center;justify-content:center;gap:6px;min-height:26px}",
        "<span class=it><slot name=icon></slot><slot></slot></span>", {made: pressable, there: focus, flags: ["quiet", "selected"]});
    element("sp-link", ":host{cursor:pointer;color:var(--link);text-decoration:underline;display:inline}", "<slot></slot>", {texts: ["href"], there: function () { focus.call(this); var own = this; if (!this.__web) { this.__web = 1; this.addEventListener("click", function () { if (own.getAttribute("href")) windowDoes("web", own.getAttribute("href")); }); } }});
    element("sp-checkbox", ":host{cursor:pointer}label{display:inline-flex;align-items:center;gap:7px;cursor:inherit;min-height:24px}input{accent-color:var(--accent);width:14px;height:14px;margin:0}", "<label><input class=it type=checkbox><slot></slot></label>", {keys: ["checked", "disabled", "indeterminate"], flags: ["invalid"],
        made: function () { var own = this; this.$.addEventListener("change", function (event) { event.stopPropagation(); own.toggleAttribute("checked", own.$.checked); says(own, "input"); says(own, "change"); }); }, changed: function (key) { this.$[key] = this.hasAttribute(key); }, own: {get checked() { return this.$.checked; }, set checked(v) { this.$.checked = !!v; this.toggleAttribute("checked", !!v); }, get indeterminate() { return this.$.indeterminate; }, set indeterminate(v) { this.$.indeterminate = !!v; }, get value() { return this.getAttribute("value") || (this.$.checked ? "on" : ""); }, set value(v) { this.setAttribute("value", v); }}});
    element("sp-switch", ":host{cursor:pointer}label{display:inline-flex;align-items:center;gap:7px;cursor:inherit}input{appearance:none;width:26px;height:14px;border-radius:7px;background:var(--line);position:relative;margin:0}input:checked{background:var(--accent)}input::after{content:'';position:absolute;left:2px;top:2px;width:10px;height:10px;border-radius:5px;background:#fff}input:checked::after{left:14px}", "<label><input class=it type=checkbox><slot></slot></label>", {keys: ["checked", "disabled"],
        made: function () { var own = this; this.$.addEventListener("change", function (event) { event.stopPropagation(); own.toggleAttribute("checked", own.$.checked); says(own, "input"); says(own, "change"); }); }, changed: function (key) { this.$[key] = this.hasAttribute(key); }, own: {get checked() { return this.$.checked; }, set checked(v) { this.$.checked = !!v; this.toggleAttribute("checked", !!v); }}});
    element("sp-radio", ":host{cursor:pointer;display:block}label{display:inline-flex;align-items:center;gap:7px;cursor:inherit;min-height:24px}input{accent-color:var(--accent);width:14px;height:14px;margin:0}", "<label><input class=it type=radio><slot></slot></label>", {keys: ["checked", "disabled"], texts: ["value"], there: function () { var group = this.closest("sp-radio-group"); if (group && !group.__set && group.getAttribute("selected") === this.value) this.checked = true; },
        made: function () { var own = this; this.$.addEventListener("change", function (event) { event.stopPropagation(); own.checked = true; says(own.closest("sp-radio-group") || own, "input"); says(own.closest("sp-radio-group") || own, "change"); }); }, changed: function (key) { if (key === "checked" && this.hasAttribute("checked")) this.checked = true; else this.$[key] = this.hasAttribute(key); },
        own: {get checked() { return this.$.checked; }, set checked(v) { var own = this, group = this.closest("sp-radio-group"); if (v && group) group.querySelectorAll("sp-radio").forEach(function (one) { if (one !== own && one.$) { one.$.checked = false; one.removeAttribute("checked"); } }); this.$.checked = !!v; if (v !== this.hasAttribute("checked")) this.toggleAttribute("checked", !!v); }}});
    element("sp-radio-group", ":host{display:flex;flex-direction:column}:host([column]){flex-direction:column}", "<slot name=label></slot><slot></slot>", {texts: ["name"],
        own: {get selected() { var one = Array.from(this.querySelectorAll("sp-radio")).find(function (x) { return x.checked; }); return one ? one.value : undefined; }, set selected(v) { this.__set = true; this.querySelectorAll("sp-radio").forEach(function (one) { if (one.value === String(v)) one.checked = true; }); }, get value() { return this.selected; }, set value(v) { this.selected = v; }}});
    var FIELD = "input,textarea,select{width:100%;height:28px;border-radius:4px;border:1px solid var(--line);background:var(--field);padding:0 8px}input:focus,textarea:focus,select:focus{border-color:var(--accent)}:host([invalid]) .it{border-color:#d7373f}:host([quiet]) .it{background:transparent;border-width:0 0 1px;border-radius:0}";
    function texts(name, look, inside) {
        element(name, ":host{display:inline-flex;flex-direction:column;gap:3px;width:200px}" + FIELD + look, "<slot name=label></slot>" + inside, {keys: ["value", "placeholder", "type", "maxlength", "readonly", "disabled", "min", "max", "step"], texts: ["placeholder", "type", "name"], flags: ["quiet", "invalid", "valid", "readonly", "required"],
            made: function () { var own = this; this.$.addEventListener("input", function (event) { event.stopPropagation(); says(own, "input"); }); this.$.addEventListener("change", function (event) { event.stopPropagation(); says(own, "change"); }); },
            changed: function (key, v) { if (key === "value") this.$.value = v === null ? "" : v; else if (key === "type" && v === "search") this.$.setAttribute("type", "text"); else if (v === null) this.$.removeAttribute(key); else this.$.setAttribute(key, v); }, own: {get value() { return this.$.value; }, set value(v) { this.$.value = v === null || v === undefined ? "" : v; }, focus: function () { this.$.focus(); }, blur: function () { this.$.blur(); }, select: function () { this.$.select(); }, get selectionStart() { return this.$.selectionStart; }, get selectionEnd() { return this.$.selectionEnd; }, setSelectionRange: function (a, b) { this.$.setSelectionRange(a, b); }}});
    }
    texts("sp-textfield", "", "<input class=it>"); texts("sp-search", "", "<input class=it>"); texts("sp-number-field", ":host{width:90px}", "<input class=it type=number>"); texts("sp-textarea", "textarea{height:70px;padding:6px 8px;resize:vertical}", "<textarea class=it></textarea>");
    element("sp-slider", ":host{display:block;min-width:80px}.top{display:flex;justify-content:space-between;gap:8px;min-height:18px}input{width:100%;accent-color:var(--accent);margin:2px 0}", "<div class=top><slot name=label></slot><span class=number></span></div><input class=it type=range>", {keys: ["min", "max", "step", "value", "value-label", "show-value", "disabled"], flags: ["show-value"],
        made: function (root) { var own = this; this.number = root.querySelector(".number"); this.$.step = 1; this.tell = function () { own.number.textContent = own.getAttribute("show-value") === "false" ? "" : own.$.value + (own.getAttribute("value-label") || ""); }; this.$.addEventListener("input", function (event) { event.stopPropagation(); own.tell(); says(own, "input"); }); this.$.addEventListener("change", function (event) { event.stopPropagation(); says(own, "change"); }); },
        there: function () { this.tell(); }, changed: function (key, v) { if (key === "disabled") this.$.disabled = v !== null; else if (/^(min|max|step|value)$/.test(key) && v !== null) { this.$[key] = v; if (key !== "value" && this.hasAttribute("value") && !this.__set) this.$.value = this.getAttribute("value"); } this.tell(); }, own: {get value() { return Number(this.$.value); }, set value(v) { this.__set = true; this.$.value = v; this.tell(); }, get min() { return Number(this.$.min || 0); }, set min(v) { this.setAttribute("min", v); }, get max() { return Number(this.$.max || 100); }, set max(v) { this.setAttribute("max", v); }, get step() { return Number(this.$.step || 1); }, set step(v) { this.setAttribute("step", v); }}});
    function rows(one) { return Array.from(one.querySelectorAll("sp-menu-item")); }
    function picker(name) {
        element(name, ":host{min-width:120px;vertical-align:middle}" + FIELD, "<slot name=label></slot><select class=it></select><div hidden><slot></slot></div>", {keys: ["disabled", "placeholder"], texts: ["placeholder"], flags: ["quiet", "invalid"],
            made: function () { var own = this; own.fill = function () { var at = own.__at === undefined ? rows(own).findIndex(function (x) { return x.hasAttribute("selected"); }) : own.__at, all = rows(own); own.$.textContent = ""; var none = document.createElement("option"); none.hidden = true; none.textContent = own.getAttribute("placeholder") || ""; own.$.appendChild(none);
                    all.forEach(function (x) { var o = document.createElement("option"); o.textContent = x.textContent.trim(); o.disabled = x.hasAttribute("disabled"); own.$.appendChild(o); }); own.$.selectedIndex = Math.min(at, all.length - 1) + 1; };
                own.$.addEventListener("change", function (event) { event.stopPropagation(); own.__at = own.$.selectedIndex - 1; rows(own).forEach(function (x, i) { x.toggleAttribute("selected", i === own.__at); }); says(own, "input"); says(own, "change"); }); new MutationObserver(function () { own.fill(); }).observe(own, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["disabled", "selected", "value"]}); },
            there: function () { this.fill(); }, changed: function (key, v) { if (key === "disabled") this.$.disabled = v !== null; else this.fill(); }, own: {get selectedIndex() { this.fill(); return this.$.selectedIndex - 1; }, set selectedIndex(v) { this.__at = Number(v); rows(this).forEach(function (x, i) { x.toggleAttribute("selected", i === Number(v)); }); this.fill(); }, get options() { return rows(this); }, get selectedOptions() { var one = rows(this)[this.selectedIndex]; return one ? [one] : []; }, get value() { var one = this.selectedOptions[0]; return one ? one.value : ""; }, set value(v) { this.selectedIndex = rows(this).findIndex(function (x) { return x.value === String(v); }); }}});
    }
    picker("sp-picker"); picker("sp-dropdown");
    element("sp-menu", ":host{display:block}", "<slot name=options></slot><slot></slot>", {own: {get options() { return rows(this); }, get selectedIndex() { return rows(this).findIndex(function (x) { return x.hasAttribute("selected"); }); }, set selectedIndex(v) { rows(this).forEach(function (x, i) { x.toggleAttribute("selected", i === Number(v)); }); }, get value() { var one = rows(this)[this.selectedIndex]; return one ? one.value : ""; }}});
    element("sp-menu-item", ":host{display:block;cursor:pointer;padding:5px 10px;border-radius:3px}:host(:hover){background:var(--hover)}:host([selected]){font-weight:600}", "<slot name=icon></slot><slot></slot>", {flags: ["selected"], made: function () { var own = this; this.addEventListener("click", function () { var menu = own.parentElement && own.parentElement.closest("sp-menu"); if (menu && !menu.closest("sp-picker,sp-dropdown")) { rows(menu).forEach(function (x) { x.toggleAttribute("selected", x === own); }); says(menu, "change"); } }); }, own: {get value() { return this.hasAttribute("value") ? this.getAttribute("value") : this.textContent.trim(); }, set value(v) { this.setAttribute("value", v); }}});
    element("sp-menu-divider", ":host{display:block;height:1px;background:var(--line);margin:4px 0}", "", {}); element("sp-divider", ":host{display:block;height:1px;background:var(--line);margin:8px 0}:host([size=medium]),:host([size=m]){height:2px}:host([size=large]),:host([size=l]){height:4px}", "", {texts: ["size"]});
    element("sp-label", ":host{display:inline-block;opacity:.8}", "<slot></slot>", {texts: ["size"]}); element("sp-field-label", ":host{display:inline-block;opacity:.8}", "<slot></slot>", {}); element("sp-heading", ":host{display:block;font-size:16px;font-weight:700;margin:6px 0}:host([size^=XS]){font-size:12px}:host([size=S]){font-size:14px}:host([size=L]){font-size:20px}:host([size^=XL]){font-size:24px}", "<slot></slot>", {texts: ["size"]});
    element("sp-body", ":host{display:block;margin:4px 0}:host([size=XS]){font-size:11px}:host([size=L]){font-size:15px}", "<slot></slot>", {texts: ["size"]}); element("sp-detail", ":host{display:block;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.06em}", "<slot></slot>", {texts: ["size"]});
    element("sp-progressbar", ":host{display:block;min-width:80px}.bar{height:4px;border-radius:2px;background:var(--line);overflow:hidden;margin-top:4px}.it{height:100%;width:0;background:var(--accent)}", "<slot name=label></slot><slot></slot><div class=bar><div class=it></div></div>", {keys: ["value", "max"], changed: function () { this.$.style.width = Math.min(100, 100 * (Number(this.getAttribute("value")) || 0) / (Number(this.getAttribute("max")) || 100)) + "%"; }, own: {get value() { return Number(this.getAttribute("value")) || 0; }, set value(v) { this.setAttribute("value", v); }, get max() { return Number(this.getAttribute("max")) || 100; }, set max(v) { this.setAttribute("max", v); }}});
    element("sp-progress-circle", ":host{width:24px;height:24px;border-radius:50%;border:3px solid var(--line);border-top-color:var(--accent);animation:t 1s linear infinite}@keyframes t{to{transform:rotate(360deg)}}", "", {}); element("sp-tooltip", ":host{display:block;font-size:11px;padding:4px 8px;border-radius:4px;background:var(--hover)}", "<slot></slot>", {});
    element("sp-action-group", ":host{display:flex;flex-wrap:wrap;gap:6px}:host([vertical]){flex-direction:column}", "<slot></slot>", {}); element("sp-button-group", ":host{display:flex;flex-wrap:wrap;gap:8px}", "<slot></slot>", {});
    var SIGNS = {Add: "M12 5v14M5 12h14", Plus: "M12 5v14M5 12h14", Minus: "M5 12h14", Remove: "M5 12h14", Close: "M6 6l12 12M18 6L6 18", Cross: "M6 6l12 12M18 6L6 18", Delete: "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13", Checkmark: "M5 13l5 5L19 7", ChevronDown: "M6 9l6 6 6-6", ChevronUp: "M6 15l6-6 6 6", ChevronLeft: "M15 6l-6 6 6 6", ChevronRight: "M9 6l6 6-6 6", Search: "M10 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15 15l5 5", Magnify: "M10 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15 15l5 5", Refresh: "M19 12a7 7 0 1 1-2-5l2 2M19 4v5h-5", Settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v4M12 18v4M2 12h4M18 12h4", Gears: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v4M12 18v4M2 12h4M18 12h4", More: "M5 12h.1M12 12h.1M19 12h.1", Info: "M12 11v6M12 7v.1M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", InfoOutline: "M12 11v6M12 7v.1M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", Help: "M9 9a3 3 0 1 1 4 3c-1 .500-1 1-1 2M12 17v.1M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", Alert: "M12 4l9 16H3zM12 10v5M12 17v.1", Layers: "M12 4l9 5-9 5-9-5zM3 14l9 5 9-5", Folder: "M3 6h6l2 2h10v11H3z", FolderOpen: "M3 6h6l2 2h10v11H3z", Document: "M6 3h8l4 4v14H6z", Image: "M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5", Edit: "M4 20l1-5L16 4l4 4L9 19z", Visibility: "M2 12c4-7 16-7 20 0-4 7-16 7-20 0zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z", LockClosed: "M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3", Undo: "M8 5L4 9l4 4M4 9h10a5 5 0 0 1 0 10h-3", Star: "M12 4l2.500 5.500 6 .500-4.500 4 1.500 6-5.500-3.500L6.500 20 8 14 3.500 10l6-.500z", Copy: "M8 8h12v12H8zM16 8V4H4v12h4", Download: "M12 4v11M7 11l5 5 5-5M4 20h16", Export: "M12 16V4M7 9l5-5 5 5M4 20h16", Play: "M7 4l13 8-13 8z"};
    element("sp-icon", ":host{width:18px;height:18px;line-height:0;vertical-align:middle}:host([size=s]){width:14px;height:14px}:host([size=l]){width:22px;height:22px}:host([size=xl]){width:28px;height:28px}svg{width:100%;height:100%;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}", "<svg viewBox='0 0 24 24'><path class=it /></svg><slot></slot>", {keys: ["name"], texts: ["name", "size"], changed: function (_key, v) { this.$.setAttribute("d", SIGNS[String(v).replace(/^ui:|Small$|Medium$|Large$/g, "")] || "M12 6a6 6 0 1 0 0 12 6 6 0 0 0 0-12z"); }});
}
})
