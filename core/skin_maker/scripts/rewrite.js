// Scripts for today's Photoshop use words that Qt's engine doesn't know: async and await, object spread, class fields, #private, ??=, catch without a
// name, import. This writes them in words it knows; the lines stay where they were, so that errors name the right one. Needs acorn (acorn.js).
(function (acorn, global) {
return function (source, modern) {
    var tree, options = {ecmaVersion: "latest", allowReturnOutsideFunction: true, allowAwaitOutsideFunction: true, allowHashBang: true, allowSuperOutsideMethod: true};
    try { tree = acorn.parse(source, Object.assign({sourceType: "script"}, options)); }
    catch (e) { if (!modern) return source; tree = acorn.parse(source, Object.assign({sourceType: "module"}, options)); }
    var temp = 0;

    function kids(node) {
        var out = [];
        for (var key in node) {
            if (key === "type" || key === "start" || key === "end" || key === "loc") continue;
            var v = node[key];
            if (Array.isArray(v)) v.forEach(function (one) { if (one && typeof one.type === "string") out.push(one); });
            else if (v && typeof v.type === "string") out.push(v);
        }
        if (node.type === "Property" && node.shorthand) out = out.slice(-1);
        if (node.type === "ExportSpecifier" || node.type === "ImportSpecifier") out = [];
        return out.sort(function (a, b) { return a.start - b.start; });
    }
    function plain(node, from, to) {                   // the text of a node with what its parts have become
        var out = "", at = from === undefined ? node.start : from, end = to === undefined ? node.end : to;
        kids(node).forEach(function (one) { if (one.start < at || one.end > end) return; out += source.slice(at, one.start) + text(one); at = one.end; });
        return out + source.slice(at, end);
    }
    function isPrivate(node) { return node && node.type === "PrivateIdentifier"; }
    function unasync(head) { return head.replace(/\basync\b(\s*)/, "$1"); }
    function works(node) {                             // a function: async ones give a promise
        if (!node.async) return plain(node);
        var body = node.body, arrow = node.type === "ArrowFunctionExpression", before = "", at = node.start;
        kids(node).forEach(function (one) { if (one === body) return; before += source.slice(at, one.start) + text(one); at = one.end; });
        before += source.slice(at, body.start);
        before = unasync(before);
        if (node.generator) return before + text(body);
        if (arrow && node.expression) { before = before.replace(/\($/, function (m) { return m; }); return before + "__async(() => (" + text(body) + "))"; }
        return arrow ? before + "__async(() => " + text(body) + ")" : before + "{ return __async(() => " + text(body) + "); }";
    }
    function spread(node) {                            // {a: 1, ...b} -> Object.assign({a: 1}, b)
        var out = "Object.assign({", at = node.start + 1, inside = true;
        node.properties.forEach(function (one, i) {
            var gap = source.slice(at, one.start).replace(/,/, "");
            if (one.type === "SpreadElement") { out += gap + (inside ? "}" : "") + ", " + text(one.argument); inside = false; }
            else { out += gap + (inside ? i && node.properties[i - 1].type !== "SpreadElement" ? ", " : "" : ", {") + text(one); inside = true; }
            at = one.end;
        });
        return out + source.slice(at, node.end - 1).replace(/,/, "") + (inside ? "}" : "") + ")";
    }
    function hasRest(p) { return p && p.type === "ObjectPattern" && p.properties.length && p.properties[p.properties.length - 1].type === "RestElement"; }
    function rest(p, from) {                           // {a, ...b} = from
        var last = p.properties[p.properties.length - 1], others = p.properties.slice(0, -1), names = others.map(function (one) { return one.computed ? text(one.key) : JSON.stringify(one.key.name === undefined ? String(one.key.value) : one.key.name); });
        return "{" + others.map(text).join(", ") + "} = " + from + ", " + text(last.argument) + " = __rest(" + from + ", [" + names.join(", ") + "])";
    }
    function params(node) { return node.params.some(hasRest); }
    function classes(node) {
        var fields = [], statics = [], body = node.body, out = "", at = body.start, made = null;
        body.body.forEach(function (one) {
            if (one.type === "PropertyDefinition") (one.static ? statics : fields).push(one);
            else if (one.type === "StaticBlock") statics.push(one);
            if (one.type === "MethodDefinition" && one.kind === "constructor") made = one;
        });
        function key(one) { return one.computed ? "[" + text(one.key) + "]" : isPrivate(one.key) ? ".__private_" + one.key.name : one.key.type === "Identifier" ? "." + one.key.name : "[" + source.slice(one.key.start, one.key.end) + "]"; }
        var starts = fields.map(function (one) { return "this" + key(one) + " = " + (one.value ? text(one.value) : "undefined") + ";"; }).join(" ");
        var lines = [];
        body.body.forEach(function (one) {
            out += source.slice(at, one.start); at = one.end;
            if (one.type === "PropertyDefinition" || one.type === "StaticBlock") { out += source.slice(one.start, one.end).replace(/[^\n]+/g, ""); return; }
            if (one !== made || !starts) { out += text(one); return; }
            var block = made.value.body, calls = node.superClass ? block.body.findIndex(function (s) { return s.type === "ExpressionStatement" && s.expression.type === "CallExpression" && s.expression.callee.type === "Super"; }) : -1;
            var spot = calls >= 0 ? block.body[calls].end : block.start + 1;
            out += plain(made, made.start, block.start) + "{" + plain(block, block.start + 1, spot) + " " + starts + plain(block, spot, block.end);
        });
        out += source.slice(at, body.end);
        if (starts && !made) out = "{ constructor(...all) { " + (node.superClass ? "super(...all); " : "") + starts + " } " + out.slice(1);
        var head = source.slice(node.start, body.start);
        if (node.superClass) head = source.slice(node.start, node.superClass.start) + text(node.superClass) + source.slice(node.superClass.end, body.start);
        var after = statics.map(function (one) { return one.type === "StaticBlock" ? "(function () {" + one.body.map(text).join(" ") + "}).call(C);" : "C" + key(one) + " = " + (one.value ? "(function () { return " + text(one.value) + "; }).call(C)" : "undefined") + ";"; }).join(" ");
        if (!after) return head + out;
        if (node.type === "ClassDeclaration") return head + out + "; (function (C) { " + after + " })(" + node.id.name + ");";
        return "(function (C) { " + after + " return C; })(" + head + out + ")";
    }
    var WORK = {
        FunctionDeclaration: full, FunctionExpression: full, ArrowFunctionExpression: full,
        AwaitExpression: function (node) { return "__await(" + source.slice(node.start + 5, node.argument.start) + text(node.argument) + ")"; },
        ForOfStatement: function (node) { return node.await ? "for (" + text(node.left) + " of __each(" + text(node.right) + ")" + source.slice(node.right.end, node.body.start) + text(node.body) : plain(node); },
        ObjectExpression: function (node) { return node.properties.some(function (one) { return one.type === "SpreadElement"; }) ? spread(node) : plain(node); },
        VariableDeclarator: function (node) { if (!hasRest(node.id) || !node.init) return plain(node); var name = "__t" + ++temp; return name + " = " + text(node.init) + ", " + rest(node.id, name); },
        AssignmentExpression: function (node) {
            if (node.operator === "??=" || node.operator === "||=" || node.operator === "&&=") { var left = text(node.left); return "(" + left + " " + node.operator.slice(0, 2) + " (" + left + " = " + text(node.right) + "))"; }
            return plain(node);
        },
        CatchClause: function (node) { return node.param ? plain(node) : "catch (__e) " + text(node.body); },
        ClassDeclaration: function (node) { return classes(node); }, ClassExpression: function (node) { return classes(node); },
        PrivateIdentifier: function (node) { return "__private_" + node.name; },
        Property: function (node) { return node.method && node.value.async ? method(node) : node.shorthand && node.value.type === "Identifier" ? source.slice(node.start, node.end) : plain(node); },
        MethodDefinition: function (node) { return node.value.async ? method(node) : plain(node); },
        Literal: function (node) {
            if (node.regex && /[sdvy]/.test(node.regex.flags)) {
                var flags = node.regex.flags.replace(/[sdvy]/g, ""), pattern = node.regex.pattern;
                if (/s/.test(node.regex.flags)) pattern = pattern.replace(/\\.|\[(?:\\.|[^\]])*\]|\./g, function (m) { return m === "." ? "[\\s\\S]" : m; });
                return "/" + pattern + "/" + flags;
            }
            if (/^0\d+$/.test(node.raw) || typeof node.value === "string" && /\\[1-7]|\\0\d/.test(node.raw)) return JSON.stringify(node.value);
            return source.slice(node.start, node.end);
        },
        CallExpression: function (node) {                // suspendHistory("name", "work()"): the text has to see what is there where it is called
            var name = node.callee.type === "MemberExpression" && !node.callee.computed ? node.callee.property.name : "", last = node.arguments[node.arguments.length - 1];
            if (modern || !/^(suspendHistory|doProgress|doForcedProgress|doProgressTask|doProgressSubTask)$/.test(name) || !last || /Function/.test(last.type)) return plain(node);
            var out = plain(node, node.start, last.start), v = "__t" + ++temp;
            return out + "((" + v + ") => typeof " + v + " === 'function' ? " + v + " : () => eval(" + v + "))(" + text(last) + ")" + source.slice(last.end, node.end);
        },
        // (in strict code Qt's engine forgets the "a =" of "return a = b ? c() : d()": so no code is strict, and in classes, which always are, it is hidden)
        ExpressionStatement: function (node) { return node.directive === "use strict" ? '"";' : plain(node); },
        ReturnStatement: function (node) { var a = node.argument; return a && a.type === "AssignmentExpression" && /Conditional|Logical/.test(a.right.type) ? "return [" + text(a) + "][0];" : plain(node); },
        ImportDeclaration: function (node) {
            var from = "require(" + source.slice(node.source.start, node.source.end) + ")", names = [], out = [];
            node.specifiers.forEach(function (one) { if (one.type === "ImportSpecifier") names.push((one.imported.name || JSON.stringify(one.imported.value)) + ": " + one.local.name); else out.push("const " + one.local.name + " = " + from + (one.type === "ImportDefaultSpecifier" ? "" : "") + ";"); });
            if (names.length) out.push("const {" + names.join(", ") + "} = " + from + ";");
            return out.join(" ") || from + ";";
        },
        ExportNamedDeclaration: function (node) { return node.declaration ? text(node.declaration) : ""; },
        ExportDefaultDeclaration: function (node) { return /Declaration/.test(node.declaration.type) && node.declaration.id ? text(node.declaration) : "(" + text(node.declaration) + ");"; }
    };
    function full(node) {
        if (!params(node)) return works(node);
        var names = [], changed = [];                 // (function f({a, ...b}) -> function f(x) { const {a} = x, b = ...; )
        node.params.forEach(function (p) { if (hasRest(p)) { var name = "__t" + ++temp; names.push(name); changed.push("const " + rest(p, name) + ";"); } else names.push(text(p)); });
        var arrow = node.type === "ArrowFunctionExpression", body = arrow && node.expression ? "{ " + changed.join(" ") + " return (" + text(node.body) + "); }" : "{ " + changed.join(" ") + plain(node.body, node.body.start + 1);
        if (node.async) body = (arrow ? "" : "{ return ") + "__async(() => " + body + ")" + (arrow ? "" : "; }");
        return arrow ? "(" + names.join(", ") + ") => " + body : "function " + (node.id ? node.id.name : "") + "(" + names.join(", ") + ") " + body;
    }
    function method(node) {                            // async name(a) { ... }
        var body = node.value.body;
        return unasync(plain(node, node.start, body.start)) + "{ return __async(() => " + text(body) + "); }";
    }
    // (ExtendScript knows functions declared in an if or a try everywhere around it; Qt's engine only inside. So they are handed out.)
    var out_ = new Map(), into = new Map();
    function collect(body, all) {                     // the functions in the blocks of one function
        var own = {}, found = [];
        body.forEach(function (one) { if (one.type === "FunctionDeclaration") own[one.id.name] = true; });
        (function go(node, block) {
            if (/Function/.test(node.type) && node.type !== "FunctionDeclaration") return;
            if (node.type === "FunctionDeclaration") { if (block && !own[node.id.name]) { found.push(node.id.name); if (!into.has(block)) into.set(block, []); into.get(block).push(node.id.name); } return; }
            var inner = node.type === "BlockStatement" ? node : node.type === "SwitchCase" ? null : block;
            kids(node).forEach(function (one) { go(one, inner); });
        })({type: "Body", body: body}, null);
        if (found.length) out_.set(all, found.filter(function (name, at) { return found.indexOf(name) === at; }).map(function (name) { return "var " + name + "; function __out_" + name + "(v) { " + name + " = v; } "; }).join(""));
    }
    if (!modern) {
        collect(tree.body, tree);
        (function go(node) { if (/Function/.test(node.type) && node.body.type === "BlockStatement") collect(node.body.body, node.body); kids(node).forEach(go); })(tree);
    }
    function text(node) {
        var work = WORK[node.type], made = work ? work(node) : plain(node), first = (out_.get(node) || "") + (into.get(node) || []).map(function (name) { return " __out_" + name + "(" + name + ");"; }).join("");
        return first ? "{" + first + made.slice(1) : made;
    }
    return (out_.get(tree) || "") + plain(tree);
};
})
