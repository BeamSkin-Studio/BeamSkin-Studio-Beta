"use strict";
/* The Live Skin Maker's car: a small WebGL 2 renderer.
 *
 * The app calls the functions of `viewer` and answers the fetches: scene/<n>.json, scene/<n>.vertices,
 * scene/<n>.texture.<i> and next/<n> (changed parts of the skin, premultiplied BGRA). Nothing is written to disk.
 * What happens here goes back as event?<json>.
 */

const TILE = 256;
const NOTHING = new Uint8Array(TILE * TILE * 4);         // an empty tile
const canvas = document.getElementById("view");
const gl = canvas.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "high-performance" });
const tell = (event) => fetch("event?" + encodeURIComponent(JSON.stringify(event))).catch(() => {});

// ------------------------------------------------------------------------------------- shaders
const VERTEX = `#version 300 es
precision highp float;
layout(location=0) in vec3 aPos;
layout(location=1) in vec3 aNormal;
layout(location=2) in vec4 aUv;
uniform mat4 uMatrix;
out vec3 vPos;
out vec3 vNormal;
out vec4 vUv;
flat out int vTriangle;
void main() {
    vPos = aPos;
    vNormal = aNormal;
    vUv = vec4(aUv.x, 1.0 - aUv.y, aUv.z, 1.0 - aUv.w);     // pictures have their first row at the top
    vTriangle = gl_VertexID / 3;
    gl_Position = uMatrix * vec4(aPos, 1.0);
}`;

const FRAGMENT = `#version 300 es
precision highp float;
precision highp int;
in vec3 vPos;
in vec3 vNormal;
in vec4 vUv;
out vec4 oColor;

uniform vec3 uEye;
uniform sampler2D tBase0, tMask0, tPalette0, tBase1, tMask1, tPalette1;
uniform sampler2D tNormal, tAo, tRoughness, tMetallic;
uniform ivec2 uLayer;           // what each layer has, see the bits below
uniform vec4 uColor0, uColor1;  // base colour (linear), opacity
uniform vec4 uSurface0, uSurface1;      // roughness, metallic, clear coat, its roughness
uniform ivec4 uMaps;            // normal, ao, roughness, metallic: 0 none, 1 on UV set 0, 2 on UV set 1
uniform vec3 uPaint[3];
uniform vec4 uPaintSurface[3];
uniform vec4 uCutout;           // alpha test, blended, glass, show the paint
uniform vec4 uCursor;           // where the pointer is on the skin: u, v, radius, 1 = shown
uniform float uAspect;
uniform float uPlain;           // 1 = the skin without light on it

const int ON = 1, BASE = 2, BASE_UV1 = 4, BASE_SRGB = 8, LIVE = 16, MASK = 32, MASK_UV1 = 64, PALETTE = 128,
          PALETTE_UV1 = 256, LIVE_PALETTE = 512, PAINTED = 1024, SKIN = 2048;

vec3 linear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
vec3 display(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, 0.0), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }

struct Surface { vec3 color; float roughness, metallic, coat, coatRoughness, opacity; };

// the skin's own textures are the editor's texels: premultiplied and in the order blue, green, red
vec4 straight(vec4 t) { return t.a > 0.0 ? vec4(t.bgr / t.a, t.a) : vec4(0.0); }

void layer(int bits, vec4 color, vec4 surface, sampler2D base, sampler2D mask, sampler2D palette, bool first,
           inout Surface s) {
    if ((bits & ON) == 0) return;
    vec3 c = color.rgb;
    vec4 around = surface;
    if ((bits & BASE) != 0) {
        vec4 t = texture(base, (bits & BASE_UV1) != 0 ? vUv.zw : vUv.xy);
        if ((bits & LIVE) != 0) t = straight(t);
        if ((bits & LIVE_PALETTE) != 0) t.rgb = mix(vec3(1.0), t.rgb, t.a);    // on white, as in the mod (core/base_map.py)
        c *= (bits & BASE_SRGB) != 0 ? linear(t.rgb) : t.rgb;
    }
    if ((bits & PALETTE) != 0 && uCutout.w > 0.5) {
        vec4 t = texture(palette, (bits & PALETTE_UV1) != 0 ? vUv.zw : vUv.xy);
        if ((bits & LIVE_PALETTE) != 0) t = straight(t);
        t.rgb = linear(t.rgb);
        vec4 w = vec4(t.rgb / (t.r + t.g + t.b + 1e-10) * t.a, 1.0 - t.a);
        c *= w.x * uPaint[0] + w.y * uPaint[1] + w.z * uPaint[2] + vec3(w.w);
        around *= w.x * uPaintSurface[0] + w.y * uPaintSurface[1] + w.z * uPaintSurface[2] + vec4(w.w);
    } else if ((bits & PAINTED) != 0) {
        c *= uPaint[0];
    }
    float amount = color.a;
    if ((bits & MASK) != 0) amount *= texture(mask, (bits & MASK_UV1) != 0 ? vUv.zw : vUv.xy).r;
    if (first) { s.opacity = amount; amount = 1.0; }
    else s.opacity = mix(s.opacity, amount, amount);
    s.color = mix(s.color, c, amount);
    s.roughness = mix(s.roughness, around.x, amount);
    s.metallic = mix(s.metallic, around.y, amount);
    s.coat = mix(s.coat, around.z, amount);
    s.coatRoughness = mix(s.coatRoughness, around.w, amount);
}

float box(vec2 p, vec2 size, float soft) {
    vec2 d = abs(p) - size;
    return smoothstep(soft, -soft, max(d.x, d.y));
}

// a studio: bright above, two long lamps at the ceiling and one at each side
vec3 studio(vec3 d, float roughness) {
    float soft = 0.04 + roughness * 0.9;
    // (the horizon stays light: at a flat angle every edge of the car mirrors it)
    vec3 c = mix(vec3(0.40, 0.405, 0.415), vec3(0.62, 0.64, 0.67), smoothstep(-0.05, 0.9, d.y));
    c = mix(c, vec3(0.10), smoothstep(0.0, -0.75 - roughness * 0.3, d.y));
    if (d.y > 0.02) {
        vec2 p = d.xz / d.y;
        float fade = 1.0 / (1.0 + roughness * 3.0);
        c += vec3(2.6) * fade * (box(p - vec2(0.75, 0.0), vec2(0.16, 2.2), soft) + box(p + vec2(0.75, 0.0), vec2(0.16, 2.2), soft));
    }
    return c;
}

vec3 diffuse(vec3 n) {
    vec3 c = mix(vec3(0.34, 0.335, 0.33), vec3(0.86, 0.87, 0.89), n.y * 0.5 + 0.5);
    c += 0.42 * max(dot(n, normalize(vec3(0.55, 0.75, 0.45))), 0.0);
    c += 0.22 * max(dot(n, normalize(vec3(-0.7, 0.35, -0.5))), 0.0);
    return c;
}

vec3 mirrored(vec3 f0, float roughness, float facing) {        // Karis' fit of the split sum
    vec4 r = roughness * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
    float a = min(r.x * r.x, exp2(-9.28 * facing)) * r.x + r.y;
    vec2 ab = vec2(-1.04, 1.04) * a + r.zw;
    return f0 * ab.x + ab.y;
}

// Khronos' neutral tone mapping: colours stay what they are until they get very bright
vec3 toned(vec3 c) {
    float low = min(c.r, min(c.g, c.b));
    c -= low < 0.08 ? low - 6.25 * low * low : 0.04;
    float peak = max(c.r, max(c.g, c.b));
    const float start = 0.76;
    if (peak < start) return c;
    float d = 1.0 - start;
    float top = 1.0 - d * d / (peak + d - start);
    c *= top / peak;
    return mix(c, vec3(top), 1.0 - 1.0 / (0.15 * (peak - top) + 1.0));
}

void main() {
    Surface s = Surface(vec3(0.0), 0.5, 0.0, 0.0, 0.05, 1.0);
    layer(uLayer.x, uColor0, uSurface0, tBase0, tMask0, tPalette0, true, s);
    layer(uLayer.y, uColor1, uSurface1, tBase1, tMask1, tPalette1, false, s);
    if (uCutout.x > 0.0 && s.opacity < uCutout.x) discard;
    if (uCutout.y > 0.5 && uCutout.z < 0.5 && s.opacity <= 0.004) discard;

    vec3 v = normalize(uEye - vPos);
    vec3 n = normalize(vNormal);
    if (dot(n, v) < 0.0 && !gl_FrontFacing) n = -n;
    if (dot(n, v) < 0.0) n = normalize(n - 1.02 * dot(n, v) * v);
    vec3 flatNormal = n;
    if (uMaps.x != 0) {
        vec2 uv = uMaps.x == 2 ? vUv.zw : vUv.xy;
        vec2 t = texture(tNormal, uv).xy * 2.0 - 1.0;
        vec3 px = dFdx(vPos), py = dFdy(vPos);
        vec2 ux = dFdx(uv), uy = dFdy(uv);
        vec3 pyn = cross(py, n), nxp = cross(n, px);
        vec3 tangent = pyn * ux.x + nxp * uy.x, other = pyn * ux.y + nxp * uy.y;
        float size = inversesqrt(max(max(dot(tangent, tangent), dot(other, other)), 1e-20));
        n = normalize(tangent * size * t.x - other * size * t.y + n * sqrt(max(0.0, 1.0 - dot(t, t))));
    }
    float ao = uMaps.y != 0 ? texture(tAo, uMaps.y == 2 ? vUv.zw : vUv.xy).r : 1.0;
    if (uMaps.z != 0) s.roughness *= texture(tRoughness, uMaps.z == 2 ? vUv.zw : vUv.xy).r;
    if (uMaps.w != 0) s.metallic *= texture(tMetallic, uMaps.w == 2 ? vUv.zw : vUv.xy).r;
    s.roughness = clamp(s.roughness, 0.03, 1.0);

    float facing = clamp(dot(n, v), 0.0, 1.0);
    float shade = ao * mix(0.55, 1.0, smoothstep(0.0, 0.45, vPos.y));
    vec3 light = s.color * (1.0 - s.metallic) * diffuse(n) * shade;
    light += studio(reflect(-v, n), s.roughness) * mirrored(mix(vec3(0.04), s.color, s.metallic), s.roughness, facing) * shade;
    if (s.coat > 0.0) {
        float f = 0.04 + 0.96 * pow(1.0 - clamp(dot(flatNormal, v), 0.0, 1.0), 5.0);
        f *= s.coat;
        light = light * (1.0 - f) + studio(reflect(-v, flatNormal), s.coatRoughness) * f * shade;
    }
    float alpha = 1.0;
    if (uCutout.z > 0.5) {                                      // glass
        float f = 0.05 + 0.95 * pow(1.0 - facing, 5.0);
        light = studio(reflect(-v, n), 0.05) * f + vec3(0.012);
        alpha = clamp(0.42 + f, 0.0, 1.0);
    } else if (uCutout.y > 0.5) {
        alpha = s.opacity;
    }
    vec3 shown = display(toned(light * 0.86));
    if (uPlain > 0.5 && ((uLayer.x | uLayer.y) & SKIN) != 0) shown = display(s.color);
    if (uCursor.w > 0.5 && ((uLayer.x | uLayer.y) & SKIN) != 0) {
        vec2 away = (vUv.zw - uCursor.xy) * vec2(uAspect, 1.0);
        float far = length(away), width = max(fwidth(far) * 1.3, 1e-6);
        float radius = max(uCursor.z, width * 5.0);
        float ring = smoothstep(width * 1.2, 0.0, abs(far - radius));
        float outer = smoothstep(width * 1.2, 0.0, abs(far - radius - width * 1.6));
        shown = mix(mix(shown, vec3(0.0), outer * 0.8), vec3(1.0), ring);
    }
    oColor = vec4(shown, alpha);
}`;

const PICK = `#version 300 es
precision highp float;
precision highp int;
in vec3 vPos;
in vec4 vUv;
flat in int vTriangle;
layout(location=0) out vec4 oUv;
layout(location=1) out vec4 oPos;
void main() { oUv = vec4(vUv.zw, float(vTriangle), 1.0); oPos = vec4(vPos, 1.0); }`;

const FLOOR_VERTEX = `#version 300 es
precision highp float;
layout(location=0) in vec2 aAt;
uniform mat4 uMatrix;
uniform vec4 uFloor;            // height, how far it goes, half the car's width and length
out vec2 vAt;
void main() { vAt = aAt * uFloor.y; gl_Position = uMatrix * vec4(vAt.x, uFloor.x, vAt.y, 1.0); }`;

const FLOOR = `#version 300 es
precision highp float;
in vec2 vAt;
uniform vec4 uFloor;
out vec4 oColor;
void main() {
    vec2 d = abs(vAt) - uFloor.zw * 0.82;
    float away = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
    float shadow = 0.62 * smoothstep(0.75, -0.55, away);
    float edge = smoothstep(uFloor.y, uFloor.y * 0.25, length(vAt));
    oColor = vec4(mix(vec3(0.205, 0.215, 0.235), vec3(0.03), shadow), edge * mix(0.75, 1.0, shadow));
}`;

function compiled(vertex, fragment) {
    const program = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
        const shader = gl.createShader(kind);
        gl.shaderSource(shader, text);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
        gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    const at = {};
    for (let i = 0; i < gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); i++) {
        const name = gl.getActiveUniform(program, i).name;
        at[name.replace("[0]", "")] = gl.getUniformLocation(program, name);
    }
    return { program, at };
}

// ------------------------------------------------------------------------------------- matrices (column major)
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
function times(a, b) {
    const out = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++)
        for (let k = 0; k < 4; k++) out[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
    return out;
}
function perspective(fov, aspect, near, far) {
    const f = 1 / Math.tan(fov / 2), d = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * d, -1, 0, 0, 2 * far * near * d, 0]);
}
function looking(eye, at) {
    const z = unit(sub(eye, at)), x = unit(cross([0, 1, 0], z)), y = cross(z, x);
    return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0,
                             -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]);
}

// ------------------------------------------------------------------------------------- state
const state = {
    scene: null, vertices: null, textures: [], skins: {}, number: 0,
    yaw: 0.65, pitch: 0.24, distance: 6, target: [0, 0.7, 0], fov: 32 * Math.PI / 180,
    paints: null, showPaint: true, plain: false, picking: false, cursor: null, asked: false,
};
let main, picker, floorProgram, white, clear, floorBuffer, pickTarget;

function solid(...rgba) {
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(rgba));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    return texture;
}

function start() {
    main = compiled(VERTEX, FRAGMENT);
    picker = compiled(VERTEX, PICK);
    floorProgram = compiled(FLOOR_VERTEX, FLOOR);
    white = solid(255, 255, 255, 255);
    clear = solid(0, 0, 0, 0);
    state.anisotropic = gl.getExtension("EXT_texture_filter_anisotropic");
    floorBuffer = gl.createVertexArray();
    gl.bindVertexArray(floorBuffer);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
    if (gl.getExtension("EXT_color_buffer_float")) {
        pickTarget = gl.createFramebuffer();
        gl.bindFramebuffer(gl.FRAMEBUFFER, pickTarget);
        for (let i = 0; i < 2; i++) {
            const buffer = gl.createRenderbuffer();
            gl.bindRenderbuffer(gl.RENDERBUFFER, buffer);
            gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA32F, 1, 1);
            gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.RENDERBUFFER, buffer);
        }
        const depth = gl.createRenderbuffer();
        gl.bindRenderbuffer(gl.RENDERBUFFER, depth);
        gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, 1, 1);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depth);
        gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }
}

function filtered(mips) {
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, mips ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    if (state.anisotropic) gl.texParameterf(gl.TEXTURE_2D, state.anisotropic.TEXTURE_MAX_ANISOTROPY_EXT, 8);
}

function skinTexture(w, h) {
    const texture = gl.createTexture();
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texStorage2D(gl.TEXTURE_2D, Math.floor(Math.log2(Math.max(w, h))) + 1, gl.RGBA8, w, h);
    filtered(true);
    return { texture, w, h };
}

/* A small version of a skin's texture as it is now. (Not its own smaller sizes with TEXTURE_BASE_LEVEL: Direct3D
   makes such a texture anew, and an odd last row is lost.) */
function halve(skin, level) {
    const from = skin.small && skin.small.level < level ? skin.small : skin;
    const small = skinTexture(Math.max(1, skin.w >> level), Math.max(1, skin.h >> level));
    const frame = gl.createFramebuffer();
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, frame);
    gl.framebufferTexture2D(gl.READ_FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, from.texture, level - (from.level || 0));
    gl.copyTexSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 0, 0, small.w, small.h);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
    gl.deleteFramebuffer(frame);
    if (skin.small) gl.deleteTexture(skin.small.texture);
    skin.small = { ...small, level };
}

function forget(skin) {
    gl.deleteTexture(skin.texture);
    if (skin.small) gl.deleteTexture(skin.small.texture);
}

const seen = (skin) => (skin.small || skin).texture;

const bytes = async (path) => {
    const answer = await fetch(path);
    if (!answer.ok) throw new Error(path);
    return answer.arrayBuffer();
};

// ------------------------------------------------------------------------------------- the camera
const eye = () => [state.target[0] + state.distance * Math.cos(state.pitch) * Math.sin(state.yaw),
                   state.target[1] + state.distance * Math.sin(state.pitch),
                   state.target[2] + state.distance * Math.cos(state.pitch) * Math.cos(state.yaw)];

function matrix(pickX, pickY) {
    const w = canvas.width, h = canvas.height;
    const size = state.size || 5;
    let projection = perspective(state.fov, w / h, Math.max(0.02, state.distance * 0.02), state.distance + size * 12);
    if (pickX !== undefined) {          // only this pixel, as large as the target
        const x = (2 * (pickX + 0.5)) / w - 1, y = 1 - (2 * (pickY + 0.5)) / h;
        projection = times(new Float32Array([w, 0, 0, 0, 0, h, 0, 0, 0, 0, 1, 0, -x * w, -y * h, 0, 1]), projection);
    }
    return times(projection, looking(eye(), state.target));
}

const VIEWS = { front: [0, 0.05], back: [Math.PI, 0.05], left: [Math.PI / 2, 0.05], right: [-Math.PI / 2, 0.05],
                top: [Math.PI / 2, 1.54], corner: [0.65, 0.24] };

// ------------------------------------------------------------------------------------- drawing
function redraw() {
    if (state.asked) return;
    state.asked = true;
    requestAnimationFrame(() => { state.asked = false; draw(); });
}

function bind(unitNumber, texture) {
    gl.activeTexture(gl.TEXTURE0 + unitNumber);
    gl.bindTexture(gl.TEXTURE_2D, texture || white);
}

function useMaterial(m) {
    const at = main.at;
    const skin = m.slot ? state.skins[m.slot] : null;
    const bitsOf = [0, 0];
    for (let i = 0; i < 2; i++) {
        const l = m.layers[i];
        const units = i * 3;
        let bits = 0, base = null, mask = null, palette = null;
        if (l) {
            bits = 1;
            if (l.skin) {
                bits |= 2048;
                if (skin && skin.color) { bits |= 2 | 4 | 8 | 16; base = seen(skin.color); }
                if (skin && skin.palette && skin.colorable) { bits |= 128 | 256 | 512; palette = seen(skin.palette); }
            } else {
                if (l.base && state.textures[l.base.id]) {
                    base = state.textures[l.base.id].texture;
                    bits |= 2 | (l.base.uv ? 4 : 0) | (state.textures[l.base.id].color ? 8 : 0);
                }
                if (l.palette && state.textures[l.palette.id]) {
                    palette = state.textures[l.palette.id].texture;
                    bits |= 128 | (l.palette.uv ? 256 : 0);
                } else if (l.painted) bits |= 1024;
            }
            if (l.mask && state.textures[l.mask.id]) {
                mask = state.textures[l.mask.id].texture;
                bits |= 32 | (l.mask.uv ? 64 : 0);
            }
            gl.uniform4f(i ? at.uColor1 : at.uColor0, ...l.color.slice(0, 3), l.opacity);
            gl.uniform4f(i ? at.uSurface1 : at.uSurface0, l.roughness, l.metallic, l.coat, l.coat_roughness);
        }
        bitsOf[i] = bits;
        bind(units, base);
        bind(units + 1, mask);
        bind(units + 2, palette || clear);
    }
    if (!m.layers.length) {             // nothing is known about it: dark plastic
        bitsOf[0] = 1;
        gl.uniform4f(at.uColor0, 0.05, 0.05, 0.055, 1);
        gl.uniform4f(at.uSurface0, 0.55, 0, 0, 0.05);
    }
    gl.uniform2i(at.uLayer, bitsOf[0], bitsOf[1]);
    const maps = [m.normal, m.ao, m.roughness, m.metallic].map((map, i) => {
        const found = map && state.textures[map.id];
        bind(6 + i, found ? found.texture : null);
        return found ? (map.uv ? 2 : 1) : 0;
    });
    gl.uniform4i(at.uMaps, ...maps);
    gl.uniform4f(at.uCutout, m.cutout || 0, m.blend ? 1 : 0, m.glass ? 1 : 0, state.showPaint ? 1 : 0);
    const cursor = state.cursor && state.cursor.slot === m.slot ? state.cursor : null;
    gl.uniform4f(at.uCursor, cursor ? cursor.u : 0, cursor ? cursor.v : 0, cursor ? cursor.r : 0, cursor ? 1 : 0);
    gl.uniform1f(at.uAspect, skin && skin.color ? skin.color.w / skin.color.h : 1);
}

/* Like the game: the back of a surface is not drawn unless its material has two sides. (The inside of a bonnet
 * pokes through its creases otherwise.) */
const sides = (material) => (material.both_sides ? gl.disable : gl.enable).call(gl, gl.CULL_FACE);

function draw() {
    const ratio = window.devicePixelRatio || 1;
    const w = Math.max(1, Math.round(canvas.clientWidth * ratio)), h = Math.max(1, Math.round(canvas.clientHeight * ratio));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    gl.viewport(0, 0, w, h);
    gl.clearColor(0.15, 0.157, 0.173, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!state.vertices) return;
    const m = matrix(), from = eye();
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.CULL_FACE);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    if (from[1] > state.bottom) {
        gl.enable(gl.BLEND);
        gl.useProgram(floorProgram.program);
        gl.uniformMatrix4fv(floorProgram.at.uMatrix, false, m);
        gl.uniform4f(floorProgram.at.uFloor, state.bottom - 0.004, state.size * 2.2, state.half[0], state.half[2]);
        gl.bindVertexArray(floorBuffer);
        gl.depthMask(false);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        gl.depthMask(true);
        gl.disable(gl.BLEND);
    }

    gl.useProgram(main.program);
    const at = main.at;
    gl.uniformMatrix4fv(at.uMatrix, false, m);
    gl.uniform3fv(at.uEye, from);
    gl.uniform1f(at.uPlain, state.plain ? 1 : 0);
    ["tBase0", "tMask0", "tPalette0", "tBase1", "tMask1", "tPalette1", "tNormal", "tAo", "tRoughness", "tMetallic"]
        .forEach((name, i) => gl.uniform1i(at[name], i));
    const paints = state.paints || state.scene.paints;
    gl.uniform3fv(at.uPaint, paints.flatMap((p) => p.color.slice(0, 3)));
    gl.uniform4fv(at.uPaintSurface, paints.flatMap((p) => [p.roughness, p.metallic, p.coat, p.coat_roughness]));
    gl.bindVertexArray(state.vertices);
    for (const blended of [false, true]) {
        if (blended) { gl.enable(gl.BLEND); gl.depthMask(false); }
        for (const run of state.runs) {
            const material = state.scene.materials[run.material];
            if (!!material.blend !== blended) continue;
            useMaterial(material);
            sides(material);
            gl.drawArrays(gl.TRIANGLES, run.first, run.count);
        }
    }
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    gl.disable(gl.CULL_FACE);
    gl.bindVertexArray(null);
}

/* What is under a pixel: {u, v, triangle, at} or null. Glass is looked through. */
function pick(x, y) {
    if (!state.vertices || !pickTarget) return null;
    const ratio = window.devicePixelRatio || 1;
    gl.bindFramebuffer(gl.FRAMEBUFFER, pickTarget);
    gl.viewport(0, 0, 1, 1);
    gl.disable(gl.BLEND);
    gl.enable(gl.DEPTH_TEST);
    gl.clearBufferfv(gl.COLOR, 0, [0, 0, -1, 0]);
    gl.clearBufferfv(gl.COLOR, 1, [0, 0, 0, 0]);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(picker.program);
    gl.uniformMatrix4fv(picker.at.uMatrix, false, matrix(Math.floor(x * ratio), Math.floor(y * ratio)));
    gl.bindVertexArray(state.vertices);
    for (const run of state.runs) {
        const material = state.scene.materials[run.material];
        if (material.blend) continue;
        sides(material);
        gl.drawArrays(gl.TRIANGLES, run.first, run.count);
    }
    gl.disable(gl.CULL_FACE);
    gl.bindVertexArray(null);
    const uv = new Float32Array(4), at = new Float32Array(4);
    gl.readBuffer(gl.COLOR_ATTACHMENT0);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.FLOAT, uv);
    gl.readBuffer(gl.COLOR_ATTACHMENT1);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.FLOAT, at);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return uv[3] > 0 ? { u: uv[0], v: uv[1], triangle: Math.round(uv[2]), at: [at[0], at[1], at[2]] } : null;
}

// ------------------------------------------------------------------------------------- what the app calls
let queue = Promise.resolve();          // one thing after the other
const viewer = {
    /* Another car, configuration or body. The camera stays where it is for the same car. */
    load(number, keepCamera) {
        state.number = number;
        queue = queue.then(() => this._load(number, keepCamera)).catch((e) => tell({ kind: "error", text: String(e) }));
    },
    async _load(number, keepCamera) {
        if (number !== state.number) return;
        const base = "scene/" + number + ".";
        const scene = JSON.parse(new TextDecoder().decode(await bytes(base + "json")));
        const data = await bytes(base + "vertices");
        const textures = [];
        for (let i = 0; i < scene.textures.length; i++) {
            const t = scene.textures[i];
            if (!t || number !== state.number) { textures.push(null); continue; }
            const texels = new Uint8Array(await bytes(base + "texture." + i));
            const texture = gl.createTexture();
            gl.activeTexture(gl.TEXTURE0);
            gl.bindTexture(gl.TEXTURE_2D, texture);
            gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, t.w, t.h, 0, gl.RGBA, gl.UNSIGNED_BYTE, texels);
            gl.generateMipmap(gl.TEXTURE_2D);
            filtered(true);
            textures.push({ texture, color: t.color });
        }
        const old = state.textures;
        if (number !== state.number) { for (const t of textures) if (t) gl.deleteTexture(t.texture); return; }
        if (state.vertices) { gl.deleteVertexArray(state.vertices); gl.deleteBuffer(state.buffer); }
        state.vertices = gl.createVertexArray();
        state.buffer = gl.createBuffer();
        gl.bindVertexArray(state.vertices);
        gl.bindBuffer(gl.ARRAY_BUFFER, state.buffer);
        gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
        for (const [i, size, offset] of [[0, 3, 0], [1, 3, 12], [2, 4, 24]]) {
            gl.enableVertexAttribArray(i);
            gl.vertexAttribPointer(i, size, gl.FLOAT, false, 40, offset);
        }
        gl.bindVertexArray(null);
        state.scene = scene;
        state.textures = textures;
        for (const t of old) if (t) gl.deleteTexture(t.texture);
        state.runs = [];
        for (const p of scene.parts) {
            const last = state.runs[state.runs.length - 1];
            if (last && last.material === p[2] && last.first + last.count === p[0]) last.count += p[1];
            else state.runs.push({ first: p[0], count: p[1], material: p[2] });
        }
        const [low, high] = scene.bounds;
        state.half = [0, 1, 2].map((i) => (high[i] - low[i]) / 2);
        state.size = Math.hypot(...state.half) * 2;
        state.bottom = low[1];
        state.middle = [0, 1, 2].map((i) => (high[i] + low[i]) / 2);
        if (!keepCamera) this.view("corner");
        redraw();
        tell({ kind: "loaded", number });
    },
    view(name) {
        [state.yaw, state.pitch] = VIEWS[name] || VIEWS.corner;
        state.fitted = true;
        this._fit();
        redraw();
    },
    /* Far enough away to see all of the car. */
    _fit() {
        if (!state.middle) return;
        state.target = state.middle.slice();
        const z = unit(sub(eye(), state.target)), x = unit(cross([0, 1, 0], z)), y = cross(z, x);
        const tall = Math.tan(state.fov / 2), wide = tall * Math.max(0.3, canvas.clientWidth / Math.max(1, canvas.clientHeight));
        state.distance = 0.5;
        for (let i = 0; i < 8; i++) {
            const corner = state.half.map((h, axis) => (i >> axis & 1 ? h : -h));
            state.distance = Math.max(state.distance, dot(corner, z) + 1.04 * Math.abs(dot(corner, x)) / wide,
                                      dot(corner, z) + 1.04 * Math.abs(dot(corner, y)) / tall);
        }
    },
    /* The size of a skin texture; it is empty until its tiles come. slot: "main" or "second" */
    skin(slot, channel, w, h) {
        const skin = state.skins[slot] || (state.skins[slot] = {});
        const old = skin[channel];
        if (old && old.w === w && old.h === h) return;
        if (old) forget(old);
        skin[channel] = { ...skinTexture(w, h), small: null };
        redraw();
    },
    dropSkin(slot) {
        const skin = state.skins[slot];
        if (skin) for (const c of ["color", "palette"]) if (skin[c]) forget(skin[c]);
        delete state.skins[slot];
        redraw();
    },
    colorable(slot, on) { (state.skins[slot] || (state.skins[slot] = {})).colorable = on; redraw(); },
    /* Changed rectangles [x, y, w, h]: `full` are those whose texels are in `data` from `at` on, `empty` those that
       are empty now. They are of the texture halved `level` times: while there is much to change the car shows such
       a small one, until the full size is complete. With `show` the change is. */
    tiles({ slot, channel, full, empty, level, show }, data, at) {
        const skin = state.skins[slot] && state.skins[slot][channel];
        if (!skin) return;
        gl.activeTexture(gl.TEXTURE0);
        if (level && !(skin.small && skin.small.level === level)) halve(skin, level);
        const target = level ? skin.small : skin;
        gl.bindTexture(gl.TEXTURE_2D, target.texture);
        const put = ([x, y, w, h], texels, from) => {
            const wide = Math.min(w, target.w - x), high = Math.min(h, target.h - y);
            gl.pixelStorei(gl.UNPACK_ROW_LENGTH, w);
            if (wide > 0 && high > 0) gl.texSubImage2D(gl.TEXTURE_2D, 0, x, y, wide, high, gl.RGBA,
                                                       gl.UNSIGNED_BYTE, texels, from);
        };
        for (const place of full) { put(place, data, at); at += place[2] * place[3] * 4; }
        for (const place of empty) put(place, NOTHING, 0);
        gl.pixelStorei(gl.UNPACK_ROW_LENGTH, 0);
        if (!show) return;
        gl.generateMipmap(gl.TEXTURE_2D);
        if (!level && skin.small) {
            gl.deleteTexture(skin.small.texture);
            skin.small = null;
        }
        redraw();
    },
    paints(list) { state.paints = list; redraw(); },
    options(changes) { Object.assign(state, changes); canvas.classList.toggle("pick", !!state.picking); redraw(); },
    cursor(slot, u, v, r) { state.cursor = slot ? { slot, u, v, r } : null; redraw(); },
    /* Turn the car so that this spot faces the camera. */
    face(at, normal) {
        state.fitted = false;
        state.target = at.slice();
        state.yaw = Math.atan2(normal[0], normal[2]);
        state.pitch = Math.max(-0.2, Math.min(1.45, Math.asin(Math.max(-1, Math.min(1, normal[1])))));
        state.distance = Math.min(state.distance, state.size * 0.9);
        redraw();
    },
};
window.viewer = viewer;

// ------------------------------------------------------------------------------------- the mouse
let drag = null, hoverAsked = false;
canvas.addEventListener("contextmenu", (e) => e.preventDefault());
canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    if (e.button === 0 && (state.picking || e.altKey)) {
        tell({ kind: "pick", button: 0, ...(pick(e.offsetX, e.offsetY) || { nothing: true }) });
        drag = { picking: true };
        return;
    }
    drag = { x: e.offsetX, y: e.offsetY, pan: e.button !== 0 || e.shiftKey};
    canvas.classList.add("drag");
});
canvas.addEventListener("pointermove", (e) => {
    if (drag && drag.picking) {
        const found = pick(e.offsetX, e.offsetY);
        if (found) tell({ kind: "pick", ...found });
        return;
    }
    if (!drag) {
        if (hoverAsked) return;
        hoverAsked = true;
        const x = e.offsetX, y = e.offsetY;
        setTimeout(() => {
            hoverAsked = false;
            if (!drag) tell({ kind: "hover", ...(pick(x, y) || { nothing: true }) });
        }, 60);
        return;
    }
    const dx = e.offsetX - drag.x, dy = e.offsetY - drag.y;
    drag.x = e.offsetX;
    drag.y = e.offsetY;
    state.fitted = state.fitted && !dx && !dy;
    if (drag.pan) {
        const z = unit(sub(eye(), state.target)), x = unit(cross([0, 1, 0], z)), y = cross(z, x);
        const scale = 2 * state.distance * Math.tan(state.fov / 2) / canvas.clientHeight;
        for (let i = 0; i < 3; i++) state.target[i] += (-dx * x[i] + dy * y[i]) * scale;
    } else {
        state.yaw -= dx * 0.0075;
        state.pitch = Math.max(-0.35, Math.min(1.54, state.pitch + dy * 0.0075));
    }
    redraw();
});
const release = () => { drag = null; canvas.classList.remove("drag"); };
canvas.addEventListener("pointerup", release);
canvas.addEventListener("pointercancel", release);
canvas.addEventListener("pointerleave", () => { if (!drag) tell({ kind: "hover", nothing: true }); });
canvas.addEventListener("dblclick", (e) => {
    const found = pick(e.offsetX, e.offsetY);
    if (found) { state.target = found.at; state.fitted = false; redraw(); tell({ kind: "locate", ...found }); }
});
canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const steps = e.deltaY / (e.deltaMode ? 3 : 100);
    state.fitted = false;
    state.distance = Math.max(0.15, Math.min((state.size || 5) * 6, state.distance * Math.pow(1.13, steps)));
    redraw();
}, { passive: false });
new ResizeObserver(() => { if (state.fitted) viewer._fit(); redraw(); }).observe(canvas);
canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); over = true; tell({ kind: "lost" }); });

// ------------------------------------------------------------------------------------- what comes from the picture
const arrived = new Map();              // packets that wait for an earlier one
let shown = 0, over = false;

/* Ask for the next packet, again and again; the app answers when there is something new. A packet: the length of its
   header (4 bytes), the header {number, calls, tiles}, the texels. */
async function listen() {
    for (let done = 0; !over;) {
        let packet;
        try {
            packet = await bytes("next/" + done);
        } catch (e) {                   // start again, with everything
            if (!over) setTimeout(() => tell({ kind: "lost" }), 1000);
            over = true;
            return;
        }
        const at = 4 + new DataView(packet).getUint32(0, true);
        const header = JSON.parse(new TextDecoder().decode(new Uint8Array(packet, 4, at - 4)));
        done = header.number;
        arrived.set(done, () => {
            for (const [name, ...values] of header.calls) viewer[name](...values);
            if (header.tiles) viewer.tiles(header.tiles, new Uint8Array(packet), at);
        });
        for (let show; (show = arrived.get(shown + 1)); shown++) {
            arrived.delete(shown + 1);
            try { show(); } catch (e) { tell({ kind: "error", text: String(e) }); }
        }
    }
}

try {
    if (!gl) throw new Error("WebGL 2 is not available.");
    start();
    draw();
    tell({ kind: "ready", max: gl.getParameter(gl.MAX_TEXTURE_SIZE), pick: !!pickTarget });
    listen();
    listen();                           // (one is on its way while the other one is shown)
} catch (e) {
    tell({ kind: "failed", text: String(e.message || e) });
}
