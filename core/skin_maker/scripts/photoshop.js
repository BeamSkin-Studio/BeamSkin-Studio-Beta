// The world Photoshop's scripts live in: app, the constants, files, windows (ScriptUI), and for .psjs files require("photoshop") and require("uxp").
// The things behind it are Python's (ps_dom.py), reached through "bridge": every answer is JSON, see photoshop.py. Qt's engine runs this file, so
// it does without async, object spread and class fields; scripts that use those are rewritten first (rewrite.js).
// The pages of panels (UXP) have it too: there bridge.web is set, the promises are the page's own, and its world stays as it is.
(function (bridge, global) {
var HANDLE = Symbol("handle"), held = new Map(), methods = {}, hidden = {configurable: true, enumerable: false, writable: true};

function define(target, name, value) { Object.defineProperty(target, name, Object.assign({value: value}, hidden)); }

// ------------------------------------------------------------- values there and back
function Constant(kind, name) { this.kind = kind; this.name = name; }
Constant.prototype.toString = function () { return this.kind + "." + this.name; };
Constant.prototype.valueOf = function () { return this; };
var constants = {};
function constant(kind, name) { var key = kind + "." + name; return constants[key] || (constants[key] = new Constant(kind, name)); }

function plain(v) {
    if (v === null || v === undefined || typeof v === "function" || typeof v === "symbol") return null;
    if (typeof v === "number") return isFinite(v) ? v : null;
    if (typeof v !== "object") return v;
    var handle = v[HANDLE];
    if (handle !== undefined) return {$h: handle};
    if (v instanceof Constant) return {$e: [v.kind, v.name]};
    if (v instanceof UnitValue) return {$u: [v.value, v.type]};
    if (v instanceof Number || v instanceof String || v instanceof Boolean) return v.valueOf();
    if (v instanceof Date) return {$date: v.getTime()};
    if (v instanceof Item) return {$d: {text: v.text, index: v.index}};
    if (Array.isArray(v)) return v.map(plain);
    var out = {};
    for (var key in v) if (typeof v[key] !== "function") out[key] = plain(v[key]);
    return {$d: out};
}

function alive(v) {
    if (v === null || typeof v !== "object") return v === null ? undefined : v;
    if (Array.isArray(v)) { var list = []; for (var i = 0; i < v.length; i++) list.push(alive(v[i])); return list; }
    if ("$h" in v) return proxy(v.$h, v.$t);
    if ("$e" in v) return uxp ? uxpConstants[v.$e[0]] && uxpConstants[v.$e[0]][v.$e[1]] || v.$e[1].toLowerCase() : constant(v.$e[0], v.$e[1]);
    if ("$u" in v) return uxp ? v.$u[0] : new UnitValue(v.$u[0], v.$u[1]);
    if ("$date" in v) return new Date(v.$date);
    if ("$x" in v) throw failure(v);
    var out = {}, from = v.$d || v;
    for (var key in from) out[key] = alive(from[key]);
    return out;
}

function failure(v) { var e = new Error(v.$x); e.number = v.number || 8800; return e; }
function got(text) { return alive(JSON.parse(text)); }
function ask(name) { return got(bridge.ask(name, JSON.stringify(Array.prototype.slice.call(arguments, 1).map(plain)))); }

// ------------------------------------------------------------- Python's things
var handler = {
    get: function (t, key) {
        if (key === HANDLE) return t.h;
        if (typeof key === "symbol") {
            if (key === Symbol.toPrimitive) return function (hint) { return got(bridge.call(t.h, "toString", "[]")); };
            if (key === Symbol.iterator) return function () { var i = 0; return {next: function () { var n = got(bridge.get(t.h, "length")); return i < n ? {done: false, value: got(bridge.get(t.h, String(i++)))} : {done: true, value: undefined}; }}; };
            return undefined;
        }
        if (key === "typename") return t.type;
        if (key === "constructor") return global[t.type];
        if (key === "__proto__" || key === "prototype") return undefined;
        if (uxp && key === "saveAs") return saver(t);
        if (methods[t.type][key]) return t.own[key] || (t.own[key] = method(t, key));
        if (key === "valueOf") return function () { return held.get(t.h); };
        if (key === "hasOwnProperty") return function (name) { return bridge.has(t.h, String(name)); };
        if (key === "toJSON" || key === "then") return undefined;
        if (t.h === 0 && /^[A-Z]/.test(key) && typeof global[key] === "function") return global[key];
        if (Array.prototype[key] && typeof Array.prototype[key] === "function" && bridge.has(t.h, "length")) return function () { var list = Array.from(held.get(t.h)); return list[key].apply(list, arguments); };
        if (key === "toSource") return function () { return "({})"; };
        return got(bridge.get(t.h, key));
    },
    set: function (t, key, v) { if (typeof key !== "symbol") got(bridge.set(t.h, key, JSON.stringify(plain(v)))); return true; },
    has: function (t, key) { return typeof key === "string" && bridge.has(t.h, key); },
    deleteProperty: function () { return true; },
    ownKeys: function (t) { var out = [], n = bridge.has(t.h, "0") ? got(bridge.get(t.h, "length")) : 0; for (var i = 0; i < n; i++) out.push(String(i)); return out; },
    getOwnPropertyDescriptor: function (t, key) { return bridge.has(t.h, String(key)) ? {configurable: true, enumerable: true, writable: true, value: undefined} : undefined; },
    getPrototypeOf: function (t) { var c = global[t.type]; return c && c.prototype || Object.prototype; }
};
function method(t, key) {
    return function () {
        var args = Array.prototype.slice.call(arguments), last;
        if (key === "getFiles" && typeof args[0] === "function") { last = args[0]; args = []; }
        if (key === "suspendHistory" || key === "doProgress" || key === "doForcedProgress" || key === "doProgressTask" || key === "doProgressSubTask") {
            var work = args.filter(function (one) { return typeof one === "function"; })[0] || function () { return (0, eval)(String(args[args.length - 1])); };
            if (bridge.web) return bridge.web.modal(work, key === "suspendHistory" ? String(uxp ? args[1] : args[0]) : "", key === "suspendHistory" ? hostControl : t.proxy);
            var one = key === "suspendHistory" && ask("together", uxp ? args[1] : args[0]), r;
            try { r = __await(work(uxp && key === "suspendHistory" ? hostControl : t.proxy)); } finally { if (one) ask("apart"); }
            return uxp ? Promise.resolve(r) : undefined;
        }
        if (uxp && !SYNC[key]) return __async(function () { return got(bridge.call(t.h, key, JSON.stringify(args.map(plain)))); });
        var found = got(bridge.call(t.h, key, JSON.stringify(args.map(plain))));
        return last ? found.filter(function (one) { return last(one); }) : found;
    };
}
var SYNC = {getByName: 1, toString: 1, index: 1, isEqual: 1, updateProgress: 1, stringIDToTypeID: 1, charIDToTypeID: 1};
function saver(t) {
    var out = {};
    ["psd", "psb", "png", "jpg", "gif", "bmp", "tif", "tga"].forEach(function (kind) { out[kind] = function (file, options, copy) { return __async(function () { ask("saveas", held.get(t.h), kind, file && file.nativePath || String(file), options || {}, !!copy); }); }; });
    return out;
}
function proxy(h, type) {
    var found = held.get(h);
    if (found) return found;
    if (!methods[type]) { methods[type] = {}; JSON.parse(bridge.methods(h)).forEach(function (name) { methods[type][name] = true; }); }
    var t = {h: h, type: type, own: {}};
    found = new Proxy(t, handler);
    t.proxy = found;
    held.set(h, found);
    return found;
}
function maker(name) {
    var made = function () { return got(bridge.make(name, JSON.stringify(Array.prototype.slice.call(arguments).map(plain)))); };
    Object.defineProperty(made, "name", {value: name, configurable: true});
    Object.defineProperty(made, Symbol.hasInstance, {value: function (v) { return v !== null && typeof v === "object" && v[HANDLE] !== undefined && (v.typename === name || name === "Layer" && /Layer/.test(v.typename)); }});
    return global[name] = made;
}
["ActionDescriptor", "ActionList", "ActionReference", "SolidColor", "NoColor", "File", "Folder", "RGBColor", "HSBColor", "CMYKColor", "LabColor", "GrayColor"].forEach(maker);
["Application", "Document", "Documents", "ArtLayer", "ArtLayers", "LayerSet", "LayerSets", "Layer", "Layers", "Channel", "Channels", "Selection", "PathItem", "PathItems", "SubPathItem", "PathPoint", "TextItem", "TextFont", "TextFonts", "HistoryState",
 "HistoryStates", "Guide", "Guides", "ColorSampler", "ColorSamplers", "LayerComp", "LayerComps", "DocumentInfo", "XMPMetadata", "Preferences"].forEach(function (name) {
    maker(name);
    global[name] = Object.assign(function () { throw new Error(name + " can't be made with new."); }, {});
    Object.defineProperty(global[name], Symbol.hasInstance, {value: function (v) { return v !== null && typeof v === "object" && v[HANDLE] !== undefined && (v.typename === name || name === "Layer" && /Layer/.test(v.typename)); }});
});
var app = global.app = proxy(0, "Application");
global.activeDocument = undefined;
Object.defineProperty(global, "activeDocument", {configurable: true, get: function () { return app.activeDocument; }, set: function (v) { app.activeDocument = v; }});
Object.defineProperty(global, "documents", {configurable: true, get: function () { return app.documents; }});
Object.defineProperty(global, "preferences", {configurable: true, get: function () { return app.preferences; }});
["charIDToTypeID", "stringIDToTypeID", "typeIDToCharID", "typeIDToStringID", "executeAction", "executeActionGet", "doAction"].forEach(function (name) { global[name] = function () { return app[name].apply(app, arguments); }; });

// ------------------------------------------------------------- constants: made when they are asked for
var KNOWN = {
    BlendMode: "NORMAL DISSOLVE DARKEN MULTIPLY COLORBURN LINEARBURN DARKERCOLOR LIGHTEN SCREEN COLORDODGE LINEARDODGE LIGHTERCOLOR OVERLAY SOFTLIGHT HARDLIGHT VIVIDLIGHT LINEARLIGHT PINLIGHT HARDMIX DIFFERENCE EXCLUSION SUBTRACT DIVIDE HUE SATURATION COLORBLEND LUMINOSITY PASSTHROUGH",
    AnchorPosition: "TOPLEFT TOPCENTER TOPRIGHT MIDDLELEFT MIDDLECENTER MIDDLERIGHT BOTTOMLEFT BOTTOMCENTER BOTTOMRIGHT", Units: "PIXELS INCHES CM MM POINTS PICAS PERCENT", DialogModes: "ALL ERROR NO",
    LayerKind: "NORMAL TEXT SOLIDFILL GRADIENTFILL PATTERNFILL LEVELS CURVES COLORBALANCE BRIGHTNESSCONTRAST HUESATURATION SELECTIVECOLOR CHANNELMIXER GRADIENTMAP PHOTOFILTER INVERSION THRESHOLD POSTERIZE EXPOSURE VIBRANCE BLACKANDWHITE SMARTOBJECT LAYER3D VIDEO COLORLOOKUP"};
("AdjustmentReference AntiAlias AutoKernType BatchDestinationType BitmapConversionType BitmapHalfToneType BitsPerChannelType BMPDepthType ByteOrder CameraRAWSettingsType CameraRAWSize ChangeMode ChannelType ColorBlendMode ColorModel ColorPicker ColorProfile " +
 "ColorReductionType ColorSpaceType CopyrightedType CreateFields CropToType DCSType DepthMapSource DescValueType Direction DisplacementMapType Dither DocumentFill DocumentMode DocumentType EditLogItemsType ElementPlacement EliminateFields ExportType Extension " +
 "FileNamingType FontPreviewType FontSize ForcedColors FormatOptions GalleryConstrainType GalleryFontType GallerySecurityTextColorType GallerySecurityTextPositionType GallerySecurityTextRotateType GallerySecurityType GalleryThumbSizeType Geometry GridLineStyle " +
 "GridSize GuideLineStyle IllustratorPathType Intent JavaScriptExecutionMode Justification Language LayerCompression LensType MagnificationType MatteType MeasurementRange MeasurementSource NewDocumentMode NoiseDistribution OffsetUndefinedAreas " +
 "OpenDocumentMode OpenDocumentType OperatingSystem Orientation OtherPaintingCursors PDFCompatibility PDFEncoding PDFResample PDFStandard PaintingCursors Palette PathKind PhotoCDColorSpace PhotoCDSize PICTBitsPerPixels PICTCompression PicturePackageTextType " +
 "PointKind PointType PolarConversionType Preview PrintColorHandling PurgeTarget QueryStateType RadialBlurMethod RadialBlurQuality RasterizeType ReferenceFormType ResampleMethod RippleSize SaveBehavior SaveDocumentType SaveEncoding SaveLogItemsType SaveOptions " +
 "SelectionType ShapeOperation SmartBlurMode SmartBlurQuality SourceSpaceType SpherizeMode StrikeThruType StrokeLocation TargaBitsPerPixels TextCase TextComposer TextType TextureType TIFFEncodingType ToolType TransitionType TrimType TypeUnits UndefinedAreas " +
 "UnderlineType Urgency WarpStyle WaveType WhiteBalanceType ZigZagType").split(" ").concat(Object.keys(KNOWN)).forEach(function (kind) {
    global[kind] = new Proxy({}, {
        get: function (t, key) { return typeof key === "string" && /^[A-Z0-9_]+$/.test(key) ? constant(kind, key) : key === "toString" ? function () { return kind; } : undefined; },
        has: function (t, key) { return typeof key === "string" && /^[A-Z0-9_]+$/.test(key); },
        ownKeys: function () { return KNOWN[kind] ? KNOWN[kind].split(" ") : []; },
        getOwnPropertyDescriptor: function (t, key) { return {configurable: true, enumerable: true, value: constant(kind, key)}; }
    });
});

// ------------------------------------------------------------- settings that scripts make with "new"
("PNGSaveOptions JPEGSaveOptions PhotoshopSaveOptions TiffSaveOptions BMPSaveOptions TargaSaveOptions GIFSaveOptions PDFSaveOptions EPSSaveOptions RawSaveOptions PICTFileSaveOptions PICTResourceSaveOptions PixarSaveOptions SGIRGBSaveOptions DCS1_SaveOptions " +
 "DCS2_SaveOptions ExportOptionsSaveForWeb ExportOptionsIllustrator IndexedConversionOptions BitmapConversionOptions CameraRAWOpenOptions DICOMOpenOptions EPSOpenOptions PDFOpenOptions PhotoCDOpenOptions RawFormatOpenOptions BatchOptions ContactSheetOptions " +
 "GalleryOptions GalleryBannerOptions GalleryCustomColorOptions GalleryImagesOptions GallerySecurityOptions GalleryThumbnailOptions PresentationOptions PicturePackageOptions PathPointInfo SubPathInfo").split(" ").forEach(function (name) {
    var made = function () { if (!(this instanceof made)) return new made(); this.typename = name; };
    global[name] = made;
});

var INCH = {"in": 1, inch: 1, inches: 1, ft: 12, cm: 1 / 2.54, mm: 1 / 25.4, pt: 1 / 72, pts: 1 / 72, points: 1 / 72, pc: 1 / 6, picas: 1 / 6, tpt: 1 / 72.27, ci: 12 / 72.27, px: 1 / 72, pixel: 1 / 72, pixels: 1 / 72};
var SHORT = {inch: "in", inches: "in", pts: "pt", points: "pt", picas: "pc", pixel: "px", pixels: "px", percent: "%"};
function UnitValue(value, type) {
    if (!(this instanceof UnitValue)) return new UnitValue(value, type);
    if (typeof value === "string") { var m = /^\s*(-?[\d.]+)\s*([a-zA-Z%]*)\s*$/.exec(value); value = m ? Number(m[1]) : NaN; type = type || m && m[2]; }
    else if (value instanceof UnitValue) { type = type || value.type; value = value.as(type); }
    this.value = Number(value);
    this.type = SHORT[type] || type || "px";
    Object.defineProperty(this, "baseUnit", {configurable: true, enumerable: false, writable: true, value: UnitValue.baseUnit});
}
UnitValue.baseUnit = null;
function perInch(v, type) { return type === "px" && v.baseUnit ? v.baseUnit.as("in") : INCH[type] || 1; }
UnitValue.prototype.as = function (type) { type = SHORT[type] || type || this.type; return type === this.type || type === "%" || this.type === "%" ? this.value : Math.round(this.value * perInch(this, this.type) / perInch(this, type) * 1e9) / 1e9; };
UnitValue.prototype.convert = function (type) { type = SHORT[type] || type; this.value = this.as(type); this.type = type; return true; };
UnitValue.prototype.toString = function () { return this.value + " " + this.type; };
UnitValue.prototype.valueOf = function () { return this.value; };
UnitValue.prototype[Symbol.toPrimitive] = function (hint) { return hint === "string" ? this.toString() : this.value; };
global.UnitValue = UnitValue;
// (sums of UnitValues are plain numbers here, in the units of the rulers)
if (!bridge.web) define(Number.prototype, "as", function (type) { return new UnitValue(Number(this), RULER[String(app.preferences.rulerUnits)] || "px").as(type); });
if (!bridge.web) Object.defineProperty(Number.prototype, "value", {configurable: true, enumerable: false, get: function () { return Number(this); }});
var RULER = {"Units.PIXELS": "px", "Units.INCHES": "in", "Units.CM": "cm", "Units.MM": "mm", "Units.POINTS": "pt", "Units.PICAS": "pc", "Units.PERCENT": "%"};

// ------------------------------------------------------------- ExtendScript's own words
function source(v, deep) {
    if (v === undefined) return "undefined";
    if (v === null || typeof v === "number" || typeof v === "boolean") return String(v);
    if (typeof v === "string") return JSON.stringify(v);
    if (typeof v === "function") return v.toString();
    if (v[HANDLE] !== undefined || v instanceof Constant || v instanceof UnitValue) return String(v);
    if (deep > 20) return "{}";
    if (Array.isArray(v)) return "[" + v.map(function (one) { return source(one, (deep || 0) + 1); }).join(", ") + "]";
    if (v instanceof Date) return "(new Date(" + v.getTime() + "))";
    return "{" + Object.keys(v).map(function (key) { return (/^[A-Za-z_$][\w$]*$/.test(key) ? key : JSON.stringify(key)) + ":" + source(v[key], (deep || 0) + 1); }).join(", ") + "}";
}
if (!bridge.web) define(Object.prototype, "toSource", function () { var text = source(this.valueOf(), 0); return text[0] === "{" ? "(" + text + ")" : text; });
global.uneval = function (v) { return source(v, 0); };
if (!bridge.web) Object.defineProperty(Error.prototype, "line", {configurable: true, enumerable: false, get: function () { var own = /@eval code:(\d+)/.exec(this.stack || ""); return own ? Number(own[1]) : this.lineNumber; }});
if (!bridge.web) Object.defineProperty(Error.prototype, "description", {configurable: true, enumerable: false, get: function () { return this.message; }});
global.alert = function (text, title, sign) { ask("message", text === undefined ? "undefined" : String(text), title ? String(title) : "", !!sign); };
global.confirm = function (text, no, title) { return ask("confirm", String(text), title ? String(title) : ""); };
global.prompt = function (text, value, title) { var found = ask("prompt", String(text), value === undefined || value === null ? "" : String(value), title ? String(title) : ""); return found === undefined ? null : found; };
global.localize = function (text) {
    if (text !== null && typeof text === "object") text = text.en !== undefined ? text.en : text[Object.keys(text)[0]];
    text = String(text);
    if (text.indexOf("$$$/") === 0) text = text.slice(text.indexOf("=") + 1);
    for (var i = 1; i < arguments.length; i++) text = text.split("%" + i).join(String(arguments[i]));
    return text;
};
global.isXMLName = function (name) { return /^[A-Za-z_][\w.\-]*$/.test(String(name)); };
var steps = Date.now();
global.$ = {
    writeln: function () { bridge.log(Array.prototype.slice.call(arguments).join("") + "\n"); }, write: function () { bridge.log(Array.prototype.slice.call(arguments).join("")); }, bp: function () {}, gc: function () {}, summary: function () { return ""; },
    sleep: function (ms) { bridge.sleep(Number(ms) || 0); }, getenv: function (name) { var found = ask("getenv", String(name)); return found === undefined ? null : found; }, setenv: function () {}, about: function () { return "ExtendScript, run by BeamSkin Studio"; },
    evalFile: function (file) { return run(ask("read", file), true); }, colorPicker: function (color) { return ask("color", color === undefined || color < 0 ? 0 : color); }, toString: function () { return "[object $]"; },
    version: "4.5.6 (64-bit)", build: "95.1", buildDate: new Date(0), engineName: "main", level: 0, strict: false, flags: 0, locale: "en_US", localize: false, memCache: 0, error: undefined, stack: "", dictionary: {}, screens: [{left: 0, top: 0, right: 1920, bottom: 1080, primary: true}],
    get fileName() { return ask("script"); }, get os() { return ask("os"); }, get line() { return 0; }, get hiresTimer() { var now = Date.now(), gone = now - steps; steps = now; return gone * 1000; }, global: global
};
["desktop", "myDocuments", "temp", "current", "startup", "userData", "appData", "commonFiles", "appPackage", "system", "trash"].forEach(function (name) { Object.defineProperty(Folder, name, {configurable: true, enumerable: true, get: function () { return ask("special", name); }, set: function () {}}); });
Folder.fs = File.fs = bridge.windows() ? "Windows" : "Linux";
Folder.selectDialog = function (text) { var found = ask("folder", text || "", ""); return found === undefined ? null : found; };
File.openDialog = function (text, kinds, many) { var found = ask("file", text || "", typeof kinds === "string" ? kinds : "", !!many); return found === undefined ? null : found; };
File.saveDialog = function (text, kinds) { var found = ask("save", text || "", typeof kinds === "string" ? kinds : ""); return found === undefined ? null : found; };
Folder.decode = File.decode = function (text) { try { return decodeURIComponent(String(text)); } catch (e) { return String(text); } };
Folder.encode = File.encode = function (text) { return encodeURI(String(text)); };
File.isEncodingAvailable = Folder.isEncodingAvailable = function () { return true; };
File.getFileName = function () { return ask("script"); };
global.app.File = undefined;
function refused(what) { return function () { throw failure({$x: what + " isn't available to scripts here."}); }; }
global.Socket = refused("The network"); global.CameraRAW = undefined;
global.ExternalObject = function (name) { if (/AdobeXMPScript/.test(name)) { ExternalObject.AdobeXMPScript = this; this.unload = function () {}; return; } if (/PlugPlugExternalObject/.test(name)) { this.unload = function () {}; return; } refused("An outside library")(); };
// (how the script of a panel speaks to its page)
global.CSXSEvent = function (type, scope, data) { this.type = type || ""; this.scope = scope || "APPLICATION"; this.data = data === undefined ? "" : data; this.appId = "PHXS"; this.extensionId = ""; };
CSXSEvent.prototype.dispatch = function () { ask("csxs", this.type, this.data); };
ExternalObject.AdobeXMPScript = undefined; ExternalObject.search = function () { return false; }; ExternalObject.searchFolders = "";
// (notes in a picture, as Adobe's own library for them gives them: names with a place, "http://ns.adobe.com/photoshop/1.0/")
var SPACES = {xmp: "http://ns.adobe.com/xap/1.0/", dc: "http://purl.org/dc/elements/1.1/", photoshop: "http://ns.adobe.com/photoshop/1.0/", tiff: "http://ns.adobe.com/tiff/1.0/", exif: "http://ns.adobe.com/exif/1.0/", xmpMM: "http://ns.adobe.com/xap/1.0/mm/", xmpRights: "http://ns.adobe.com/xap/1.0/rights/"};
function XMPMeta(text) {
    var own = this.__values = {}, names = Object.assign({}, SPACES), m; text = String(text || "");
    for (var rule = /xmlns:([\w\-]+)="([^"]*)"/g; (m = rule.exec(text));) names[m[1]] = SPACES[m[1]] = m[2];
    function put(prefix, name, v) { if (names[prefix] && !/^(rdf|xmlns|x|xml)$/.test(prefix)) own[names[prefix] + "|" + name] = v; }
    for (rule = /<rdf:Description\b([^>]*)>/g; (m = rule.exec(text));) m[1].replace(/([\w\-]+):([\w\-]+)="([^"]*)"/g, function (_all, p, name, v) { put(p, name, unescape_(v)); });
    for (rule = /<([\w\-]+):([\w\-]+)(?:\s[^>]*)?>([^<]*)<\/\1:\2>/g; (m = rule.exec(text));) put(m[1], m[2], unescape_(m[3]));
    for (rule = /<([\w\-]+):([\w\-]+)(?:\s[^>]*)?>\s*<rdf:(?:Bag|Seq|Alt)>([\s\S]*?)<\/rdf:(?:Bag|Seq|Alt)>/g; (m = rule.exec(text));) put(m[1], m[2], (m[3].match(/<rdf:li[^>]*>[^<]*/g) || []).map(function (one) { return unescape_(one.replace(/^<[^>]*>/, "")); }));
}
function property_(v) { return v === undefined ? undefined : {value: v, toString: function () { return String(v); }, valueOf: function () { return v; }}; }
XMPMeta.prototype = {doesPropertyExist: function (space, name) { return this.__values[space + "|" + name] !== undefined; }, getProperty: function (space, name) { return property_(this.__values[space + "|" + name]); }, setProperty: function (space, name, v) { this.__values[space + "|" + name] = Array.isArray(v) ? v : String(v); },
    deleteProperty: function (space, name) { delete this.__values[space + "|" + name]; }, doesArrayItemExist: function (space, name, at) { var v = this.__values[space + "|" + name]; return Array.isArray(v) && at > 0 && at <= v.length; }, countArrayItems: function (space, name) { var v = this.__values[space + "|" + name]; return Array.isArray(v) ? v.length : 0; },
    getArrayItem: function (space, name, at) { return property_((this.__values[space + "|" + name] || [])[at - 1]); }, appendArrayItem: function (space, name, _options, v) { var key = space + "|" + name; if (!Array.isArray(this.__values[key])) this.__values[key] = []; this.__values[key].push(String(v === undefined ? _options : v)); },
    getLocalizedText: function (space, name) { var v = this.__values[space + "|" + name]; return property_(Array.isArray(v) ? v[0] : v); }, setLocalizedText: function (space, name, _a, _b, v) { this.__values[space + "|" + name] = [String(v)]; }, dumpObject: function () { return source(this.__values, 0); }, sort: function () {},
    serialize: function () {
        function safe(v) { return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"); }
        var own = this.__values, used = {}, body = Object.keys(own).map(function (key) { var at = key.lastIndexOf("|"), space = key.slice(0, at), name = key.slice(at + 1), p = Object.keys(SPACES).find(function (x) { return SPACES[x] === space; }) || "ns"; if (!SPACES[p]) SPACES[p = "ns" + Object.keys(SPACES).length] = space; used[p] = space;
            return "<" + p + ":" + name + ">" + (Array.isArray(own[key]) ? "<rdf:Seq>" + own[key].map(function (v) { return "<rdf:li>" + safe(v) + "</rdf:li>"; }).join("") + "</rdf:Seq>" : safe(own[key])) + "</" + p + ":" + name + ">"; }).join("");
        return '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about=""' + Object.keys(used).map(function (p) { return " xmlns:" + p + '="' + used[p] + '"'; }).join("") + ">" + body + "</rdf:Description></rdf:RDF></x:xmpmeta>";
    }};
XMPMeta.registerNamespace = function (space, prefix) { SPACES[String(prefix).replace(/:$/, "")] = space; return prefix; };
XMPMeta.getNamespaceURI = function (prefix) { return SPACES[String(prefix).replace(/:$/, "")] || ""; };
XMPMeta.getNamespacePrefix = function (space) { var found = Object.keys(SPACES).find(function (p) { return SPACES[p] === space; }); return found ? found + ":" : ""; };
global.XMPMeta = XMPMeta; global.XMPFile = refused("The metadata of files");
global.XMPConst = {NS_XMP: SPACES.xmp, NS_DC: SPACES.dc, NS_PHOTOSHOP: SPACES.photoshop, NS_TIFF: SPACES.tiff, NS_EXIF: SPACES.exif, NS_XMP_MM: SPACES.xmpMM, NS_XMP_RIGHTS: SPACES.xmpRights, NS_RDF: "http://www.w3.org/1999/02/22-rdf-syntax-ns#", ARRAY_IS_ORDERED: 1024, ARRAY_IS_UNORDERED: 512, ARRAY_IS_ALTERNATIVE: 2048, PROP_IS_ARRAY: 512,
    STRING: "string", INTEGER: "integer", NUMBER: "number", BOOLEAN: "boolean", XMPDATE: "xmpdate", SERIALIZE_OMIT_PACKET_WRAPPER: 16, SERIALIZE_USE_COMPACT_FORMAT: 64, OPEN_FOR_READ: 1, OPEN_FOR_UPDATE: 2, CLOSE_UPDATE_SAFELY: 1, UNKNOWN: 0};
global.__values = function (v) { var out = []; if (v[HANDLE] !== undefined) { for (var i = 0; i < v.length; i++) out.push(v[i]); return out; } for (var key in v) out.push(v[key]); return out; };

// ------------------------------------------------------------- windows (ScriptUI)
var numbers = 0, open = [];
var KINDS = ["button", "checkbox", "dropdownlist", "edittext", "group", "iconbutton", "image", "item", "listbox", "panel", "progressbar", "radiobutton", "scrollbar", "slider", "statictext", "tab", "tabbedpanel", "treeview", "node", "flashplayer", "customview"];
var SHARED = ["text", "enabled", "visible", "minvalue", "maxvalue", "helpTip", "orientation", "spacing", "indent", "characters", "justify", "title", "multiline", "readonly", "stepdelta", "jumpdelta", "shortcutKey", "image", "icon", "checked", "expanded",
              "borderless", "titleLayout", "showHeaders", "columnWidths", "scrolldelta"];
var PLACES = ["size", "preferredSize", "minimumSize", "maximumSize", "bounds", "location", "alignment", "alignChildren", "margins", "frameBounds", "frameSize", "windowBounds", "frameLocation"];

function bare(v) {                                      // (what windows are told: nothing in it leads back to the script)
    if (v === null || v === undefined || typeof v === "function") return null;
    if (typeof v !== "object") return v;
    if (v instanceof UnitValue) return v.as("px");
    if (v instanceof Constant || v[HANDLE] !== undefined) return String(v);
    if (v instanceof Number || v instanceof String || v instanceof Boolean) return v.valueOf();
    if (Array.isArray(v)) return v.map(bare);
    var out = {};
    for (var key in v) if (typeof v[key] !== "function") out[key] = bare(v[key]);
    return out;
}
function Element_(type, parent) { this.__id = ++numbers; this.type = type; this.parent = parent || null; this.children = []; this.properties = {}; this.__v = {enabled: true, visible: true}; this.__listeners = {}; this.__places = {}; }
function windowOf(one) { while (one.parent) one = one.parent; return one; }
function tell(one, name, value) { var win = windowOf(one); if (win.__shown) bridge.change(win.__shown, JSON.stringify({id: one.__id, name: name, value: bare(value)})); }
SHARED.forEach(function (name) {
    Object.defineProperty(Element_.prototype, name, {configurable: true, enumerable: true, get: function () { var v = this.__v[name]; return v === undefined && (name === "text" || name === "helpTip") ? "" : v; },
                          set: function (v) { if (name === "text") v = v === undefined || v === null ? "" : String(v); this.__v[name] = v; tell(this, name, name === "image" || name === "icon" ? pictureOf(v) : v); }});
});
Object.defineProperty(Element_.prototype, "value", {configurable: true, enumerable: true, get: function () { var v = this.__v.value; return v === undefined ? (this.type === "checkbox" || this.type === "radiobutton" ? false : 0) : v; }, set: function (v) {
    if (this.type === "checkbox" || this.type === "radiobutton") v = !!v;
    else { v = Number(v); if (this.__v.maxvalue !== undefined) v = Math.min(this.__v.maxvalue, v); if (this.__v.minvalue !== undefined) v = Math.max(this.__v.minvalue, v); }
    if (this.type === "radiobutton" && v && this.parent) this.parent.children.forEach(function (one) { if (one.type === "radiobutton") one.__v.value = false; });
    this.__v.value = v; tell(this, "value", v);
}});
var AXES = {left: 0, x: 0, top: 1, y: 1, width: -1, height: -2, right: 2, bottom: 3};
PLACES.forEach(function (name) {
    var two = /size|location|align/i.test(name), names = /location/i.test(name) ? ["x", "y"] : ["width", "height"];
    Object.defineProperty(Element_.prototype, name, {configurable: true, enumerable: true, get: function () {
        var own = this, kept = this.__places[name];
        if (kept) return kept;
        if (/align/.test(name)) return this.__v[name];
        var v = this.__v[name] || (two ? [name === "maximumSize" ? 4000 : -1, name === "maximumSize" ? 3000 : -1] : [0, 0, 0, 0]);
        if (typeof v === "number") v = [v, v, v, v];
        v = two ? [v[0] === undefined ? v[names[0]] : v[0], v[1] === undefined ? v[names[1]] : v[1]] : v[0] !== undefined ? [v[0], v[1], v[2], v[3]] : v.width !== undefined ? [v.x || 0, v.y || 0, (v.x || 0) + v.width, (v.y || 0) + v.height] : [v.left || 0, v.top || 0, v.right || 0, v.bottom || 0];
        var made = {length: v.length};
        function part(key, at) { Object.defineProperty(made, key, {configurable: true, enumerable: true, get: function () { return at === -1 ? v[2] - v[0] : at === -2 ? v[3] - v[1] : v[at]; }, set: function (n) { if (at === -1) v[2] = v[0] + n; else if (at === -2) v[3] = v[1] + n; else v[at] = n; own.__v[name] = v; tell(own, name, v); }}); }
        v.forEach(function (_one, at) { part(String(at), at); });
        if (two) { part(names[0], 0); part(names[1], 1); } else for (var axis in AXES) part(axis, AXES[axis]);
        made.toString = function () { return v.join(","); };
        return this.__places[name] = made;
    }, set: function (v) {
        delete this.__places[name];
        if (typeof v === "string" && /size|bounds|location/i.test(name)) v = v.split(",").map(Number);
        if (v && typeof v === "object" && !Array.isArray(v)) v = v.width !== undefined && !two ? [v.x || v.left || 0, v.y || v.top || 0, (v.x || v.left || 0) + v.width, (v.y || v.top || 0) + v.height] : v.left !== undefined ? [v.left, v.top, v.right, v.bottom] : [v.width !== undefined ? v.width : v.x !== undefined ? v.x : v[0], v.height !== undefined ? v.height : v.y !== undefined ? v.y : v[1]];
        this.__v[name] = v; tell(this, name, v);
    }});
});
function pictureOf(v) { if (v === null || v === undefined) return null; if (v.__file) return v.__file; return v[HANDLE] !== undefined ? v.fsName : typeof v === "string" ? /^[\x00-\x7f]{0,500}$/.test(v) && /\.\w{3,4}$/.test(v) ? File(v).fsName : ask("bytes", v) : null; }

// (the lines of a list)
function Item(list, text, type) { this.type = type || "item"; this.parent = list; this.__text = String(text); this.enabled = true; this.checked = false; this.items = []; this.subItems = []; this.__id = ++numbers; }
Object.defineProperty(Item.prototype, "text", {configurable: true, enumerable: true, get: function () { return this.__text; }, set: function (v) { this.__text = String(v); rows(this.__list()); }});
Object.defineProperty(Item.prototype, "index", {configurable: true, enumerable: true, get: function () { return this.parent.items.indexOf(this); }});
Object.defineProperty(Item.prototype, "selected", {configurable: true, enumerable: true, get: function () { return this.__list().__chosen.indexOf(this) >= 0; }, set: function (v) {
    var list = this.__list(), at = list.__chosen.indexOf(this); if (v && at < 0) list.selection = list.properties.multiselect ? list.__chosen.concat([this]) : this; else if (!v && at >= 0) list.selection = list.__chosen.filter(function (one) { return one !== this; }, this); }});
Item.prototype.__list = function () { var one = this.parent; while (one instanceof Item) one = one.parent; return one; };
Item.prototype.toString = function () { return this.__text; };
Item.prototype.add = function (type, text) { var made = new Item(this, text, type); this.items.push(made); rows(this.__list()); return made; };
Item.prototype.remove = function (one) { remove_(this, one); rows(this.__list()); };
Item.prototype.removeAll = function () { this.items.length = 0; rows(this.__list()); };
function lines(items) { return items.map(function (one) { return {id: one.__id, text: one.__text, kind: one.type, enabled: one.enabled, more: one.subItems.map(function (s) { return s.text === undefined ? String(s) : String(s.text); }), items: lines(one.items)}; }); }
function rows(list) { if (windowOf(list).__shown) { tell(list, "items", lines(list.items)); tell(list, "selection", list.__chosen.map(function (one) { return one.__id; })); } }
function remove_(list, one) { var at = typeof one === "number" ? one : one instanceof Item ? list.items.indexOf(one) : list.items.findIndex(function (x) { return x.__text === String(one); }); if (at >= 0) { var gone = list.items.splice(at, 1)[0]; var top = list.__chosen ? list : gone.__list(); if (top.__chosen) top.__chosen = top.__chosen.filter(function (x) { return x !== gone; }); } }
function itemOf(list, v) { return typeof v === "number" ? list.items[v] : v instanceof Item ? v : typeof v === "string" ? list.items.find(function (one) { return one.__text === v; }) : undefined; }

Element_.prototype.add = function (type, bounds, text, more) {
    type = String(type);
    if (/\{/.test(type)) return build(type, this, arguments[1] !== undefined ? arguments[1] : undefined);
    var kind = type.toLowerCase();
    if (this.items && (kind === "item" || kind === "node" || kind === "separator")) { var line = new Item(this, kind === "separator" ? "-" : bounds === undefined ? "" : bounds, kind), at = text; this.items.splice(typeof at === "number" ? at : this.items.length, 0, line); rows(this); return line; }
    if (KINDS.indexOf(kind) < 0) throw new Error("There is no control of the type " + type + ".");
    var made = new Element_(kind, this);
    made.properties = more || {};
    if (bounds !== undefined && bounds !== null) made.bounds = bounds;
    if (kind === "dropdownlist" || kind === "listbox" || kind === "treeview") {
        made.items = []; made.__chosen = [];
        Object.defineProperty(made, "selection", {configurable: true, enumerable: true, get: function () { return made.properties.multiselect ? made.__chosen.length ? made.__chosen.slice() : null : made.__chosen[0] || null; }, set: function (v) {
            var before = made.__chosen, list = v === null || v === undefined ? [] : Array.isArray(v) ? v : [v];
            made.__chosen = list.map(function (one) { return itemOf(made, one); }).filter(function (one) { return !!one; });
            tell(made, "selection", made.__chosen.map(function (one) { return one.__id; }));
            if (windowOf(made).__shown && before[0] !== made.__chosen[0]) fire(made, "change");
        }});
        var given = Array.isArray(text) ? text : made.properties.items || [];
        given.forEach(function (one) { made.items.push(new Item(made, one)); });
    } else if (kind === "slider" || kind === "progressbar" || kind === "scrollbar") {
        made.__v.minvalue = typeof arguments[3] === "number" ? arguments[3] : 0; made.__v.maxvalue = typeof arguments[4] === "number" ? arguments[4] : 100; made.__v.value = typeof text === "number" ? text : 0;
        if (typeof more === "number") made.properties = arguments[5] || {};
    } else if (kind === "image" || kind === "iconbutton") made.image = text;
    else if (kind === "tabbedpanel") Object.defineProperty(made, "selection", {configurable: true, enumerable: true, get: function () { return made.__tab || made.children[0] || null; }, set: function (v) { made.__tab = typeof v === "number" ? made.children[v] : v; tell(made, "selection", made.__tab ? made.__tab.__id : null); }});
    else if (text !== undefined && text !== null) made.__v.text = String(text);
    if (made.properties.name) { made.name = made.properties.name; }
    if (made.properties.value !== undefined && (kind === "checkbox" || kind === "radiobutton")) made.__v.value = !!made.properties.value;
    this.children.push(made);
    this[this.children.length - 1] = made;
    if (made.name && !(made.name in this)) this[made.name] = made;
    if (windowOf(this).__shown) tell(this, "add", tree(made));
    return made;
};
Element_.prototype.remove = function (one) {
    if (this.items) { remove_(this, one); rows(this); return; }
    one = typeof one === "number" ? this.children[one] : typeof one === "string" ? this.children.find(function (x) { return x.name === one; }) : one;
    var at = this.children.indexOf(one);
    if (at >= 0) { this.children.splice(at, 1); tell(this, "remove", one.__id); }
};
Element_.prototype.removeAll = function () { if (this.items) { this.items.length = 0; this.__chosen = []; rows(this); } };
Element_.prototype.find = function (text) { return this.items ? this.items.find(function (one) { return one.__text === String(text); }) || null : null; };
Element_.prototype.revealItem = function () {};
Element_.prototype.hide = function () { this.visible = false; if (!this.parent) this.close(); };
Element_.prototype.notify = function (name) { fire(this, String(name || (this.type === "button" ? "onClick" : "onChange")).replace(/^on/, "").toLowerCase()); };
Element_.prototype.addEventListener = function (name, work) { (this.__listeners[name] = this.__listeners[name] || []).push(work); return true; };
Element_.prototype.removeEventListener = function (name, work) { this.__listeners[name] = (this.__listeners[name] || []).filter(function (one) { return one !== work; }); return true; };
Element_.prototype.dispatchEvent = function () { return true; };
Element_.prototype.toString = function () { return "[object " + this.type + "]"; };
Object.defineProperty(Element_.prototype, "window", {configurable: true, get: function () { return windowOf(this); }});
Object.defineProperty(Element_.prototype, "active", {configurable: true, enumerable: true, get: function () { return !!this.__v.active; }, set: function (v) { this.__v.active = !!v; tell(this, "active", !!v); }});
Object.defineProperty(Element_.prototype, "textselection", {configurable: true, get: function () { return ""; }, set: function (v) { this.text = this.text + v; }});
Object.defineProperty(Element_.prototype, "layout", {configurable: true, get: function () { var own = this; return {layout: function () { tell(own, "layout", true); }, resize: function () {}}; }, set: function () {}});
function Drawing(one) { this.__one = one; }
Drawing.prototype = {PenType: {SOLID_COLOR: 0, THEME_COLOR: 1}, BrushType: {SOLID_COLOR: 0, THEME_COLOR: 1}, newPen: function (_kind, color, width) { return {color: color, lineWidth: width}; }, newBrush: function (_kind, color) { return {color: color}; }, newPath: function () {}, newImage: function (v) { return v; }, moveTo: function () {},
    lineTo: function () {}, rectPath: function () {}, ellipsePath: function () {}, closePath: function () {}, strokePath: function () {}, fillPath: function () {}, drawString: function () {}, drawImage: function () {}, drawOSControl: function () {}, drawFocusRing: function () {},
    measureString: function (text) { return {width: String(text).length * 7, height: 16, 0: String(text).length * 7, 1: 16}; }};
["font", "foregroundColor", "backgroundColor", "disabledForegroundColor", "disabledBackgroundColor"].forEach(function (name) { Object.defineProperty(Drawing.prototype, name, {configurable: true, get: function () { return this["__" + name] || (name === "font" ? scriptFont("", "REGULAR", 12) : null); },
    set: function (v) { this["__" + name] = v; var one = this.__one; one.__v[name] = v && v.color ? v.color : v; tell(one, name, one.__v[name]); }}); });
Object.defineProperty(Element_.prototype, "graphics", {configurable: true, get: function () { return this.__drawing || (this.__drawing = new Drawing(this)); }});
function scriptFont(name, style, size) { var found = /^(.*?)(?:-(Bold|Italic|BoldItalic|Regular))?(?::(\d+))?$/i.exec(String(name || "")); return {name: found[1], family: found[1], style: String(style && style.name || style || found[2] || "REGULAR").toUpperCase(), size: Number(size || found[3] || 12)}; }

function fire(one, name, event) {
    var handlers = {click: "onClick", change: "onChange", changing: "onChanging", doubleclick: "onDoubleClick", activate: "onActivate", deactivate: "onDeactivate", show: "onShow", close: "onClose", resize: "onResize", enterkey: "onEnterKey", expand: "onExpand", collapse: "onCollapse"};
    event = Object.assign({type: name, target: one, currentTarget: one, preventDefault: function () { this.defaultPrevented = true; }, stopPropagation: function () {}}, event || {});
    var work = one[handlers[name]], answer;
    if (typeof work === "function") answer = work.call(one, event);
    for (var at = one; at; at = at.parent) (at.__listeners && at.__listeners[name] || []).forEach(function (listener) { event.currentTarget = at; listener.call(at, event); });
    return answer;
}
function tree(one) {
    var v = {};
    for (var key in one.__v) v[key] = key === "image" || key === "icon" ? pictureOf(one.__v[key]) : bare(one.__v[key]);
    var out = {id: one.__id, type: one.type, name: one.name || "", v: v, more: {}, children: one.children.map(tree)};
    for (var name in one.properties) { var p = one.properties[name]; if (typeof p !== "object" && typeof p !== "function" || Array.isArray(p)) out.more[name] = bare(p); }
    if (one.items) { out.items = lines(one.items); out.selection = one.__chosen.map(function (x) { return x.__id; }); }
    if (one.type === "tabbedpanel" && one.__tab) out.selection = one.__tab.__id;
    return out;
}
function find_(one, id) { if (one.__id === id) return one; for (var i = 0; i < one.children.length; i++) { var found = find_(one.children[i], id); if (found) return found; } return null; }
function findItem(items, id) { for (var i = 0; i < items.length; i++) { if (items[i].__id === id) return items[i]; var found = findItem(items[i].items, id); if (found) return found; } return null; }

function Window(type, title, bounds, more) {
    if (!(this instanceof Window)) return new Window(type, title, bounds, more);
    if (/\{/.test(String(type))) return build(String(type), null);
    Element_.call(this, String(type || "dialog").toLowerCase(), null);
    this.__v.text = title === undefined || title === null ? "" : String(title);
    if (bounds) this.bounds = bounds;
    this.properties = more || {};
}
Window.prototype = Object.create(Element_.prototype);
Window.prototype.constructor = Window;
Window.prototype.center = Window.prototype.update = function () {};
Window.prototype.findElement = function (name) { var found = null; (function go(one) { one.children.forEach(function (x) { if (!found && x.name === name) found = x; go(x); }); })(this); return found; };
Window.prototype.show = function () {
    var own = this, modal = this.type === "dialog";
    if (this.__shown) { this.visible = true; return undefined; }
    this.__done = undefined;
    this.__shown = bridge.window(JSON.stringify({tree: tree(this), modal: modal, ok: this.defaultElement ? this.defaultElement.__id : 0, cancel: this.cancelElement ? this.cancelElement.__id : 0}));
    open.push(this);
    fire(this, "show");
    if (!modal) return undefined;
    while (this.__shown) { var event = JSON.parse(bridge.event(this.__shown)); if (event) own.__take(event); }
    return this.__done === undefined ? 2 : this.__done;
};
Window.prototype.close = function (result) {
    if (!this.__shown || this.__closing) return;
    this.__closing = true;
    var stay = fire(this, "close") === false;
    this.__closing = false;
    if (stay) return;
    if (this.__done === undefined) this.__done = result === undefined ? 2 : result;
    bridge.close(this.__shown);
    this.__shown = 0;
    open = open.filter(function (one) { return one !== this; }, this);
};
Window.prototype.__take = function (event) {
    var one = find_(this, event.id) || this, kind = event.kind;
    if (kind === "close") { this.close(2); return; }
    if (event.value !== undefined) {
        if (one.type === "edittext") one.__v.text = event.value;
        else if (one.type === "radiobutton") { one.parent.children.forEach(function (x) { if (x.type === "radiobutton") x.__v.value = x === one; }); }
        else if (one.items) one.__chosen = event.value.map(function (id) { return findItem(one.items, id); }).filter(function (x) { return !!x; });
        else if (one.type === "tabbedpanel") one.__tab = find_(one, event.value);
        else one.__v.value = event.value;
    }
    fire(one, kind, event);
    if (kind === "click" && one.type === "button" && !one.onClick && !one.__listeners.click) {
        var word = String(one.name || one.text).toLowerCase();
        if (one === this.defaultElement || word === "ok") this.close(1); else if (one === this.cancelElement || word === "cancel") this.close(2);
    }
};
Window.alert = global.alert; Window.confirm = global.confirm; Window.prompt = global.prompt; Window.find = function () { return null; };
Window.frameworkName = "Mondrian"; Window.version = "6.0.0";
Object.defineProperty(Window, Symbol.hasInstance, {value: function (v) { return v !== null && typeof v === "object" && Window.prototype.isPrototypeOf(v); }});
global.Window = Window;
global.ScriptUI = {environment: {keyboardState: {shiftKey: false, ctrlKey: false, altKey: false, metaKey: false, keyName: ""}}, newFont: scriptFont, newImage: function (normal) { return {__file: pictureOf(normal), size: [32, 32]}; }, FontStyle: {REGULAR: "REGULAR", BOLD: "BOLD", ITALIC: "ITALIC", BOLDITALIC: "BOLDITALIC"}, applicationFonts: {},
    Alignment: {TOP: "top", BOTTOM: "bottom", LEFT: "left", RIGHT: "right", FILL: "fill", CENTER: "center"}, frameworkName: "Mondrian", version: "6.0.0", coreVersion: "6.0.0", events: {createEvent: function () { return {}; }}};

// ("dialog { text:'Title', ok: Button { text:'OK' } }")
function build(text, parent, more) {
    var at = 0, top = null;
    function space() { while (/\s/.test(text[at] || "")) at++; }
    function word() { space(); var m = /^[A-Za-z_$][\w$]*/.exec(text.slice(at)); if (!m) return ""; at += m[0].length; return m[0]; }
    function end() { var depth = 0, quote = "", start = at; for (; at < text.length; at++) { var c = text[at]; if (quote) { if (c === "\\") at++; else if (c === quote) quote = ""; } else if (c === "'" || c === '"') quote = c; else if ("[{(".indexOf(c) >= 0) depth++; else if ("]})".indexOf(c) >= 0) { if (!depth) break; depth--; } else if (c === "," && !depth) break; } return text.slice(start, at); }
    function one(type, into, name) {
        space(); at++;
        var v = [], kids = [];
        var made = null;
        function make(given) { made = into ? into.add(type.toLowerCase(), given.bounds, type.toLowerCase() === "image" || type.toLowerCase() === "iconbutton" ? given.image : given.items || given.text, given.properties) : new Window(type.toLowerCase(), given.text, given.bounds, given.properties); }
        var here = at, given = {};
        // (first the plain settings, then what lies in it)
        (function read(second) {
            for (;;) {
                space(); if (text[at] === ",") { at++; continue; } if (text[at] === "}" || at >= text.length) { at++; break; }
                var key = word(); if (!key) { at++; continue; } space(); at++; space();
                var inner = /^([A-Za-z]+)\s*\{/.exec(text.slice(at));
                if (inner && KINDS.indexOf(inner[1].toLowerCase()) >= 0) { if (second) { at += inner[1].length; var child = one(inner[1], made, key); made[key] = child; } else { at += inner[1].length; end(); } }
                else { var expression = end(); if (!second) given[key] = (0, eval)("(" + expression + ")"); }
            }
            if (!second) { var stop = at; make(given); at = here; read(true); at = stop; }
        })(false);
        for (var key in given) if (["bounds", "properties", "items"].indexOf(key) < 0 && !(key === "text" && (made.items || !into))) made[key] = given[key];
        if (name) made.name = made.name || name;
        return made;
    }
    var type = word();
    return one(type, parent, "");
}

// ------------------------------------------------------------- what Qt's engine lacks
function add(target, name, work) { if (!target[name]) define(target, name, work); }
add(Object, "fromEntries", function (list) { var out = {}; for (var pair of list) out[pair[0]] = pair[1]; return out; });
add(Array.prototype, "flat", function (deep) { deep = deep === undefined ? 1 : deep; return this.reduce(function (out, one) { return out.concat(Array.isArray(one) && deep > 0 ? one.flat(deep - 1) : [one]); }, []); });
add(Array.prototype, "flatMap", function (work, own) { return this.map(work, own).flat(1); });
add(Array.prototype, "at", function (n) { n = Math.trunc(n) || 0; return this[n < 0 ? this.length + n : n]; });
add(Array.prototype, "findLast", function (work) { for (var i = this.length - 1; i >= 0; i--) if (work(this[i], i, this)) return this[i]; });
add(String.prototype, "at", function (n) { n = Math.trunc(n) || 0; return this[n < 0 ? this.length + n : n]; });
add(String.prototype, "replaceAll", function (from, to) { if (from instanceof RegExp) return this.replace(from, to); var out = "", rest = String(this), at; from = String(from); while (from && (at = rest.indexOf(from)) >= 0) { out += rest.slice(0, at) + (typeof to === "function" ? to(from) : to); rest = rest.slice(at + from.length); } return out + rest; });
add(String.prototype, "matchAll", function (regex) { var out = [], m, r = new RegExp(regex.source, regex.flags.indexOf("g") < 0 ? regex.flags + "g" : regex.flags); while ((m = r.exec(this))) { out.push(m); if (!m[0]) r.lastIndex++; } return out; });
add(String.prototype, "trimStart", function () { return this.replace(/^\s+/, ""); });
add(String.prototype, "trimEnd", function () { return this.replace(/\s+$/, ""); });
global.globalThis = global.window = global;
global.console = {};
["log", "info", "warn", "error", "debug", "dir", "trace", "table", "group", "groupEnd", "time", "timeEnd", "assert"].forEach(function (name) { console[name] = function () { bridge.log(Array.prototype.slice.call(arguments).map(function (one) { return typeof one === "string" ? one : one instanceof Error ? String(one) : source(one, 0); }).join(" ") + "\n"); }; });

// ------------------------------------------------------------- promises that are kept right away
var uxp = false, jobs = [], timers = [], count = 0, NativePromise = global.Promise;
function Later(work) {
    var own = this; this.state = 0; this.v = undefined; this.waiting = [];
    function settle(state, v) { if (own.state) return; own.state = state; own.v = v; own.waiting.forEach(function (one) { jobs.push(one); }); own.waiting = []; }
    function fulfil(v) { if (v === own) return refuse(new TypeError("A promise can't wait for itself.")); if (v && (typeof v === "object" || typeof v === "function") && v[HANDLE] === undefined && typeof v.then === "function") { var said = false; try { v.then(function (x) { if (!said) { said = true; fulfil(x); } }, function (e) { if (!said) { said = true; refuse(e); } }); } catch (e) { if (!said) refuse(e); } } else settle(1, v); }
    function refuse(e) { settle(2, e); }
    try { work(fulfil, refuse); } catch (e) { refuse(e); }
}
Later.prototype.then = function (good, bad) {
    var from = this; this.heard = true;
    return new Later(function (fulfil, refuse) {
        function go() { var work = from.state === 1 ? good : bad; if (typeof work !== "function") return from.state === 1 ? fulfil(from.v) : refuse(from.v); try { fulfil(work(from.v)); } catch (e) { refuse(e); } }
        if (from.state) jobs.push(go); else from.waiting.push(go);
    });
};
Later.prototype.catch = function (bad) { return this.then(undefined, bad); };
Later.prototype.finally = function (work) { return this.then(function (v) { work(); return v; }, function (e) { work(); throw e; }); };
Later.resolve = function (v) { return v instanceof Later ? v : new Later(function (good) { good(v); }); };
Later.reject = function (e) { return new Later(function (_good, bad) { bad(e); }); };
Later.all = function (list) { return new Later(function (good, bad) { var out = [], left = 0, i = 0; for (var one of list) (function (at) { left++; Later.resolve(one).then(function (v) { out[at] = v; if (!--left) good(out); }, bad); })(i++); if (!left) good(out); }); };
Later.allSettled = function (list) { return Later.all(Array.from(list).map(function (one) { return Later.resolve(one).then(function (v) { return {status: "fulfilled", value: v}; }, function (e) { return {status: "rejected", reason: e}; }); })); };
Later.race = Later.any = function (list) { return new Later(function (good, bad) { for (var one of list) Later.resolve(one).then(good, bad); }); };
if (bridge.web) Later = NativePromise;
function turn() {
    if (jobs.length) { jobs.shift()(); return true; }
    if (!timers.length) return false;
    timers.sort(function (a, b) { return a.at - b.at; });
    var next = timers[0], wait = next.at - Date.now();
    if (wait > 0) bridge.sleep(wait);
    if (next.every === undefined) timers.shift(); else next.at = Date.now() + Math.max(4, next.every);
    next.work.apply(null, next.args);
    return true;
}
global.__await = function (v) {
    if (!v || typeof v !== "object" && typeof v !== "function" || v[HANDLE] !== undefined || typeof v.then !== "function") return v;
    var p = v instanceof Later ? v : Later.resolve(v);
    p.heard = true;
    while (!p.state) if (!turn()) throw new Error("The script waits for something that never comes.");
    if (p.state === 2) throw p.v;
    return p.v;
};
global.__async = function (work) { try { return Later.resolve(work()); } catch (e) { return Later.reject(e); } };
global.__each = function (list) { var out = []; if (list[Symbol.iterator]) for (var one of list) out.push(__await(one)); return out; };
global.__rest = function (from, names) { var out = {}; for (var key of Object.keys(from)) if (names.indexOf(key) < 0) out[key] = from[key]; return out; };
global.setTimeout = function (work, ms) { timers.push({id: ++count, work: work, at: Date.now() + (Number(ms) || 0), args: Array.prototype.slice.call(arguments, 2)}); return count; };
global.setInterval = function (work, ms) { timers.push({id: ++count, work: work, at: Date.now() + (Number(ms) || 0), every: Number(ms) || 0, args: Array.prototype.slice.call(arguments, 2)}); return count; };
global.clearTimeout = global.clearInterval = function (id) { timers = timers.filter(function (one) { return one.id !== id; }); };
global.setImmediate = function (work) { return setTimeout(work, 0); };
global.queueMicrotask = function (work) { jobs.push(work); };
global.requestAnimationFrame = function (work) { return setTimeout(function () { work(Date.now()); }, 16); };
global.performance = {now: function () { return Date.now() - steps; }};

// ------------------------------------------------------------- UXP: require("photoshop"), require("uxp") ...

function names(kind, list) { var out = {}; list.split(" ").forEach(function (one) { var pair = one.split("="); out[pair[0]] = pair[1] || pair[0].toLowerCase().replace(/_(.)/g, function (_m, c) { return c.toUpperCase(); }); }); return out; }
var uxpConstants = {
    BlendMode: names("", "NORMAL DISSOLVE DARKEN MULTIPLY COLORBURN=colorBurn LINEARBURN=linearBurn DARKERCOLOR=darkerColor LIGHTEN SCREEN COLORDODGE=colorDodge LINEARDODGE=linearDodge LIGHTERCOLOR=lighterColor OVERLAY SOFTLIGHT=softLight HARDLIGHT=hardLight VIVIDLIGHT=vividLight LINEARLIGHT=linearLight PINLIGHT=pinLight HARDMIX=hardMix DIFFERENCE EXCLUSION SUBTRACT=blendSubtraction DIVIDE=blendDivide HUE SATURATION COLORBLEND=color LUMINOSITY PASSTHROUGH=passThrough"),
    LayerKind: names("", "NORMAL=pixel PIXEL TEXT GROUP SOLIDFILL=solidColor GRADIENTFILL=gradientFill PATTERNFILL=pattern SMARTOBJECT=smartObject LEVELS CURVES COLORBALANCE=colorBalance BRIGHTNESSCONTRAST=brightnessContrast HUESATURATION=hueSaturation SELECTIVECOLOR=selectiveColor CHANNELMIXER=channelMixer GRADIENTMAP=gradientMap PHOTOFILTER=photoFilter INVERSION=inversion THRESHOLD POSTERIZE EXPOSURE VIBRANCE BLACKANDWHITE=blackAndWhite COLORLOOKUP=colorLookup VIDEO THREED=3dLayer"),
    AnchorPosition: names("", "TOPLEFT=topLeft TOPCENTER=topCenter TOPRIGHT=topRight MIDDLELEFT=middleLeft MIDDLECENTER=middleCenter MIDDLERIGHT=middleRight BOTTOMLEFT=bottomLeft BOTTOMCENTER=bottomCenter BOTTOMRIGHT=bottomRight"),
    ElementPlacement: names("", "PLACEBEFORE=placeBefore PLACEAFTER=placeAfter PLACEINSIDE=placeInside PLACEATBEGINNING=placeAtBeginning PLACEATEND=placeAtEnd"), SaveOptions: names("", "SAVECHANGES=saveChanges DONOTSAVECHANGES=doNotSaveChanges PROMPTTOSAVECHANGES=promptToSaveChanges"),
    NewDocumentMode: names("", "RGB=RGBColorMode GRAYSCALE=grayscaleMode CMYK=CMYKColorMode LAB=labColorMode BITMAP=bitmapMode"), DocumentFill: names("", "WHITE BACKGROUNDCOLOR=backgroundColor TRANSPARENT=transparency BLACK COLOR"), Orientation: names("", "LANDSCAPE PORTRAIT"),
    Direction: names("", "HORIZONTAL VERTICAL"), SelectionType: names("", "REPLACE EXTEND DIMINISH INTERSECT"), TrimType: names("", "TRANSPARENT=transparent TOPLEFT=topLeft BOTTOMRIGHT=bottomRight"), DialogModes: names("", "ALL=display ERROR=dontDisplay NO=silent"),
    NoiseDistribution: names("", "UNIFORM GAUSSIAN"), RadialBlurMethod: names("", "SPIN ZOOM"), RasterizeType: names("", "ENTIRELAYER=entireLayer FILLCONTENT=fillContent LAYERCLIPPINGPATH LINKEDLAYERS SHAPE TEXTCONTENTS=textContents"),
    ResampleMethod: names("", "BICUBIC BILINEAR NEARESTNEIGHBOR=nearestNeighbor NONE AUTOMATIC BICUBICAUTOMATIC BICUBICSHARPER BICUBICSMOOTHER PRESERVEDETAILS"), Justification: names("", "LEFT CENTER RIGHT LEFTJUSTIFIED=leftJustified CENTERJUSTIFIED=centerJustified RIGHTJUSTIFIED=rightJustified FULLYJUSTIFIED=fullyJustified"),
    BitsPerChannelType: names("", "ONE EIGHT SIXTEEN THIRTYTWO=thirtyTwo"), ChannelType: names("", "COMPONENT MASKEDAREA=maskedAreas SELECTEDAREA=selectedAreas SPOTCOLOR=spotColor"), StrokeLocation: names("", "INSIDE CENTER OUTSIDE"), LabelColors: names("", "NONE RED ORANGE YELLOW GREEN BLUE VIOLET GRAY"),
    OffsetUndefinedAreas: names("", "WRAPAROUND=wrap REPEATEDGEPIXELS=repeat SETTOBACKGROUND=background"), UndefinedAreas: names("", "WRAPAROUND=wrap REPEATEDGEPIXELS=repeat"), WaveType: names("", "SINE SQUARE TRIANGULAR"), RippleSize: names("", "SMALL MEDIUM LARGE"), InterpolationMethod: names("", "BICUBIC BILINEAR NEARESTNEIGHBOR=nearestNeighbor AUTOMATIC"),
    ZigZagType: names("", "AROUNDCENTER=aroundCenter OUTFROMCENTER=outFromCenter PONDRIPPLES=pondRipples"), SpherizeMode: names("", "NORMAL HORIZONTAL VERTICAL"), PolarConversionType: names("", "POLARTORECTANGULAR=polarToRectangular RECTANGULARTOPOLAR=rectangularToPolar"), ColorConversionModel: names("", "RGB CMYK LAB GRAYSCALE")};
global.__names = uxpConstants;

function play(commands) { return ask("play", JSON.stringify(commands)); }
function Pixels(d, buffer) { this.width = d.width; this.height = d.height; this.components = d.components; this.componentSize = d.componentSize; this.colorSpace = d.colorSpace || "RGB"; this.colorProfile = "sRGB IEC61966-2.1"; this.pixelFormat = this.components === 4 ? "RGBA" : this.components === 3 ? "RGB" : "Grayscale"; this.hasAlpha = this.components === 4 || this.components === 2; this.isChunky = true; this.type = "image/uncompressed"; this.__b = buffer; }
Pixels.prototype.getData = function () { var v = this.componentSize === 16 ? new Uint16Array(this.__b.slice(0)) : this.componentSize === 32 ? new Float32Array(this.__b.slice(0)) : new Uint8Array(this.__b.slice(0)); return Later.resolve(v); };
Pixels.prototype.dispose = function () { this.__b = null; return Later.resolve(); };
function pixels(kind, options) { options = options || {}; var said = JSON.parse(bridge.pixels(kind, JSON.stringify(plain(options)))); if (said.$x) throw failure(said); var made = new Pixels(said, bridge.taken()); return Later.resolve({imageData: made, sourceBounds: said.sourceBounds, level: 0}); }
function put(kind, options) { var image = options.imageData; var rest = Object.assign({}, options); delete rest.imageData; rest.size = [image.width, image.height, image.components, image.componentSize]; var said = JSON.parse(bridge.put(kind, JSON.stringify(plain(rest).$d), image.__b)); if (said && said.$x) throw failure(said); return Later.resolve(); }

var hostControl = {suspendHistory: function (o) { return Later.resolve(ask("together", o && o.name) ? 1 : 2); }, resumeHistory: function (id) { if (id !== 2) ask("apart"); return Later.resolve(); }, registerAutoCloseDocument: function () { return Later.resolve(); }, unregisterAutoCloseDocument: function () { return Later.resolve(); }};
function core_() {
    return {
        executeAsModal: function (work, options) { return __async(function () { return __await(work({isCancelled: false, mode: "modal", uiMode: "never", reportProgress: function (d) { if (d && d.value !== undefined) app.updateProgress(d.value, 1); }, hostControl: hostControl}, options && options.descriptor)); }); },
        showAlert: function (v) { alert(v && typeof v === "object" ? v.message : v); return Later.resolve(); }, performMenuCommand: function (d) { var name = {1060: "fitOnScreen"}[d.commandID]; if (!name) throw failure({$x: "The script uses a command of Photoshop's menus, which isn't there here."}); return Later.resolve(true); },
        getMenuCommandState: function () { return Later.resolve([true]); }, getMenuCommandTitle: function () { return Later.resolve(""); }, isModal: function () { return true; }, redrawDocument: function () { return Later.resolve(); }, suppressResizeGripper: function () {}, apiVersion: 2,
        calculateDialogSize: function (v) { return v; }, getActiveTool: function () { return {title: app.currentTool, key: app.currentTool}; }, addNotificationListener: function () {}, removeNotificationListener: function () {}, executionMode: "modal", historySuspended: false,
        createTemporaryDocument: function (d) { return Later.resolve(app.createDocument(d)); }, getLayerTree: function (d) { return Later.resolve(ask("layertree", d || {})); }, getCPUInfo: function () { return {logicalCores: 8}; }, setExecutionMode: function () { return Later.resolve(); }, convertColor: function (v) { return v; }
    };
}
function Entry(d) { Object.assign(this, d); this.isEntry = true; this.url = "file:/" + d.nativePath; this.provider = fs_; }
Entry.prototype = {
    read: function (o) { return __async(function () { if (o && o.format === formats.binary) return bridge.readBytes(this.nativePath); return ask("readText", this.nativePath); }.bind(this)); },
    write: function (data, o) { return __async(function () { if (typeof data === "string") ask("writeText", this.nativePath, data, !!(o && o.append)); else got(bridge.writeBytes(this.nativePath, data.buffer ? data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength) : data)); return data.length || data.byteLength || 0; }.bind(this)); },
    getEntries: function () { return Later.resolve(ask("entries", this.nativePath).map(entry)); }, getEntry: function (name) { return __async(function () { return entry(ask("entry", this.nativePath, name, "")); }.bind(this)); },
    createFile: function (name, o) { return __async(function () { return entry(ask("entry", this.nativePath, name, o && o.overwrite ? "file!" : "file")); }.bind(this)); }, createFolder: function (name) { return __async(function () { return entry(ask("entry", this.nativePath, name, "folder")); }.bind(this)); },
    createEntry: function (name, o) { return o && o.type === "folder" ? this.createFolder(name) : this.createFile(name, o); }, "delete": function () { return __async(function () { ask("drop", this.nativePath); return 0; }.bind(this)); }, renameEntry: function (one, name) { return __async(function () { ask("moved", one.nativePath, this.nativePath, name); }.bind(this)); },
    copyTo: function (folder, o) { return __async(function () { return entry(ask("copied", this.nativePath, folder.nativePath, o && o.newName || this.name, !!(o && o.overwrite))); }.bind(this)); }, moveTo: function (folder, o) { return __async(function () { ask("moved", this.nativePath, folder.nativePath, o && o.newName || this.name); }.bind(this)); },
    getMetadata: function () { return Later.resolve(ask("metadata", this.nativePath)); }, toString: function () { return this.nativePath; }};
function entry(d) { return d ? new Entry(d) : null; }
var formats = {utf8: "utf8", binary: "binary"};
var fs_ = {
    getFileForOpening: function (o) { return __async(function () { var found = ask("pick", o && o.types || [], !!(o && o.allowMultiple)); return found && found.length ? o && o.allowMultiple ? found.map(entry) : entry(found[0]) : o && o.allowMultiple ? [] : null; }); },
    getFileForSaving: function (name, o) { return __async(function () { return entry(ask("pickNew", String(name || ""), o && o.types || [])); }); }, getFolder: function () { return __async(function () { return entry(ask("pickFolder")); }); },
    getTemporaryFolder: function () { return Later.resolve(entry(ask("own", "temp"))); }, getDataFolder: function () { return Later.resolve(entry(ask("own", "data"))); }, getPluginFolder: function () { return Later.resolve(entry(ask("own", "plugin"))); },
    createSessionToken: function (one) { return one.nativePath; }, createPersistentToken: function (one) { return Later.resolve(one.nativePath); }, getEntryForPersistentToken: function (path) { return __async(function () { return entry(ask("entry", path, "", "")); }); }, getEntryForSessionToken: function (path) { return entry(ask("entry", path, "", "")); },
    getNativePath: function (one) { return one.nativePath; }, getFsUrl: function (one) { return one.url; }, getEntryWithUrl: function (url) { return __async(function () { return entry(ask("entry", String(url).replace(/^file:\/*/, ""), "", "")); }); }, createEntryWithUrl: function (url) { return __async(function () { return entry(ask("entry", String(url).replace(/^file:\/*/, ""), "", "file!")); }); },
    isFileSystemProvider: true};
var kept = {};
function storage(name) { return {getItem: function (key) { var v = ask("kept", String(key)); return v === undefined ? null : v; }, setItem: function (key, v) { ask("keep", String(key), String(v)); }, removeItem: function (key) { ask("keep", String(key), null); }, clear: function () { ask("keep", "", null); }, get length() { return 0; }, key: function () { return null; }}; }
global.localStorage = global.sessionStorage = storage("local");
var modules = {
    photoshop: function () { var photoshop = {app: app, core: core_(), action: {batchPlay: function (list) { return __async(function () { return play(list); }); }, validateReference: function () { return true; }, getIDFromString: function (text) { return app.stringIDToTypeID(text); }, recordAction: function () {}, addNotificationListener: function () { return Later.resolve(); }, removeNotificationListener: function () { return Later.resolve(); }},
        constants: uxpConstants, imaging: {getPixels: function (o) { return pixels("layer", o); }, getSelection: function (o) { return pixels("selection", o); }, getLayerMask: function (o) { return pixels("mask", o); }, putPixels: function (o) { return __async(function () { return put("layer", o); }); }, putSelection: function (o) { return __async(function () { return put("selection", o); }); }, putLayerMask: function (o) { return __async(function () { return put("mask", o); }); },
        createImageDataFromBuffer: function (data, o) { var size = data.BYTES_PER_ELEMENT * 8 || 8; return Later.resolve(new Pixels(Object.assign({componentSize: size}, o, {components: o.components || Math.round(data.length / o.width / o.height)}), data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength))); }, encodeImageData: refused("encodeImageData")}};
        return photoshop; },
    uxp: function () { return {storage: {localFileSystem: fs_, formats: formats, types: {file: "file", folder: "folder"}, modes: {readOnly: "readOnly", readWrite: "readWrite"}, domains: {userDesktop: "desktop", userDocuments: "documents"}, fileTypes: {all: ["*"], images: ["jpg", "jpeg", "png", "gif", "bmp", "psd", "tga", "tif", "tiff", "dds"], text: ["txt", "json", "xml", "csv"]}, File: Entry, Folder: Entry, Entry: Entry,
        secureStorage: {getItem: function (key) { return Later.resolve(localStorage.getItem(key)); }, setItem: function (key, v) { localStorage.setItem(key, v); return Later.resolve(); }, removeItem: function (key) { localStorage.removeItem(key); return Later.resolve(); }}}, shell: {openExternal: refused("Opening web pages"), openPath: refused("Opening files in other programs")},
        host: {name: "Photoshop", version: "26.0.0", uiLocale: "en_US"}, versions: {uxp: "uxp-8.0.0", plugin: "1.0.0"}, script: {args: [], setResult: function () {}, executionContext: {}}, entrypoints: {setup: function () {}, getPanel: function () { return {}; }}, os: {platform: function () { return bridge.windows() ? "win10" : "linux"; }}, dialog: {}, clipboard: {}, pluginManager: {plugins: new Set()}}; },
    fs: function () { function path(v) { return String(v).replace(/^file:\/*/, ""); } return {readFileSync: function (file, o) { var text = o === "utf8" || o === "utf-8" || o && /utf-?8/.test(o.encoding || ""); return text ? ask("readText", path(file)) : bridge.readBytes(path(file)); }, writeFileSync: function (file, data) { entry(ask("entry", path(file), "", "file!")).write(data); }, existsSync: function (file) { return ask("exists", path(file)); },
        readFile: function (file, o) { var own = this; return __async(function () { return own.readFileSync(file, o); }); }, writeFile: function (file, data) { var own = this; return __async(function () { own.writeFileSync(file, data); }); }, readdir: function (folder) { return Later.resolve(ask("entries", path(folder)).map(function (one) { return one.name; })); }, mkdir: function (folder) { ask("entry", path(folder), "", "folder"); return Later.resolve(); },
        unlink: function (file) { ask("drop", path(file)); return Later.resolve(); }, lstat: function (file) { return Later.resolve(ask("metadata", path(file))); }}; },
    os: function () { return {platform: function () { return bridge.windows() ? "win32" : "linux"; }, homedir: function () { return ask("special", "myDocuments").fsName; }, EOL: bridge.windows() ? "\r\n" : "\n", arch: function () { return "x64"; }, release: function () { return ""; }, tmpdir: function () { return ask("own", "temp").nativePath; }}; },
    path: function () { return {join: function () { return Array.prototype.slice.call(arguments).join("/").replace(/[\\/]+/g, "/"); }, basename: function (p, ext) { var n = String(p).split(/[\\/]/).pop(); return ext && n.slice(-ext.length) === ext ? n.slice(0, -ext.length) : n; }, dirname: function (p) { return String(p).replace(/[\\/][^\\/]*$/, ""); }, extname: function (p) { var m = /\.[^.\\/]+$/.exec(p); return m ? m[0] : ""; }, sep: "/"}; }
};
global.require = function (name) {
    name = String(name);
    if (kept[name]) return kept[name];
    if (modules[name]) return kept[name] = modules[name]();
    if (/^[.\/]/.test(name)) { var found = ask("module", name); var module = {exports: {}}; kept[name] = module.exports; run("(function (module, exports) {" + found + "\n})", true)(module, module.exports); return kept[name] = module.exports; }
    throw failure({$x: "The module “" + name + "” isn't there."});
};
global.fetch = function () { return Later.reject(failure({$x: "The network isn't available to scripts here."})); };
global.XMLHttpRequest = global.WebSocket = refused("The network");

// ------------------------------------------------------------- HTML dialogs: as far as a script's own window needs it
function Node_(tag) { this.tagName = tag.toUpperCase(); this.childNodes = []; this.parentNode = null; this.attributes_ = {}; this.style = {setProperty: function (k, v) { this[k] = v; }}; this.__listeners = {}; this.__text = ""; this.dataset = {}; var own = this; this.classList = {add: function () { own.className = (own.className + " " + Array.prototype.slice.call(arguments).join(" ")).trim(); }, remove: function (name) { own.className = own.className.split(/\s+/).filter(function (x) { return x !== name; }).join(" "); }, contains: function (name) { return own.className.split(/\s+/).indexOf(name) >= 0; }, toggle: function (name) { if (this.contains(name)) this.remove(name); else this.add(name); }}; }
var VOID = /^(input|br|hr|img|meta|link|sp-divider)$/i;
Node_.prototype = {
    appendChild: function (one) { if (one.parentNode) one.remove(); one.parentNode = this; this.childNodes.push(one); return one; }, append: function () { for (var i = 0; i < arguments.length; i++) this.appendChild(typeof arguments[i] === "string" ? textNode(arguments[i]) : arguments[i]); }, prepend: function (one) { this.appendChild(one); this.childNodes.unshift(this.childNodes.pop()); },
    insertBefore: function (one, before) { this.appendChild(one); this.childNodes.pop(); var at = this.childNodes.indexOf(before); this.childNodes.splice(at < 0 ? this.childNodes.length : at, 0, one); return one; }, removeChild: function (one) { this.childNodes = this.childNodes.filter(function (x) { return x !== one; }); one.parentNode = null; return one; }, remove: function () { if (this.parentNode) this.parentNode.removeChild(this); },
    setAttribute: function (name, v) { this.attributes_[name.toLowerCase()] = String(v); if (this.__part) this.__sync(); }, getAttribute: function (name) { var v = this.attributes_[name.toLowerCase()]; return v === undefined ? null : v; }, hasAttribute: function (name) { return name.toLowerCase() in this.attributes_; }, removeAttribute: function (name) { delete this.attributes_[name.toLowerCase()]; if (this.__part) this.__sync(); },
    addEventListener: function (name, work) { (this.__listeners[name] = this.__listeners[name] || []).push(work); }, removeEventListener: function (name, work) { this.__listeners[name] = (this.__listeners[name] || []).filter(function (x) { return x !== work; }); }, dispatchEvent: function (event) { this.__fire(event.type); return true; }, click: function () { this.__fire("click"); }, focus: function () {}, blur: function () {},
    __fire: function (name) { var event = {type: name, target: this, currentTarget: this, preventDefault: function () { this.defaultPrevented = true; }, stopPropagation: function () {}, key: ""}; for (var at = this; at; at = at.parentNode) { event.currentTarget = at; if (typeof at["on" + name] === "function") at["on" + name](event); (at.__listeners[name] || []).forEach(function (work) { work.call(at, event); }); } return event; },
    __all: function () { var out = []; (function go(one) { one.childNodes.forEach(function (x) { if (x.tagName !== "#TEXT") out.push(x); go(x); }); })(this); return out; },
    matches: function (rule) { return String(rule).split(",").some(function (part) { var words = part.trim().split(/\s+(?![^\[]*\])|\s*>\s*/), at = this; function is(one, word) { var m = word.match(/[#.]?[\w\-]+|\[[^\]]+\]|\*/g) || []; return m.every(function (x) { if (x === "*") return true; if (x[0] === "#") return one.id === x.slice(1); if (x[0] === ".") return one.classList.contains(x.slice(1)); if (x[0] === "[") { var p = /^\[([\w\-]+)(?:[~|^$*]?=["']?(.*?)["']?)?\]$/.exec(x); return p && (p[2] === undefined ? one.hasAttribute(p[1]) : one.getAttribute(p[1]) === p[2]); } return one.tagName === x.toUpperCase(); }); } if (!is(at, words.pop())) return false; while (words.length) { var word = words.pop(); at = at.parentNode; while (at && !is(at, word)) at = at.parentNode; if (!at) return false; } return true; }, this); },
    querySelectorAll: function (rule) { return this.__all().filter(function (one) { return one.matches(rule); }); }, querySelector: function (rule) { return this.querySelectorAll(rule)[0] || null; }, getElementsByTagName: function (tag) { return this.querySelectorAll(tag); }, getElementsByClassName: function (name) { return this.querySelectorAll("." + name); }, closest: function (rule) { for (var at = this; at; at = at.parentNode) if (at.matches(rule)) return at; return null; },
    showModal: function () { return this.uxpShowModal(); }, show: function () { return this.uxpShowModal(); }, uxpShowModal: function (o) { var own = this; return __async(function () { return showHtml(own, o || {}); }); }, close: function (v) { this.returnValue = v; if (this.__window) this.__window.close(1); },
    __sync: function () { var part = this.__part; part.enabled = !this.disabled; var tag = this.__what; if (tag === "statictext" || tag === "button") part.text = this.textContent; else if (tag === "checkbox" || tag === "radiobutton") part.value = this.checked; }};
Node_.prototype.replaceChildren = function () { this.childNodes = []; this.append.apply(this, arguments); };
["id", "type", "name", "placeholder", "min", "max", "step", "src", "href", "title", "label"].forEach(function (name) { Object.defineProperty(Node_.prototype, name, {configurable: true, get: function () { return this.attributes_[name] || ""; }, set: function (v) { this.attributes_[name] = String(v); }}); });
Object.defineProperty(Node_.prototype, "className", {configurable: true, get: function () { return this.attributes_["class"] || ""; }, set: function (v) { this.attributes_["class"] = String(v); }});
["disabled", "checked", "selected", "hidden", "multiple"].forEach(function (name) { Object.defineProperty(Node_.prototype, name, {configurable: true, get: function () { return name in this.attributes_; }, set: function (v) { if (v) this.attributes_[name] = ""; else delete this.attributes_[name]; if (this.__part) this.__sync(); }}); });
Object.defineProperty(Node_.prototype, "children", {configurable: true, get: function () { return this.childNodes.filter(function (one) { return one.tagName !== "#TEXT"; }); }});
Object.defineProperty(Node_.prototype, "parentElement", {configurable: true, get: function () { return this.parentNode; }});
Object.defineProperty(Node_.prototype, "firstChild", {configurable: true, get: function () { return this.childNodes[0] || null; }});
Object.defineProperty(Node_.prototype, "textContent", {configurable: true, get: function () { return this.tagName === "#TEXT" ? this.__text : this.childNodes.map(function (one) { return one.textContent; }).join(""); }, set: function (v) { if (this.tagName === "#TEXT") this.__text = String(v); else this.childNodes = [textNode(String(v))]; if (this.__part) this.__sync(); }});
Object.defineProperty(Node_.prototype, "innerText", Object.getOwnPropertyDescriptor(Node_.prototype, "textContent"));
Object.defineProperty(Node_.prototype, "options", {configurable: true, get: function () { return this.querySelectorAll("option,sp-menu-item"); }});
Object.defineProperty(Node_.prototype, "selectedIndex", {configurable: true, get: function () { var at = this.options.findIndex(function (one) { return one.selected; }); return at < 0 && this.tagName === "SELECT" && this.options.length ? 0 : at; }, set: function (v) { this.options.forEach(function (one, at) { one.selected = at === v; }); if (this.__part) this.__part.selection = v; }});
Object.defineProperty(Node_.prototype, "value", {configurable: true, get: function () {
    if (/^(SELECT|SP-PICKER|SP-DROPDOWN|SP-MENU)$/.test(this.tagName)) { var one = this.options[this.selectedIndex]; return one ? one.hasAttribute("value") ? one.getAttribute("value") : one.textContent.trim() : ""; }
    var v = this.attributes_.value; return v === undefined ? this.tagName === "TEXTAREA" ? this.textContent : this.type === "range" ? "50" : "" : v;
}, set: function (v) { if (/^(SELECT|SP-PICKER|SP-DROPDOWN)$/.test(this.tagName)) { this.selectedIndex = this.options.findIndex(function (one) { return (one.getAttribute("value") || one.textContent.trim()) === String(v); }); return; } this.attributes_.value = String(v); if (this.__part) { if (this.__part.type === "edittext") this.__part.text = String(v); else this.__part.value = Number(v); } }});
Object.defineProperty(Node_.prototype, "valueAsNumber", {configurable: true, get: function () { return Number(this.value); }});
Object.defineProperty(Node_.prototype, "innerHTML", {configurable: true, get: function () { return this.childNodes.map(function (one) { return one.tagName === "#TEXT" ? one.__text : "<" + one.tagName.toLowerCase() + ">" + one.innerHTML + "</" + one.tagName.toLowerCase() + ">"; }).join(""); }, set: function (v) { this.childNodes = []; parse(String(v), this); }});
function textNode(text) { var one = new Node_("#text"); one.__text = text; return one; }
function unescape_(text) { return text.replace(/&(amp|lt|gt|quot|apos|nbsp|#\d+);/g, function (_m, w) { return w[0] === "#" ? String.fromCharCode(Number(w.slice(1))) : {amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " "}[w]; }); }
function parse(text, into) {
    var at = into, rule = /<!--[\s\S]*?-->|<(style|script)\b[\s\S]*?<\/\1\s*>|<\/([\w\-]+)\s*>|<([\w\-]+)((?:\s+[^\s=>\/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>|[^<]+/gi, m;
    while ((m = rule.exec(text))) {
        if (m[2]) { var up = at; while (up && up !== into && up.tagName !== m[2].toUpperCase()) up = up.parentNode; if (up && up !== into) at = up.parentNode; }
        else if (m[3]) { var one = new Node_(m[3]); (m[4] || "").replace(/([^\s=>\/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g, function (_all, name, a, b, c) { one.attributes_[name.toLowerCase()] = unescape_(a !== undefined ? a : b !== undefined ? b : c !== undefined ? c : ""); }); at.appendChild(one); if (!m[5] && !VOID.test(m[3])) at = one; }
        else if (!m[1] && m[0][0] !== "<" && /\S/.test(m[0])) at.appendChild(textNode(unescape_(m[0].replace(/\s+/g, " "))));
    }
}
function showHtml(dialog, options) {
    var win = new Window("dialog", options.title || ""), closed = false;
    win.alignChildren = "fill"; dialog.__window = win; dialog.returnValue = undefined;
    function part(into, what, text, node, more) { var made = into.add(what, undefined, text, more); node.__part = made; node.__what = what; made.enabled = !node.disabled; return made; }
    function inline(one) { return /^(SPAN|B|I|STRONG|EM|A|LABEL|SP-LABEL|SP-BODY|SP-DETAIL|SP-LINK|SMALL|CODE|U)$/.test(one.tagName) || one.tagName === "#TEXT"; }
    function plainText(one) { return one.childNodes.every(function (x) { return inline(x) && plainText(x); }); }
    function go(node, into) { node.childNodes.forEach(function (one) {
        var tag = one.tagName, made;
        if (one.hidden || one.style.display === "none") return;
        if (tag === "#TEXT") { if (one.__text.trim()) part(into, "statictext", one.__text.trim(), one); return; }
        if (tag === "INPUT" || tag === "SP-TEXTFIELD" || tag === "SP-CHECKBOX" || tag === "SP-SLIDER" || tag === "SP-RADIO" || tag === "TEXTAREA" || tag === "SP-TEXTAREA") {
            var type = tag === "SP-CHECKBOX" || tag === "SP-SWITCH" ? "checkbox" : tag === "SP-SLIDER" ? "range" : tag === "SP-RADIO" ? "radio" : one.type || "text";
            if (type === "checkbox" || type === "radio") { made = part(into, type === "radio" ? "radiobutton" : "checkbox", one.textContent.trim() || labelOf(dialog, one), one); made.value = one.checked; made.onClick = function () { if (type === "radio") dialog.querySelectorAll("input,sp-radio").forEach(function (x) { if ((x.type === "radio" || x.tagName === "SP-RADIO") && x.name === one.name) x.attributes_.checked === undefined || delete x.attributes_.checked; }); if (made.value) one.attributes_.checked = ""; else delete one.attributes_.checked; one.__fire("input"); one.__fire("change"); one.__fire("click"); }; }
            else if (type === "range") { var low = Number(one.min || 0), high = Number(one.max || 100), step = Number(one.step || 1); if (one.textContent.trim()) into.add("statictext", undefined, one.textContent.trim()); made = part(into, "slider", Number(one.value), one); made.minvalue = low; made.maxvalue = high; made.value = Number(one.value); made.onChanging = made.onChange = function () { one.attributes_.value = String(Math.round(made.value / step) * step); one.__fire("input"); one.__fire("change"); }; }
            else if (type === "button" || type === "submit") button(one, into, one.value);
            else if (type !== "hidden") { made = part(into, "edittext", one.value, one, {multiline: /AREA/.test(tag)}); made.characters = 24; made.onChanging = function () { one.attributes_.value = made.text; one.__fire("input"); }; made.onChange = function () { one.attributes_.value = made.text; one.__fire("change"); }; }
            return;
        }
        if (tag === "SELECT" || tag === "SP-PICKER" || tag === "SP-DROPDOWN") { made = part(into, "dropdownlist", one.options.map(function (x) { return x.textContent.trim(); }), one); if (one.selectedIndex >= 0) made.selection = one.selectedIndex; made.onChange = function () { one.options.forEach(function (x, at) { if (made.selection && made.selection.index === at) x.attributes_.selected = ""; else delete x.attributes_.selected; }); one.__fire("input"); one.__fire("change"); }; return; }
        if (tag === "BUTTON" || tag === "SP-BUTTON" || tag === "SP-ACTION-BUTTON") { button(one, into, one.textContent.trim()); return; }
        if (tag === "HR" || tag === "SP-DIVIDER" || tag === "BR") return;
        if (tag === "IMG") { part(into, "image", one.src, one); return; }
        if (tag === "LABEL" && one.getAttribute("for") && dialog.querySelector("#" + one.getAttribute("for")) && /checkbox|radio/.test(dialog.querySelector("#" + one.getAttribute("for")).type)) return;
        if (plainText(one)) { var text = one.textContent.trim(); if (text) { made = part(into, "statictext", text, one, {multiline: text.length > 60}); if (/^(H\d|SP-HEADING)$/.test(tag)) made.graphics.font = scriptFont("", "BOLD", 14); } return; }
        var across = tag === "FOOTER" || tag === "LABEL" || tag === "SP-BUTTON-GROUP" || /flex/.test(one.style.display || "") && !/column/.test(one.style.flexDirection || "") || /row/.test(one.className) || /display:\s*flex/.test(one.getAttribute("style") || "") && !/column/.test(one.getAttribute("style"));
        made = into.add("group"); made.orientation = across ? "row" : "column"; made.alignChildren = across ? ["left", "center"] : "fill"; go(one, made);
    }); }
    function button(one, into, text) { var made = part(into, "button", text, one); made.onClick = function () { var form = one.closest("form"), event = one.__fire("click"); if (form && !event.defaultPrevented && one.type !== "button") { form.__fire("submit"); if (form.getAttribute("method") === "dialog" && !closed) { dialog.returnValue = one.value; win.close(1); } } }; }
    go(dialog, win);
    win.onClose = function () { closed = true; };
    win.onShow = function () { jobs.splice(0).forEach(function (one) { one(); }); };
    var take = win.__take; win.__take = function (event) { take.call(win, event); while (jobs.length) jobs.shift()(); };
    var found = win.show();
    dialog.__all().concat([dialog]).forEach(function (one) { one.__part = undefined; });
    if (found === 2 && dialog.returnValue === undefined) { dialog.__fire("cancel"); dialog.returnValue = "reasonCanceled"; }
    dialog.__fire("close");
    return dialog.returnValue;
}
function labelOf(dialog, one) { var label = one.id && dialog.querySelectorAll("label").find(function (x) { return x.getAttribute("for") === one.id; }); return label ? label.textContent.trim() : ""; }
var body = new Node_("body"), head = new Node_("head");
global.document = {createElement: function (tag) { return new Node_(tag); }, createTextNode: textNode, body: body, head: head, documentElement: body, addEventListener: function () {}, removeEventListener: function () {}, querySelector: function (rule) { return body.querySelector(rule); }, querySelectorAll: function (rule) { return body.querySelectorAll(rule); }, getElementById: function (id) { return body.querySelector("#" + id); }, appendChild: function (one) { return body.appendChild(one); }, theme: {getCurrent: function () { return "dark"; }}};
global.HTMLElement = Node_; global.Event = global.CustomEvent = function (type, o) { this.type = type; Object.assign(this, o || {}); };

// ------------------------------------------------------------- starting a script
var run = function (text, whole) { return (0, eval)(whole ? prepared(text) : text); };
function prepared(text) { return bridge.prepared(text); }
global.eval = eval;
return {
    modern: function () { uxp = true; global.Promise = Later; },
    end: function () { for (var i = 0; i < 100000 && (jobs.length || timers.some(function (one) { return one.every === undefined; })); i++) turn(); while (bridge.stays() && open.length) { var last = open[open.length - 1], event = JSON.parse(bridge.event(last.__shown)); last.__take(event); while (jobs.length) jobs.shift()(); } open.slice().forEach(function (one) { one.onClose = undefined; one.close(); }); },
    plain: plain, alive: alive,
    attempt: function (text) { return (0, eval)(text); },
    settled: function (v) { return __await(v); }
};
})
