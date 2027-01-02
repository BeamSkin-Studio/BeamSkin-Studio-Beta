from __future__ import annotations

NO_SLOT = 0xFF
TOP_DOWN = 0x100

MODE_FLAT = 0
MODE_LAYERED = 1
MODE_SKIN = 2
MODE_LEGACY = 3
MODE_CATCHER = 4

F_ALPHA_TEST = 1
F_TRANSLUCENT = 2
F_CLEARCOAT = 8
F_SINGLE_SIDED = 16
F_PREMUL = 32
F_BACK_ONLY = 128
F_VERTEX_COLOR = 256
F_NO_IBL = 64

_COMMON = """
const PI: f32 = 3.14159265359;

struct Frame {
    view_proj: mat4x4<f32>,
    inv_view_proj: mat4x4<f32>,
    cam: vec4<f32>,          // xyz camera position, w = mip count of the game's full cubemap chain - 1
    env: vec4<f32>,          // x intensity (< 0: that of room_light), y top mips not uploaded, z background mip, w uploaded mips - 1
    paint: array<vec4<f32>, 3>,        // linear paint colours (instanceColors)
    paint_data: array<vec4<f32>, 3>,   // roughness, metallic, clear coat, clear coat roughness
    amb: vec4<f32>,          // rgb the level's flat ambient colour (Sun.ambient), w its weight against the SH
    world: vec4<f32>,        // x cos, y sin of the vehicle's heading in the level (cubemap lookups turn with it),
                             // z the exposure of the frame before (0: not known yet), w see room_light
};
@group(0) @binding(0) var<uniform> fr: Frame;
@group(0) @binding(1) var env_tex: texture_cube<f32>;
@group(0) @binding(2) var env_samp: sampler;
@group(0) @binding(3) var<storage, read> sh: array<vec4<f32>, 9>;
// the level's lights. Header: [0] = (count, sky shadow layer or -1, 1 / shadow map size, -),
// [1..4] = sky shadow matrix columns. Then 10 vec4 per light:
// (pos.xyz, 1/radius), (travel dir.xyz, kind 0 point / 1 spot / 2 sun), (rgb, brightness),
// (cosOuter, invFalloff, shadow layer or -1, mask or -1), shadow matrix columns, the two axes of the mask
@group(0) @binding(4) var<storage, read> lights: array<vec4<f32>>;
@group(0) @binding(5) var shadow_tex: texture_depth_2d_array;
@group(0) @binding(6) var shadow_samp: sampler_comparison;
@group(0) @binding(7) var light_masks: texture_2d_array<f32>;

const LIGHT_HEAD: u32 = 5u;
const LIGHT_STRIDE: u32 = 10u;

fn shadow_coord(m: mat4x4<f32>, p: vec3<f32>) -> vec3<f32> {
    let c = m * vec4<f32>(p, 1.0);
    let ndc = c.xyz / c.w;
    return vec3<f32>(ndc.x * 0.5 + 0.5, 0.5 - ndc.y * 0.5, min(ndc.z, 1.0));
}

fn light_shadow(layer: i32, m: mat4x4<f32>, p: vec3<f32>) -> f32 {
    let sc = shadow_coord(m, p);
    if (sc.z <= 0.0 || any(sc.xy < vec2<f32>(0.0)) || any(sc.xy > vec2<f32>(1.0))) { return 1.0; }
    // 12-tap spiral with bilinear comparison taps: a soft edge like the game's filtered shadows
    let texel = lights[0].z;
    var vis = 0.0;
    for (var i = 0u; i < 12u; i = i + 1u) {
        let a = f32(i) * 2.39996;
        let r = sqrt((f32(i) + 0.5) / 12.0) * 5.0;
        let o = vec2<f32>(cos(a), sin(a)) * r * texel;
        vis += textureSampleCompareLevel(shadow_tex, shadow_samp, sc.xy + o, layer, sc.z);
    }
    return vis / 12.0;
}

// cluster_shade.cs.hlsl evalCookie: the picture a light shines through. ``d`` = from the light to the
// point; the axes of a spot light are scaled so that the picture fills its cone
fn light_mask(mask: i32, across: vec3<f32>, along: vec3<f32>, d: vec3<f32>, ahead: f32, spot: bool) -> vec3<f32> {
    var uv = vec2<f32>(dot(d, across), dot(d, along));
    if (spot) { uv = vec2<f32>(0.5, -0.5) * uv / max(ahead, 1e-5) + 0.5; }
    return textureSampleLevel(light_masks, env_samp, clamp(uv, vec2<f32>(0.0), vec2<f32>(1.0)), mask, 0.0).rgb;
}

// how open a point is to the sky above it: a wide, soft lookup in the top-down shadow layer.
// Stands in for the game's screen-space ambient occlusion under and inside the vehicle.
fn sky_visibility(p: vec3<f32>, n: vec3<f32>) -> f32 {
    let layer = i32(lights[0].y);
    if (layer < 0) { return 1.0; }
    let m = mat4x4<f32>(lights[1], lights[2], lights[3], lights[4]);
    let sc = shadow_coord(m, p + n * 0.03);
    if (any(sc.xy < vec2<f32>(0.0)) || any(sc.xy > vec2<f32>(1.0))) { return 1.0; }
    let texel = lights[0].z;
    var vis = 0.0;
    for (var i = 0u; i < 12u; i = i + 1u) {
        let a = f32(i) * 2.39996;
        let r = sqrt((f32(i) + 0.5) / 12.0) * 36.0;
        let o = vec2<f32>(cos(a), sin(a)) * r * texel;
        vis += textureSampleCompareLevel(shadow_tex, shadow_samp, sc.xy + o, layer, sc.z);
    }
    return vis / 12.0;
}

// calcDiffuseAmbient(ambientSH9, ambient.rgb, normal, ambient.a): the cubemap's SH blended with the
// level's flat up / down ambient colour (half as bright facing down)
fn diffuse_ambient(n: vec3<f32>) -> vec3<f32> {
    return flat_or_sh(n) * room_light();
}

// The light of a level's surroundings gets brighter with the exposure, on top of what the exposure does
// to the whole picture: the game (0.41) multiplies it by the exposure of the frame before once more
fn room_light() -> f32 {
    if (fr.world.w <= 0.0) { return 1.0; }
    return fr.world.w * select(1.5, fr.world.z, fr.world.z > 0.0);      // (1.5: a usual exposure)
}

// what the picture of the surroundings is multiplied with
fn mirror_light() -> f32 {
    return select(fr.env.x, room_light(), fr.env.x < 0.0);
}

fn flat_or_sh(n: vec3<f32>) -> vec3<f32> {
    let sh_part = sh_irradiance(cube_dir(n));
    if (fr.amb.w <= 1e-3) { return sh_part; }
    let up = fr.amb.rgb;
    let flat_part = mix(up * 0.5, up, clamp(n.y, -1.0, 1.0) * 0.5 + 0.5);
    return mix(sh_part, flat_part, fr.amb.w);
}

fn cube_dir(p: vec3<f32>) -> vec3<f32> {
    // calculateCubeReflection samples the cubemap with the BeamNG world vector itself (Z up);
    // the preview is Y up: (x, y, z)_preview = (x, z, -y)_bng, in the vehicle's frame: turned by
    // the vehicle's heading on the spawn point into world axes
    let b = vec3<f32>(p.x, -p.z, p.y);
    let c = fr.world.x;
    let s = fr.world.y;
    return vec3<f32>(c * b.x - s * b.y, s * b.x + c * b.y, b.z);
}

fn sh_irradiance(d: vec3<f32>) -> vec3<f32> {
    let a0 = PI;
    let a1 = 2.0 * PI / 3.0;
    let a2 = PI / 4.0;
    var r = sh[0].rgb * (0.282095 * a0);
    r += sh[1].rgb * (-0.488603 * d.y * a1);
    r += sh[2].rgb * (0.488603 * d.z * a1);
    r += sh[3].rgb * (-0.488603 * d.x * a1);
    r += sh[4].rgb * (1.092548 * d.x * d.y * a2);
    r += sh[5].rgb * (-1.092548 * d.y * d.z * a2);
    r += sh[6].rgb * (0.315392 * (3.0 * d.z * d.z - 1.0) * a2);
    r += sh[7].rgb * (-1.092548 * d.x * d.z * a2);
    r += sh[8].rgb * (0.546274 * (d.x * d.x - d.y * d.y) * a2);
    return max(r, vec3<f32>(0.0));
}

fn to_linear(c: vec3<f32>) -> vec3<f32> {
    // hdrEncode.h.hlsl toLinearColor
    return c * (c * (c * 0.305306011 + 0.682171111) + 0.012522878);
}
"""

_MESH = """
struct LayerU {
    base: vec4<f32>,     // base colour factor (linear), opacity factor
    f0: vec4<f32>,       // roughness, metallic, ao, clear coat
    f1: vec4<f32>,       // clear coat roughness, normal strength, normal detail strength, retro
    emis: vec4<f32>,     // emissive, 1 = steady: the same on the screen whatever the exposure
    det: vec4<f32>,      // detail scale xy, base colour detail factor, metallic detail factor
    det2: vec4<f32>,     // roughness detail factor, ao detail factor, opacity detail factor, -
    t0: vec4<u32>,       // slots: opacity, normal, base colour, metallic
    t1: vec4<u32>,       //        roughness, ao, emissive, base colour detail
    t2: vec4<u32>,       //        normal detail, palette, clear coat, clear coat roughness
    t3: vec4<u32>,       //        metallic detail, roughness detail, ao detail, opacity detail
    fl: vec4<u32>,       // x = maps on UV1 (bit per map type), y = layer flags, z = retro key colour rgb8
};
struct MatU {
    head: vec4<u32>,     // layer count, mode, flags, -
    headf: vec4<f32>,    // alpha ref, alpha multiplier, -, -
    flat_col: vec4<f32>, // flat mode: linear colour, roughness
    layers: array<LayerU, 4>,
    s_params: vec4<f32>, // skin: has texture, has detail, has surface maps, has palette
    s_under: vec4<f32>,  // skin: has layers below, has mask, uv flags (see vs), colour starts with its top row
    s_mat: vec4<f32>,    // skin: roughness, metallic, clear coat, retroreflectivity
    s_det: vec4<f32>,    // skin: detail scale xy, clear coat roughness, uses uv set 0 for colour
    s_p1: vec4<f32>,     // colorable skin paints (linear)
    s_p2: vec4<f32>,
    s_p3: vec4<f32>,
};
@group(1) @binding(0) var<uniform> m: MatU;
@group(1) @binding(1) var ms: sampler;
// the same record: with the layers read from here Direct3D's compiler is done a sixth sooner
@group(1) @binding(2) var<storage, read> stored: MatU;
__TEXTURE_DECLS__

fn tex(slot_: u32, uv_: vec2<f32>, gx_: vec2<f32>, gy_: vec2<f32>) -> vec4<f32> {
    // the game's own textures start with their top row, all others with the bottom one (v = 0)
    let turned = (slot_ & __TOP_DOWN__) != 0u;
    let slot = slot_ & 255u;
    let turn = vec2<f32>(1.0, select(1.0, -1.0, turned));
    let uv = uv_ * turn + vec2<f32>(0.0, select(0.0, 1.0, turned));
    let gx = gx_ * turn;
    let gy = gy_ * turn;
__TEXTURE_READ__
}

struct VIn {
    @location(0) pos: vec3<f32>,
    @location(1) nrm: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) uv0: vec2<f32>,
    @location(4) uv1: vec2<f32>,
    @location(5) col: vec4<f32>,
};
// A pixel at the edge of a part is drawn even if its middle lies beside the part. There its textures
// would be read next to the part's place in them, where there often is no paint: "centroid" takes a
// point of the part instead. How the places change from pixel to pixel needs the middles (mid).
struct VOut {
    @builtin(position) clip: vec4<f32>,
    @location(0) @interpolate(perspective, centroid) n: vec3<f32>,
    @location(1) pos: vec3<f32>,
    @location(2) @interpolate(perspective, centroid) uv: vec2<f32>,
    @location(3) @interpolate(perspective, centroid) uv0: vec2<f32>,
    @location(4) @interpolate(perspective, centroid) uv1: vec2<f32>,
    @location(5) @interpolate(perspective, centroid) col: vec4<f32>,
    @location(6) mid01: vec4<f32>,
    @location(7) mid: vec2<f32>,
};

@vertex
fn vs_main(v: VIn) -> VOut {
    var o: VOut;
    o.col = v.col;
    o.n = v.nrm;
    o.pos = v.pos;
    o.uv = v.uv;
    o.uv0 = v.uv0;
    o.uv1 = v.uv1;
    o.mid01 = vec4<f32>(v.uv0, v.uv1);
    o.mid = v.uv;
    o.clip = fr.view_proj * vec4<f32>(v.pos, 1.0);
    return o;
}

struct Surf {
    base: vec3<f32>,
    opacity: f32,
    n: vec3<f32>,          // tangent space
    metallic: f32,
    roughness: f32,
    ao: f32,
    emissive: vec3<f32>,
    cc: f32,
    ccr: f32,
    retro: f32,            // retroreflective coefficient (permutations.h.hlsl: spec gbuffer alpha)
};

struct UvSet {
    uv0: vec2<f32>, uv1: vec2<f32>,
    d0x: vec2<f32>, d0y: vec2<f32>, d1x: vec2<f32>, d1y: vec2<f32>,
    vc: vec3<f32>,         // vertex colour (white unless a level mesh has one)
};

fn sample_map(slot: u32, bit: u32, uvbits: u32, u: UvSet, scale: vec2<f32>) -> vec4<f32> {
    let on1 = (uvbits & (1u << bit)) != 0u;
    let uv = select(u.uv0, u.uv1, on1) * scale;
    let gx = select(u.d0x, u.d1x, on1) * scale;
    let gy = select(u.d0y, u.d1y, on1) * scale;
    return tex(slot, uv, gx, gy);
}

fn blend_detail(map_value: f32, detail: f32, factor: f32) -> f32 {
    return clamp(map_value + (detail * 2.0 - 1.0) * max(0.0, factor), 0.0, 1.0);
}
fn blend_detail3(map_value: vec3<f32>, detail: vec3<f32>, factor: f32) -> vec3<f32> {
    return clamp(map_value + (detail * 2.0 - 1.0) * max(0.0, factor), vec3<f32>(0.0), vec3<f32>(1.0));
}

fn decode_normal(s: vec4<f32>) -> vec3<f32> {
    // shadergen decodeNormal / decodeNormalRG; .y flipped by the game is +v here (the preview's
    // textures are stored bottom-up), so the green channel is used as it is
    let xy = s.xy * 2.0 - 1.0;
    let z = sqrt(clamp(1.0 - dot(xy, xy), 0.0, 1.0));
    return normalize(vec3<f32>(xy, z));
}

// what emissiveIgnoreExposure multiplies a glow with
fn steady() -> f32 {
    return select(0.0, 1.0 / max(fr.world.z, 1e-6), fr.world.z > 0.0);
}

fn eval_layers(u: UvSet) -> Surf {
    var o: Surf;
    o.base = vec3<f32>(0.0);
    o.opacity = 1.0;
    o.n = vec3<f32>(0.0);
    o.metallic = 0.0;
    o.roughness = 0.0;
    o.ao = 0.0;
    o.emissive = vec3<f32>(0.0);
    o.cc = 0.0;
    o.ccr = 0.0;
    o.retro = 0.0;
    let one = vec2<f32>(1.0);
    for (var i = 0u; i < m.head.x; i = i + 1u) {
        let L = stored.layers[i];
        let bits = L.fl.x;
        let flags = L.fl.y;
        let ds = L.det.xy;
        var ib = L.base.rgb;
        var iop = L.base.a;
        var irough = L.f0.x;
        var imetal = L.f0.y;
        var iao = L.f0.z;
        var icc = L.f0.w;
        var iccr = L.f1.x;
        var iem = L.emis.rgb * select(1.0, steady(), L.emis.w > 0.5);

        // colour palette / instance colour (getColorPalette)
        if (L.t2.y != __NO__) {
            var p = sample_map(L.t2.y, 9u, bits, u, one);
            let rgb = p.rgb / (p.r + p.g + p.b + 1e-10);
            let a = clamp(p.a, 0.0, 1.0);
            let w = vec4<f32>(rgb * a, 1.0 - a);
            let pal = w.x * fr.paint[0].rgb + w.y * fr.paint[1].rgb + w.z * fr.paint[2].rgb + vec3<f32>(w.w);
            if ((flags & 2u) != 0u) { ib = ib * pal; }
            if ((flags & 64u) != 0u) { iem = iem * pal; }
            let d = w.x * fr.paint_data[0] + w.y * fr.paint_data[1] + w.z * fr.paint_data[2] + vec4<f32>(w.w);
            if ((flags & 4u) != 0u) { irough = irough * d.x; }
            if ((flags & 8u) != 0u) { imetal = imetal * d.y; }
            if ((flags & 16u) != 0u) { icc = icc * d.z; }
            if ((flags & 32u) != 0u) { iccr = iccr * d.w; }
        } else {
            if ((flags & 1u) != 0u) { ib = ib * fr.paint[0].rgb; }
            if ((flags & 64u) != 0u) { iem = iem * fr.paint[0].rgb; }
        }
        // vertColor (level scenery only): the base colour times the vertex colour
        if ((flags & 128u) != 0u && (m.head.z & 256u) != 0u) { ib = ib * u.vc; }

        // opacity
        var opm = 1.0;
        if (L.t0.x != __NO__) {
            let s = sample_map(L.t0.x, 0u, bits, u, one);
            opm = select(s.x, s.a, (flags & 65536u) != 0u);
        }
        var opd = 0.5;
        if (L.t3.w != __NO__) { opd = sample_map(L.t3.w, 15u, bits, u, ds).x; }
        iop = iop * opm * blend_detail(1.0, opd, L.det2.z);
        let lbf = select(iop, 1.0, i == 0u);
        o.opacity = mix(o.opacity, iop, lbf);

        // base colour
        var bcm = vec3<f32>(1.0);
        if (L.t0.z != __NO__) { bcm = sample_map(L.t0.z, 2u, bits, u, one).rgb; }
        var bcd = vec3<f32>(0.5);
        if (L.t1.w != __NO__) { bcd = sample_map(L.t1.w, 7u, bits, u, ds).rgb; }
        ib = ib * blend_detail3(bcm, bcd, L.det.z);
        o.base = mix(o.base, ib, lbf);

        // metallic
        var mm = 1.0;
        if (L.t0.w != __NO__) { mm = sample_map(L.t0.w, 3u, bits, u, one).x; }
        var md = 0.5;
        if (L.t3.x != __NO__) { md = sample_map(L.t3.x, 7u, bits, u, ds).x; }
        imetal = imetal * blend_detail(mm, md, L.det.w);
        o.metallic = mix(o.metallic, imetal, lbf);

        // roughness
        var rm = 1.0;
        if (L.t1.x != __NO__) { rm = sample_map(L.t1.x, 4u, bits, u, one).x; }
        var rd = 0.5;
        if (L.t3.y != __NO__) { rd = sample_map(L.t3.y, 7u, bits, u, ds).x; }
        irough = irough * blend_detail(rm, rd, L.det2.x);
        o.roughness = mix(o.roughness, irough, lbf);

        // ambient occlusion
        var am = 1.0;
        if (L.t1.y != __NO__) { am = sample_map(L.t1.y, 5u, bits, u, one).x; }
        var ad = 0.5;
        if (L.t3.z != __NO__) { ad = sample_map(L.t3.z, 7u, bits, u, ds).x; }
        iao = iao * blend_detail(am, ad, L.det2.y);
        o.ao = mix(o.ao, iao, lbf);

        // emissive
        if (L.t1.z != __NO__) { iem = iem * sample_map(L.t1.z, 6u, bits, u, one).rgb; }
        o.emissive = mix(o.emissive, iem, lbf);

        // normal
        var n = vec3<f32>(0.0, 0.0, 1.0);
        if (L.t0.y != __NO__) { n = decode_normal(sample_map(L.t0.y, 1u, bits, u, one)); }
        n = normalize(n * vec3<f32>(L.f1.y, L.f1.y, 1.0));
        if (L.t2.x != __NO__) {
            let nd = decode_normal(sample_map(L.t2.x, 8u, bits, u, ds));
            n = normalize(vec3<f32>(n.xy + nd.xy * L.f1.z, n.z));
        }
        o.n = normalize(mix(o.n, n, lbf) + vec3<f32>(0.0, 0.0, 1e-6));

        // clear coat
        var ccm = 1.0;
        if (L.t2.z != __NO__) { ccm = sample_map(L.t2.z, 10u, bits, u, one).r; }
        icc = icc * ccm;
        o.cc = mix(o.cc, icc, lbf);
        var ccrm = 1.0;
        if (L.t2.w != __NO__) { ccrm = sample_map(L.t2.w, 10u, bits, u, one).r; }
        iccr = iccr * ccrm;
        o.ccr = mix(o.ccr, iccr, lbf);

        // retroreflectivity, limited to base colours near the key colour (defaultMat processLayers)
        let kp = L.fl.z;
        let key = vec3<f32>(f32(kp & 255u), f32((kp >> 8u) & 255u), f32((kp >> 16u) & 255u)) / 255.0;
        var limit = 1.0;
        if (any(key > vec3<f32>(0.001))) {
            let an = ib / max(max(ib.r, ib.g), max(ib.b, 1e-4));
            let kn = key / max(max(key.r, key.g), max(key.b, 1e-4));
            limit = clamp(1.0 - length(an - kn) * 2.0, 0.0, 1.0);
        }
        o.retro = mix(o.retro, L.f1.w * limit, lbf);
    }
    return o;
}

// The older single-stage skin layer (material.PreviewMaterial): colour + opacity on its UV set,
// the car paint / layers below where it lets go. Slots: 0 colour, 1 detail, 2 palette, 3 surface,
// 4 layers below, 5 mask.
fn eval_skin(v: VOut, u: UvSet) -> Surf {
    var o: Surf;
    let fl = u32(m.s_under.z + 0.5);
    let use_main = m.s_det.w < 0.5;
    let uvc = select(u.uv0, v.uv, use_main);
    let uvm = select(v.mid01.xy, v.mid, use_main);
    let gcx = dpdx(uvm);
    let gcy = dpdy(uvm);
    let uv_mask = select(uvc, u.uv0, (fl & 2u) != 0u);
    let uv_surf = select(uvc, u.uv0, (fl & 4u) != 0u);
    let uv_under = select(uvc, u.uv0, (fl & 8u) != 0u);
    let uv_det = select(uvc, u.uv0, (fl & 16u) != 0u) * m.s_det.xy;
    let top = m.s_under.w;                              // (see tex, which is quicker with a fixed slot)
    let turn = vec2<f32>(1.0, 1.0 - 2.0 * top);
    let t = tex(0u, uvc * turn + vec2<f32>(0.0, top), gcx * turn, gcy * turn);
    let pm = tex(2u, uvc, gcx, gcy);
    let dt = tex(1u, uv_det, gcx * m.s_det.xy, gcy * m.s_det.xy).rgb;
    let sf = tex(3u, uv_surf, gcx, gcy);
    let ut = tex(4u, uv_under, gcx, gcy);
    let mk = tex(5u, uv_mask, gcx, gcy).r;
    let has_tex = m.s_params.x > 0.5;
    var c = select(m.flat_col.rgb, t.rgb, has_tex);
    if (m.s_params.w > 0.5) {
        let pal = pm.rgb - vec3<f32>(min(pm.r, min(pm.g, pm.b)));
        let cov = max(pal.r, max(pal.g, pal.b)) * pm.a;
        let pc = (m.s_p1.rgb * pal.r + m.s_p2.rgb * pal.g + m.s_p3.rgb * pal.b)
                 / max(pal.r + pal.g + pal.b, 0.0001);
        c = mix(c, pc, cov);
    }
    var cover = select(1.0, t.a, has_tex);
    if (m.s_under.y > 0.5) { cover = mk; }
    var rough = m.s_mat.x;
    var metal = m.s_mat.y;
    var n = vec3<f32>(0.0, 0.0, 1.0);
    if (m.s_params.z > 0.5) {
        n = decode_normal(sf);
        rough = rough * sf.b;
        metal = metal * sf.a;
    }
    if (m.s_params.y > 0.5) {
        cover = cover * blend_detail(1.0, dt.r, 1.0);
        rough = blend_detail(rough, dt.g, 1.0);
        metal = blend_detail(metal, dt.b, 1.0);
    }
    let paint = fr.paint[0].rgb;
    let below = mix(paint, ut.rgb, ut.a * m.s_under.x);
    o.base = mix(below, c, cover);
    o.opacity = 1.0;
    o.n = normalize(mix(vec3<f32>(0.0, 0.0, 1.0), n, cover));
    o.metallic = mix(fr.paint_data[0].y, metal, cover);
    o.roughness = mix(fr.paint_data[0].x, rough, cover);
    o.ao = 1.0;
    o.emissive = vec3<f32>(0.0);
    o.cc = mix(fr.paint_data[0].z, m.s_mat.z, cover);
    o.ccr = mix(fr.paint_data[0].w, m.s_det.z, cover);
    o.retro = m.s_mat.w * cover;
    return o;
}

// stock material flattened by material.build_surface_material (no layered definition found)
fn eval_legacy(u: UvSet) -> Surf {
    var o: Surf;
    let t = tex(0u, u.uv0, u.d0x, u.d0y);
    let sf = tex(3u, u.uv0, u.d0x, u.d0y);
    o.base = select(m.flat_col.rgb, t.rgb, m.s_params.x > 0.5);
    o.opacity = t.a;
    o.n = vec3<f32>(0.0, 0.0, 1.0);
    o.roughness = m.s_mat.x;
    o.metallic = m.s_mat.y;
    if (m.s_params.z > 0.5) {
        o.n = decode_normal(sf);
        o.roughness = o.roughness * sf.b;
        o.metallic = o.metallic * sf.a;
    }
    o.ao = 1.0;
    o.emissive = vec3<f32>(0.0);
    o.cc = m.s_mat.z;
    o.ccr = m.s_det.z;
    o.retro = m.s_mat.w;
    return o;
}

fn env_brdf(spec: vec3<f32>, roughness: f32, dnv: f32) -> vec3<f32> {
    let c0 = vec4<f32>(-1.0, -0.0275, -0.572, 0.022);
    let c1 = vec4<f32>(1.0, 0.0425, 1.04, -0.04);
    let r = roughness * c0 + c1;
    let a004 = min(r.x * r.x, exp2(-9.28 * dnv)) * r.x + r.y;
    let ab = vec2<f32>(-1.04, 1.04) * a004 + r.zw;
    return spec * ab.x + ab.y;
}

fn horizon(r: vec3<f32>, n: vec3<f32>) -> f32 {
    let vis = clamp(1.0 + 1.3 * dot(r, n), 0.0, 1.0);
    return vis * vis;
}

fn env_lod(roughness: f32) -> f32 {
    return clamp(roughness * fr.cam.w - fr.env.y, 0.0, fr.env.w);
}

struct Lit {
    d: vec3<f32>,      // sum of light colour * irradiance (d_lightcolor / PI)
    s: vec3<f32>,      // specular (d_specular / PI)
};

// cluster_shade.cs.hlsl: the level's spot / point lights and sun, with the deferred
// composition of calculateDeferredRTLighting (d_lightcolor and d_specular times PI)
fn level_lights(p: vec3<f32>, n: vec3<f32>, ng: vec3<f32>, vdir: vec3<f32>, spec: vec3<f32>,
                rough: f32, shadows: bool, retro: f32) -> Lit {
    var out: Lit;
    out.d = vec3<f32>(0.0);
    out.s = vec3<f32>(0.0);
    let count = u32(lights[0].x);
    let a = max(rough * rough, 0.002);
    let a2 = a * a;
    let dnv = max(1e-5, dot(n, vdir));
    let reflectance = max(max(spec.r, spec.g), spec.b);
    let f90 = vec3<f32>(clamp(reflectance * 50.0, 0.0, 1.0));
    for (var i = 0u; i < count; i = i + 1u) {
        let b = LIGHT_HEAD + i * LIGHT_STRIDE;
        let l0 = lights[b];
        let l1 = lights[b + 1u];
        let l2 = lights[b + 2u];
        let l3 = lights[b + 3u];
        let kind = u32(l1.w + 0.5);
        var ldir: vec3<f32>;
        var atten = 1.0;
        if (kind == 2u) {
            ldir = -l1.xyz;
        } else {
            let to_light = l0.xyz - p;
            let d2 = max(dot(to_light, to_light), 1e-6);
            let t = d2 * l0.w * l0.w;
            if (t >= 1.0) { continue; }
            ldir = to_light * inverseSqrt(d2);
            let window = clamp(1.0 - t * t, 0.0, 1.0);
            atten = window * window / d2;
            if (kind == 1u) {
                let cos_ang = dot(-ldir, l1.xyz);
                if (cos_ang < l3.x) { continue; }
                atten = atten * clamp((cos_ang - l3.x) * l3.y, 0.0, 1.0);
            }
        }
        let ndl = dot(n, ldir);
        if (ndl <= 0.0 || atten <= 0.0) { continue; }
        var colour = l2.rgb;
        if (l3.w >= 0.0) {
            // (the game takes the mask twice: in the strength and in the colour)
            let tint = light_mask(i32(l3.w), lights[b + 8u].xyz, lights[b + 9u].xyz, -ldir,
                                  dot(-ldir, l1.xyz), kind == 1u);
            atten = atten * max(tint.r, max(tint.g, tint.b));
            colour = colour * tint;
            if (atten <= 0.0) { continue; }
        }
        if (shadows && l3.z >= 0.0) {
            let m = mat4x4<f32>(lights[b + 4u], lights[b + 5u], lights[b + 6u], lights[b + 7u]);
            let bias = ng * (0.01 + 0.03 * (1.0 - clamp(dot(ng, ldir), 0.0, 1.0)));
            atten = atten * light_shadow(i32(l3.z), m, p + bias);
            if (atten <= 0.0) { continue; }
        }
        let irr = ndl * atten * l2.w;
        let h = normalize(ldir + vdir);
        let dnh = max(1e-5, dot(n, h));
        let dvh = max(1e-5, dot(vdir, h));
        let tmp = dnh * dnh * (a2 - 1.0) + 1.0;
        let dd = a2 / (PI * tmp * tmp);
        let gv = ndl * sqrt(a2 + (1.0 - a2) * dnv * dnv);
        let gl = dnv * sqrt(a2 + (1.0 - a2) * ndl * ndl);
        let g = 0.5 / max(gv + gl, 1e-8);
        let f = spec + (f90 - spec) * pow(clamp(1.0 - dvh, 0.0, 1.0), 5.0);
        // brdf_spec.h retroreflection(): spot / point lights only (vectorLightP has no retro
        // lobe), the full irradiance times 1 + coeff * 30 * cos(observation angle)^16
        var retro_mul = 1.0;
        if (retro > 0.0 && kind != 2u) {
            retro_mul = 1.0 + retro * 30.0 * pow(clamp(dot(ldir, vdir), 0.0, 1.0), 16.0);
        }
        out.d += colour * irr * retro_mul;
        out.s += dd * g * f * irr * colour;
    }
    return out;
}

fn sky_colour(dir: vec3<f32>) -> vec3<f32> {
    return textureSampleLevel(env_tex, env_samp, cube_dir(dir), fr.env.z).rgb * mirror_light();
}

// ground under a vehicle in a level drawn only as a cubemap: the backdrop's own colour,
// darkened by how much light the vehicle takes away from that patch of floor
fn shadow_catcher(p: vec3<f32>) -> vec4<f32> {
    let up = vec3<f32>(0.0, 1.0, 0.0);
    let vdir = normalize(fr.cam.xyz - p);
    let lit = level_lights(p, up, up, vdir, vec3<f32>(0.04), 1.0, true, 0.0);
    let open = level_lights(p, up, up, vdir, vec3<f32>(0.04), 1.0, false, 0.0);
    let amb = diffuse_ambient(up);
    let sky = sky_visibility(p, up);
    let full = dot(open.d * PI + amb, vec3<f32>(0.2126, 0.7152, 0.0722));
    let kept = dot(lit.d * PI + amb * sky, vec3<f32>(0.2126, 0.7152, 0.0722));
    let ratio = clamp(kept / max(full, 1e-6), 0.0, 1.0);
    return vec4<f32>(sky_colour(-vdir) * ratio, 1.0);
}

fn uv_set(v: VOut) -> UvSet {
    var u: UvSet;
    u.uv0 = v.uv0;
    u.uv1 = v.uv1;
    // vertex colours are 8-bit sRGB values (like the game's vertex colour stream): linear for lighting
    let vc = v.col.rgb;
    u.vc = select(pow((vc + vec3<f32>(0.055)) / 1.055, vec3<f32>(2.4)), vc / 12.92, vc <= vec3<f32>(0.04045));
    u.d0x = dpdx(v.mid01.xy);
    u.d0y = dpdy(v.mid01.xy);
    u.d1x = dpdx(v.mid01.zw);
    u.d1y = dpdy(v.mid01.zw);
    return u;
}

fn is_left_out(opacity: f32, front: bool) -> bool {
    let flags = m.head.z;
    let alpha = opacity * m.headf.y;
    // translucent: nothing is drawn where the opacity is 0 (permutations.h.hlsl), even with PreMulAlpha
    return ((flags & 1u) != 0u && alpha < m.headf.x) || ((flags & 2u) != 0u && alpha <= 0.0)
        || ((flags & 16u) != 0u && !front) || ((flags & 128u) != 0u && front);
}

// dp1, dp2: how the position changes from this pixel to the next (dpdx, dpdy)
fn shade(v: VOut, front: bool, u: UvSet, dp1: vec3<f32>, dp2: vec3<f32>, s: Surf) -> vec4<f32> {
    let flags = m.head.z;
    let alpha = s.opacity * m.headf.y;
    var ng = normalize(v.n);
    if (!front) { ng = -ng; }
    // tangent frame from UV set 0, like the vertex tangents the game builds
    let dp2p = cross(dp2, ng);
    let dp1p = cross(ng, dp1);
    let tt = dp2p * u.d0x.x + dp1p * u.d0y.x;
    let bb = dp2p * u.d0x.y + dp1p * u.d0y.y;
    let inv = inverseSqrt(max(max(dot(tt, tt), dot(bb, bb)), 1e-20));
    let n = normalize(tt * inv * s.n.x + bb * inv * s.n.y + ng * s.n.z);

    var base = max(s.base, vec3<f32>(0.0));
    if ((flags & 32u) != 0u) { base = base * clamp(alpha, 0.0, 1.0); }
    let metal = clamp(s.metallic, 0.0, 1.0);
    let rough = clamp(s.roughness, 0.0, 1.0);
    let ao = clamp(s.ao, 0.0, 1.0);
    let diff = clamp((1.0 - metal) * base, vec3<f32>(0.0), vec3<f32>(1.0));
    let spec = max(vec3<f32>(0.001), clamp(mix(vec3<f32>(0.04), base, metal), vec3<f32>(0.0), vec3<f32>(1.0)));

    let vdir = normalize(fr.cam.xyz - v.pos);
    let dnv = dot(vdir, n);
    // ambient visibility (the game's GTAO): only surfaces that face up can be closed in from above
    let open_sky = mix(1.0, sky_visibility(v.pos, ng), clamp(n.y, 0.0, 1.0) * 0.9);
    let vis = ao * open_sky;
    var col = diff / PI * diffuse_ambient(n) * vis;

    let r = reflect(-vdir, n);
    let hv = select(1.0, horizon(r, ng), any(ng != n));
    var rf = vec3<f32>(1.0);
    let ibl = select(1.0, 0.0, (flags & 64u) != 0u);
    if ((flags & 8u) != 0u) {
        rf = clamp(s.cc, 0.0, 1.0) * env_brdf(vec3<f32>(0.04), clamp(s.ccr, 0.0, 1.0), dnv) * hv;
        let coat = textureSampleLevel(env_tex, env_samp, cube_dir(r), env_lod(clamp(s.ccr, 0.0, 1.0))).rgb;
        col += coat * rf * vis * mirror_light() * ibl;
        rf = vec3<f32>(1.0) - rf;
    }
    let resp = rf * env_brdf(spec, rough, dnv) * vis * hv;
    col += textureSampleLevel(env_tex, env_samp, cube_dir(r), env_lod(rough)).rgb * resp * mirror_light() * ibl;
    // translucent materials carry coverage in that gbuffer alpha instead, so no retro
    let retro = select(clamp(s.retro, 0.0, 1.0), 0.0, (flags & 2u) != 0u);
    let lit = level_lights(v.pos, n, ng, vdir, spec, rough, true, retro);
    col += diff * lit.d + lit.s * PI;
    col += s.emissive;

    let out_alpha = select(1.0, clamp(alpha, 0.0, 1.0), (flags & 2u) != 0u);
    // (the target holds no more than 65504)
    return vec4<f32>(clamp(col, vec3<f32>(0.0), vec3<f32>(60000.0)), out_alpha);
}

// The game's materials (MODE_LAYERED) and all the others have a shader of their own: Direct3D's
// compiler works on both at once, and the first picture mostly needs only the first one.
@fragment
fn fs_layers(v: VOut, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    let u = uv_set(v);
    let dp1 = dpdx(v.pos);
    let dp2 = dpdy(v.pos);
    let s = eval_layers(u);
    if (is_left_out(s.opacity, front)) { discard; }
    return shade(v, front, u, dp1, dp2, s);
}

@fragment
fn fs_plain(v: VOut, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    let u = uv_set(v);
    let dp1 = dpdx(v.pos);
    let dp2 = dpdy(v.pos);
    let mode = m.head.y;
    var s: Surf;
    if (mode == 2u) {
        s = eval_skin(v, u);
    } else if (mode == 3u) {
        s = eval_legacy(u);
    } else {
        s.base = m.flat_col.rgb;
        s.opacity = 1.0;
        s.n = vec3<f32>(0.0, 0.0, 1.0);
        s.metallic = 0.0;
        s.roughness = m.flat_col.w;
        s.ao = 1.0;
        s.emissive = vec3<f32>(0.0);
        s.cc = m.s_mat.z;
        s.ccr = m.s_det.z;
        s.retro = 0.0;
    }
    if (is_left_out(s.opacity, front)) { discard; }
    return shade(v, front, u, dp1, dp2, s);
}

@fragment
fn fs_catcher(v: VOut) -> @location(0) vec4<f32> {
    return shadow_catcher(v.pos);
}
"""

_SKY = """
struct SkyOut {
    @builtin(position) clip: vec4<f32>,
    @location(0) ndc: vec2<f32>,
};

@vertex
fn vs_sky(@builtin(vertex_index) i: u32) -> SkyOut {
    var o: SkyOut;
    let p = vec2<f32>(f32((i << 1u) & 2u), f32(i & 2u)) * 2.0 - 1.0;
    o.clip = vec4<f32>(p, 1.0, 1.0);
    o.ndc = p;
    return o;
}

@fragment
fn fs_sky(v: SkyOut) -> @location(0) vec4<f32> {
    let far = fr.inv_view_proj * vec4<f32>(v.ndc, 1.0, 1.0);
    let dir = normalize(far.xyz / far.w - fr.cam.xyz);
    return vec4<f32>(sky_colour(dir), 1.0);
}
"""

SHADOW_WGSL = """
@group(0) @binding(0) var<uniform> light_view_proj: mat4x4<f32>;

@vertex
fn vs_shadow(@location(0) pos: vec3<f32>) -> @builtin(position) vec4<f32> {
    return light_view_proj * vec4<f32>(pos, 1.0);
}
"""

DOWNSAMPLE_WGSL = """
@group(0) @binding(0) var src: texture_2d<f32>;
@group(0) @binding(1) var samp: sampler;

struct DsOut {
    @builtin(position) clip: vec4<f32>,
    @location(0) uv: vec2<f32>,
};

@vertex
fn vs_ds(@builtin(vertex_index) i: u32) -> DsOut {
    var o: DsOut;
    let p = vec2<f32>(f32((i << 1u) & 2u), f32(i & 2u));
    o.clip = vec4<f32>(p * 2.0 - 1.0, 0.0, 1.0);
    o.uv = vec2<f32>(p.x, 1.0 - p.y);
    return o;
}

// 2x2 box mip of one cube face (the bilinear tap at the texel corner averages four texels)
@fragment
fn fs_ds(v: DsOut) -> @location(0) vec4<f32> {
    return vec4<f32>(textureSampleLevel(src, samp, v.uv, 0.0).rgb, 1.0);
}
"""

PREFILTER_WGSL = """
// GGX prefiltered reflection mips of the live capture, like the game's prefiltered cubemaps: mip m holds
// roughness m / (mips - 1) (env_lod), convolved with filtered importance sampling (Karis 2013, Krivanek 2007)
@group(0) @binding(0) var src: texture_cube<f32>;
@group(0) @binding(1) var samp: sampler;
@group(0) @binding(2) var<uniform> pf: vec4<f32>;   // face, roughness, source size, target size

const PI: f32 = 3.14159265359;
const SAMPLES: u32 = 96u;

struct PfOut {
    @builtin(position) clip: vec4<f32>,
};

@vertex
fn vs_pf(@builtin(vertex_index) i: u32) -> PfOut {
    var o: PfOut;
    let p = vec2<f32>(f32((i << 1u) & 2u), f32(i & 2u));
    o.clip = vec4<f32>(p * 2.0 - 1.0, 0.0, 1.0);
    return o;
}

// direction of a texel of cube face ``face`` (s right, t down, both -1..1), the D3D / Vulkan / WebGPU layout
fn face_dir(face: u32, s: f32, t: f32) -> vec3<f32> {
    switch face {
        case 0u: { return vec3<f32>(1.0, -t, -s); }
        case 1u: { return vec3<f32>(-1.0, -t, s); }
        case 2u: { return vec3<f32>(s, 1.0, t); }
        case 3u: { return vec3<f32>(s, -1.0, -t); }
        case 4u: { return vec3<f32>(s, -t, 1.0); }
        default: { return vec3<f32>(-s, -t, -1.0); }
    }
}

@fragment
fn fs_pf(v: PfOut) -> @location(0) vec4<f32> {
    let st = v.clip.xy / pf.w * 2.0 - 1.0;
    let n = normalize(face_dir(u32(pf.x), st.x, st.y));
    let rough = pf.y;
    if (rough <= 0.0) {
        return vec4<f32>(textureSampleLevel(src, samp, n, 0.0).rgb, 1.0);
    }
    let a = rough * rough;
    let a2 = a * a;
    let up = select(vec3<f32>(0.0, 0.0, 1.0), vec3<f32>(1.0, 0.0, 0.0), abs(n.z) > 0.999);
    let tx = normalize(cross(up, n));
    let ty = cross(n, tx);
    let texel_solid = 4.0 * PI / (6.0 * pf.z * pf.z);
    var acc = vec3<f32>(0.0);
    var weight = 0.0;
    for (var i = 0u; i < SAMPLES; i = i + 1u) {
        let xi = vec2<f32>(f32(i) / f32(SAMPLES), f32(reverseBits(i)) * 2.3283064365386963e-10);
        let phi = 2.0 * PI * xi.x;
        let cos_t = sqrt((1.0 - xi.y) / (1.0 + (a2 - 1.0) * xi.y));
        let sin_t = sqrt(max(0.0, 1.0 - cos_t * cos_t));
        let h = tx * (sin_t * cos(phi)) + ty * (sin_t * sin(phi)) + n * cos_t;
        let l = 2.0 * dot(n, h) * h - n;
        let nl = dot(n, l);
        if (nl > 0.0) {
            // n = v: pdf(l) = D(h) / 4
            let q = cos_t * cos_t * (a2 - 1.0) + 1.0;
            let pdf = a2 / (PI * q * q) * 0.25;
            let sample_solid = 1.0 / (f32(SAMPLES) * pdf + 1e-6);
            let lod = max(0.5 * log2(sample_solid / texel_solid) + 1.0, 0.0);
            acc += textureSampleLevel(src, samp, l, lod).rgb * nl;
            weight += nl;
        }
    }
    return vec4<f32>(acc / max(weight, 1e-4), 1.0);
}
"""

SH_WGSL = """
const PI: f32 = 3.14159265359;
@group(0) @binding(0) var cube: texture_cube<f32>;
@group(0) @binding(1) var samp: sampler;
@group(0) @binding(2) var<storage, read_write> out_sh: array<vec4<f32>, 9>;
@group(0) @binding(3) var<uniform> params: vec4<f32>;     // x = mip level

var<workgroup> acc: array<vec4<f32>, 256>;

fn plastic(i: u32) -> vec2<f32> {
    let bx = i * 3242174889u;
    let by = i * 2447445414u;
    return vec2<f32>(f32(bx >> 8u), f32(by >> 8u)) * (1.0 / 16777216.0);
}

fn hemi(u: vec2<f32>) -> vec3<f32> {
    let phi = u.y * 2.0 * PI;
    let ct = 1.0 - u.x;
    let st = sqrt(max(0.0, 1.0 - ct * ct));
    return normalize(vec3<f32>(cos(phi) * st, sin(phi) * st, ct));
}

fn basis(c: u32, n: vec3<f32>) -> f32 {
    switch c {
        case 0u: { return 0.282095; }
        case 1u: { return -0.488603 * n.y; }
        case 2u: { return 0.488603 * n.z; }
        case 3u: { return -0.488603 * n.x; }
        case 4u: { return 1.092548 * n.x * n.y; }
        case 5u: { return -1.092548 * n.y * n.z; }
        case 6u: { return 0.315392 * (3.0 * n.z * n.z - 1.0); }
        case 7u: { return -1.092548 * n.x * n.z; }
        default: { return 0.546274 * (n.x * n.x - n.y * n.y); }
    }
}

@compute @workgroup_size(256)
fn cs_sh(@builtin(local_invocation_index) li: u32) {
    let d = hemi(plastic(li));
    let cu = textureSampleLevel(cube, samp, d, params.x).rgb;
    let cl = textureSampleLevel(cube, samp, -d, params.x).rgb;
    for (var c = 0u; c < 9u; c = c + 1u) {
        acc[li] = vec4<f32>(basis(c, d) * cu + basis(c, -d) * cl, 0.0);
        workgroupBarrier();
        for (var s = 128u; s > 0u; s = s >> 1u) {
            if (li < s) { acc[li] = acc[li] + acc[li + s]; }
            workgroupBarrier();
        }
        if (li == 0u) { out_sh[c] = acc[0] * (4.0 * PI / 512.0); }
        workgroupBarrier();
    }
}
"""


EXPOSURE_WGSL = """
@group(0) @binding(0) var hdr: texture_2d<f32>;
@group(0) @binding(1) var<storage, read_write> ex: array<f32, 4>;
@group(0) @binding(2) var<uniform> ep: array<vec4<f32>, 3>;

const BINS: u32 = 128u;
const LOG_MIN: f32 = -20.0;
const LOG_RANGE: f32 = 40.0;
const LOW: f32 = 0.30;               // the darkest and the brightest part of the picture do not count
const HIGH: f32 = 0.90;
const NITS: f32 = 10.636;            // log2 of the game's light units in one of the preview's
const DARK: vec2<f32> = vec2<f32>(-14.0, -4.0);      // log2 light in the game's units: black counts less
const TOP: f32 = 0.97;               // the brightest part may reach TOP_LIGHT, then exposure closes down
const TOP_LIGHT: f32 = 2.0;
const TOP_STRENGTH: f32 = 0.75;
const TOP_MAX_EV: f32 = 2.0;
const WEIGHT_UNIT: f32 = 64.0;       // whole numbers for the shared sums
const LOG_UNIT: f32 = 64.0;
var<workgroup> weights: array<atomic<u32>, 128>;
var<workgroup> sums: array<atomic<i32>, 128>;

@compute @workgroup_size(256)
fn cs_exposure(@builtin(local_invocation_index) li: u32) {
    if (li < BINS) {                                     // not every driver starts with zeros
        atomicStore(&weights[li], 0u);
        atomicStore(&sums[li], 0);
    }
    workgroupBarrier();
    let w = u32(ep[1].x);
    let h = u32(ep[1].y);
    for (var k = li; k < 16384u; k = k + 256u) {
        let gx = k % 128u;
        let gy = k / 128u;
        let px = vec2<i32>(i32((gx * 2u + 1u) * w / 256u), i32((gy * 2u + 1u) * h / 256u));
        let c = max(textureLoad(hdr, px, 0).rgb, vec3<f32>(0.0));
        let lum = min(dot(c, vec3<f32>(0.2126, 0.7152, 0.0722)), 65504.0);
        if (!(lum > 0.0)) { continue; }                  // pure black says nothing about the light
        let l = clamp(log2(lum), LOG_MIN, 16.0);
        let d = vec2<f32>(f32(gx) + 0.5, f32(gy) + 0.5) / 128.0 - 0.5;
        let weight = round(exp(-dot(d, d) * (0.5 / 0.09)) * WEIGHT_UNIT);     // the middle counts most
        let b = min(u32((l - LOG_MIN) / LOG_RANGE * f32(BINS)), BINS - 1u);
        atomicAdd(&weights[b], u32(weight));
        atomicAdd(&sums[b], i32(round(l * weight * LOG_UNIT)));
    }
    workgroupBarrier();
    if (li != 0u) { return; }

    var n: array<f32, 128>;
    var mean: array<f32, 128>;
    var dark: array<f32, 128>;
    var total = 0.0;
    var lit = 0.0;
    for (var b = 0u; b < BINS; b = b + 1u) {
        n[b] = f32(atomicLoad(&weights[b]));
        mean[b] = f32(atomicLoad(&sums[b])) / max(n[b] * LOG_UNIT, 1.0);
        dark[b] = smoothstep(DARK.x, DARK.y, mean[b] + NITS);
        total = total + n[b];
        lit = lit + n[b] * dark[b];
    }
    if (total > 0.0 && (ep[2].x < 0.5 || ex[2] <= 0.0)) {
        let filtered = smoothstep(0.0, 0.01, lit / total);
        total = 0.0;
        for (var b = 0u; b < BINS; b = b + 1u) {
            n[b] = n[b] * mix(1.0, dark[b], filtered);
            total = total + n[b];
        }
        var prefix = 0.0;
        var sum_log = 0.0;
        var weight = 0.0;
        var top = -1e30;
        for (var b = 0u; b < BINS; b = b + 1u) {
            let next = prefix + n[b];
            let keep = max(0.0, min(next, HIGH * total) - max(prefix, LOW * total));
            sum_log = sum_log + mean[b] * keep;
            weight = weight + keep;
            if (top < -1e29 && n[b] > 0.0 && next >= TOP * total) { top = mean[b]; }
            prefix = next;
        }
        if (weight > 0.0) {
            let avg = sum_log / weight;
            var protect = 0.0;
            if (top > -1e29) {
                protect = min(TOP_STRENGTH * max(log2(ep[0].x) + top - avg - log2(TOP_LIGHT), 0.0), TOP_MAX_EV);
            }
            ex[1] = avg + protect;
            ex[2] = ep[0].x / exp2(avg + protect);
        }
    }
    if (ex[2] <= 0.0) { ex[2] = 1.0; }                   // nothing but black so far
    ex[0] = clamp(ex[2] * ep[0].y, ep[1].z, ep[1].w);
}
"""

_LOCAL_WGSL = """
const BINS: u32 = 32u;
const TILE: u32 = 64u;
const LOG_MIN: f32 = -20.0;
const LOG_RANGE: f32 = 36.0;
const LUMA: vec3<f32> = vec3<f32>(0.2126, 0.7152, 0.0722);

fn quarter() -> vec2<u32> { return max(vec2<u32>(ep[1].xy) / 4u, vec2<u32>(1u)); }
fn tiles() -> vec2<u32> { return (quarter() + TILE - 1u) / TILE; }
fn bin_of(l: f32) -> f32 { return clamp((l - LOG_MIN) / LOG_RANGE, 0.0, 1.0) * f32(BINS - 1u); }
"""

LOCAL_WGSL = """
@group(0) @binding(0) var hdr: texture_2d<f32>;
@group(0) @binding(1) var<storage, read> ex: array<f32, 4>;
@group(0) @binding(2) var<uniform> ep: array<vec4<f32>, 3>;
@group(0) @binding(3) var<storage, read_write> sharp: array<f32>;
@group(0) @binding(4) var<storage, read_write> soft: array<f32>;       // its second half: blurred sideways
@group(0) @binding(5) var<storage, read_write> grid: array<vec2<f32>>;
""" + _LOCAL_WGSL + """
@compute @workgroup_size(8, 8)
fn cs_light(@builtin(global_invocation_id) id: vec3<u32>) {
    let q = quarter();
    if (any(id.xy >= q)) { return; }
    let size = vec2<u32>(ep[1].xy);
    let scale = vec2<f32>(size) / vec2<f32>(q);
    let lo = vec2<f32>(id.xy) * scale;
    let hi = min(vec2<f32>(id.xy + 1u) * scale, vec2<f32>(size));
    let first = vec2<u32>(floor(lo));
    let end = min(vec2<u32>(ceil(hi)), size);
    var sum = 0.0;
    var weight = 0.0;
    for (var y = first.y; y < end.y; y = y + 1u) {
        let wy = max(0.0, min(f32(y + 1u), hi.y) - max(f32(y), lo.y));
        for (var x = first.x; x < end.x; x = x + 1u) {
            let k = wy * max(0.0, min(f32(x + 1u), hi.x) - max(f32(x), lo.x));
            sum = sum + dot(textureLoad(hdr, vec2<i32>(i32(x), i32(y)), 0).rgb, LUMA) * k;
            weight = weight + k;
        }
    }
    sharp[id.y * q.x + id.x] = log2(clamp(sum / max(weight, 1e-6) * ex[0], 1e-6, 65504.0));
}

const BLUR: array<f32, 5> = array<f32, 5>(0.2270270270, 0.1945945946, 0.1216216216, 0.0540540541, 0.0162162162);

@compute @workgroup_size(8, 8)
fn cs_blur_x(@builtin(global_invocation_id) id: vec3<u32>) {
    let q = quarter();
    if (any(id.xy >= q)) { return; }
    let row = id.y * q.x;
    var sum = sharp[row + id.x] * BLUR[0];
    for (var i = 1u; i < 5u; i = i + 1u) {
        sum = sum + (sharp[row + id.x - min(i, id.x)] + sharp[row + min(id.x + i, q.x - 1u)]) * BLUR[i];
    }
    soft[q.x * q.y + row + id.x] = sum;
}

@compute @workgroup_size(8, 8)
fn cs_blur_y(@builtin(global_invocation_id) id: vec3<u32>) {
    let q = quarter();
    if (any(id.xy >= q)) { return; }
    let at = q.x * q.y + id.x;
    var sum = soft[at + id.y * q.x] * BLUR[0];
    for (var i = 1u; i < 5u; i = i + 1u) {
        sum = sum + (soft[at + (id.y - min(i, id.y)) * q.x] + soft[at + min(id.y + i, q.y - 1u) * q.x]) * BLUR[i];
    }
    soft[id.y * q.x + id.x] = sum;
}

var<workgroup> weights: array<atomic<u32>, 32>;
var<workgroup> sums: array<atomic<i32>, 32>;

@compute @workgroup_size(8, 8)
fn cs_grid(@builtin(workgroup_id) tile: vec3<u32>, @builtin(local_invocation_id) id: vec3<u32>,
           @builtin(local_invocation_index) li: u32) {
    if (li < BINS) {
        atomicStore(&weights[li], 0u);
        atomicStore(&sums[li], 0);
    }
    workgroupBarrier();
    let q = quarter();
    let first = tile.xy * TILE;
    for (var k = 0u; k < 64u; k = k + 1u) {              // 8 x 8 of the tile's points for each
        let p = first + id.xy * 8u + vec2<u32>(k % 8u, k / 8u);
        if (any(p >= q)) { continue; }
        let l = sharp[p.y * q.x + p.x];
        let f = bin_of(l);
        let b = u32(floor(f));
        let upper = round(fract(f) * 4096.0);            // whole numbers for the shared sums
        let lower = 4096.0 - upper;
        atomicAdd(&weights[b], u32(lower));
        atomicAdd(&sums[b], i32(round(l * lower * 4.0)));
        if (upper > 0.0) {
            atomicAdd(&weights[min(b + 1u, BINS - 1u)], u32(upper));
            atomicAdd(&sums[min(b + 1u, BINS - 1u)], i32(round(l * upper * 4.0)));
        }
    }
    workgroupBarrier();
    if (li < BINS) {
        let extent = vec2<f32>(min(q - first, vec2<u32>(TILE)));
        let share = 1.0 / (4096.0 * extent.x * extent.y);
        grid[(tile.y * tiles().x + tile.x) * BINS + li] =
            vec2<f32>(f32(atomicLoad(&sums[li])) * share * 0.25, f32(atomicLoad(&weights[li])) * share);
    }
}
"""

_LOCAL_GAIN_WGSL = _LOCAL_WGSL + """
const STEP: f32 = 0.9;               // middle grey, where nothing changes, is 1.0
const SOFT: f32 = 0.6;

fn soft_at(p: vec2<i32>, q: vec2<i32>) -> f32 {
    let c = clamp(p, vec2<i32>(0), q - 1);
    return soft[c.y * q.x + c.x];
}

fn grid_at(p: vec2<i32>, n: vec2<i32>, f: f32) -> vec2<f32> {
    let c = clamp(p, vec2<i32>(0), n - 1);
    let at = u32(c.y * n.x + c.x) * BINS;
    let b = u32(floor(f));
    return mix(grid[at + b], grid[at + min(b + 1u, BINS - 1u)], fract(f));
}

fn local_gain(c: vec3<f32>, uv: vec2<f32>) -> f32 {
    let q = vec2<i32>(quarter());
    let n = vec2<i32>(tiles());
    let at = uv * vec2<f32>(q);
    let p = at - 0.5;
    let i = vec2<i32>(floor(p));
    let t = fract(p);
    let blurred = mix(mix(soft_at(i, q), soft_at(i + vec2<i32>(1, 0), q), t.x),
                      mix(soft_at(i + vec2<i32>(0, 1), q), soft_at(i + vec2<i32>(1, 1), q), t.x), t.y);
    let f = bin_of(log2(clamp(dot(max(c, vec3<f32>(0.0)), LUMA), 1e-6, 65504.0)));
    let gp = at / f32(TILE) - 0.5;
    let gi = vec2<i32>(floor(gp));
    let gt = fract(gp);
    let s = mix(mix(grid_at(gi, n, f), grid_at(gi + vec2<i32>(1, 0), n, f), gt.x),
                mix(grid_at(gi + vec2<i32>(0, 1), n, f), grid_at(gi + vec2<i32>(1, 1), n, f), gt.x), gt.y);
    let near = select(s.x / max(s.y, 1e-6), blurred, s.y < 1e-6);
    return exp2((STEP - 1.0) * mix(near, blurred, SOFT));
}
"""

_BLOOM_STORE_WGSL = """
fn stored(c: vec3<f32>) -> vec4<f32> {
    return vec4<f32>(bitcast<vec3<f32>>(bitcast<vec3<u32>>(max(c, vec3<f32>(0.0)))
                                        & vec3<u32>(0xFFFE0000u, 0xFFFE0000u, 0xFFFC0000u)), 1.0);
}
"""

BLOOM_FIRST_WGSL = """
@group(0) @binding(0) var hdr: texture_2d<f32>;
@group(0) @binding(1) var<storage, read> ex: array<f32, 4>;
@group(0) @binding(2) var<uniform> ep: array<vec4<f32>, 3>;
@group(0) @binding(3) var smooth_sampler: sampler;
@group(0) @binding(4) var<storage, read> soft: array<f32>;
@group(0) @binding(5) var<storage, read> grid: array<vec2<f32>>;
@group(0) @binding(6) var made: texture_storage_2d<rgba16float, write>;
""" + _LOCAL_GAIN_WGSL + _BLOOM_STORE_WGSL + """
const THRESHOLD: f32 = 8.0;
const KNEE: f32 = 0.1;

@compute @workgroup_size(8, 8)
fn cs_first(@builtin(global_invocation_id) id: vec3<u32>) {
    let half_size = textureDimensions(made);
    if (any(id.xy >= half_size)) { return; }
    let size = ep[1].xy;
    let inside = size / vec2<f32>(textureDimensions(hdr));
    let uv = (vec2<f32>(id.xy) + 0.5) / vec2<f32>(half_size);
    var sum = vec3<f32>(0.0);
    var weight = 0.0;
    for (var k = 0u; k < 4u; k = k + 1u) {
        let step = vec2<f32>(f32(k % 2u), f32(k / 2u)) * 2.0 - 1.0;
        let at = clamp(uv + step / size, 0.5 / size, 1.0 - 0.5 / size);
        var c = clamp(textureSampleLevel(hdr, smooth_sampler, at * inside, 0.0).rgb * ex[0],
                      vec3<f32>(0.0), vec3<f32>(65504.0));
        c = c * local_gain(c, at);
        let k1 = 1.0 / (1.0 + dot(c, LUMA));             // one glaring pixel does not flicker
        sum = sum + c * k1;
        weight = weight + k1;
    }
    let c = min(sum / weight, vec3<f32>(50.0));
    let bright = max(c.r, max(c.g, c.b));
    let r = clamp(bright - (THRESHOLD - KNEE), 0.0, 2.0 * KNEE);
    let over = max(0.25 / KNEE * r * r, bright - THRESHOLD) / max(bright, 0.001);
    textureStore(made, vec2<i32>(id.xy), stored(c * over));
}
"""

BLOOM_WGSL = """
@group(0) @binding(0) var source: texture_2d<f32>;       // one level larger (down) or smaller (up)
@group(0) @binding(1) var same: texture_2d<f32>;         // up: this level on the way down
@group(0) @binding(2) var smooth_sampler: sampler;
@group(0) @binding(3) var made: texture_storage_2d<rgba16float, write>;
""" + _BLOOM_STORE_WGSL + """
const SPREAD: f32 = 0.7;

fn tap(uv: vec2<f32>, texel: vec2<f32>, x: f32, y: f32) -> vec3<f32> {
    return textureSampleLevel(source, smooth_sampler, uv + vec2<f32>(x, y) * texel, 0.0).rgb;
}

@compute @workgroup_size(8, 8)
fn cs_down(@builtin(global_invocation_id) id: vec3<u32>) {
    let size = textureDimensions(made);
    if (any(id.xy >= size)) { return; }
    let uv = (vec2<f32>(id.xy) + 0.5) / vec2<f32>(size);
    let t = 1.0 / vec2<f32>(textureDimensions(source));
    let inner = tap(uv, t, -0.5, -0.5) + tap(uv, t, 0.5, -0.5) + tap(uv, t, -0.5, 0.5) + tap(uv, t, 0.5, 0.5);
    let corners = tap(uv, t, -1.0, -1.0) + tap(uv, t, 1.0, -1.0) + tap(uv, t, -1.0, 1.0) + tap(uv, t, 1.0, 1.0);
    let sides = tap(uv, t, 0.0, -1.0) + tap(uv, t, -1.0, 0.0) + tap(uv, t, 1.0, 0.0) + tap(uv, t, 0.0, 1.0);
    let c = inner * 0.125 + corners * 0.03125 + sides * 0.0625 + tap(uv, t, 0.0, 0.0) * 0.125;
    textureStore(made, vec2<i32>(id.xy), stored(c));
}

@compute @workgroup_size(8, 8)
fn cs_up(@builtin(global_invocation_id) id: vec3<u32>) {
    let size = textureDimensions(made);
    if (any(id.xy >= size)) { return; }
    let uv = (vec2<f32>(id.xy) + 0.5) / vec2<f32>(size);
    let t = 1.0 / vec2<f32>(textureDimensions(source));
    let corners = tap(uv, t, -1.0, -1.0) + tap(uv, t, 1.0, -1.0) + tap(uv, t, -1.0, 1.0) + tap(uv, t, 1.0, 1.0);
    let sides = tap(uv, t, 0.0, -1.0) + tap(uv, t, -1.0, 0.0) + tap(uv, t, 1.0, 0.0) + tap(uv, t, 0.0, 1.0);
    let c = (corners + sides * 2.0 + tap(uv, t, 0.0, 0.0) * 4.0) / 16.0;
    textureStore(made, vec2<i32>(id.xy), stored(textureLoad(same, vec2<i32>(id.xy), 0).rgb + c * SPREAD));
}
"""

TONEMAP_WGSL = """
@group(0) @binding(0) var hdr: texture_2d<f32>;
@group(0) @binding(1) var<storage, read> ex: array<f32, 4>;
@group(0) @binding(2) var<uniform> ep: array<vec4<f32>, 3>;
@group(0) @binding(3) var halo: texture_2d<f32>;
@group(0) @binding(4) var smooth_sampler: sampler;
@group(0) @binding(5) var<storage, read> soft: array<f32>;
@group(0) @binding(6) var<storage, read> grid: array<vec2<f32>>;
""" + _LOCAL_GAIN_WGSL + """
const HALO: f32 = 0.7;

struct TOut {
    @builtin(position) clip: vec4<f32>,
};

@vertex
fn vs_tonemap(@builtin(vertex_index) i: u32) -> TOut {
    var o: TOut;
    let p = vec2<f32>(f32((i << 1u) & 2u), f32(i & 2u)) * 2.0 - 1.0;
    o.clip = vec4<f32>(p, 0.0, 1.0);
    return o;
}

// GT7 tone mapping (shaders/common/tonemap/GT7ToneMapping.h.hlsl, Polyphony Digital, MIT): the game's
// default operator. SDR, ICtCp, input linear Rec.709 converted to Rec.2020; frame buffer 1.0 = 100 nits,
// paper white 250 nits.
const GT7_PEAK: f32 = 2.5;
const GT7_MID: f32 = 0.538;
const GT7_LINEAR: f32 = 0.444;
const GT7_TOE: f32 = 1.28;
const GT7_KA: f32 = 2.963333333;
const GT7_KB: f32 = -3.373351238;
const GT7_KC: f32 = -0.539568345;
const GT7_UCS_TARGET: f32 = 0.602559155;   // ICtCp intensity of (2.5, 2.5, 2.5)

fn gt7_inv_eotf(v: f32) -> f32 {
    let ym = pow(max(v * 0.01, 0.0), 0.1593017578125);
    return exp2(78.84375 * (log2(0.8359375 + 18.8515625 * ym) - log2(1.0 + 18.6875 * ym)));
}

fn gt7_eotf(n: f32) -> f32 {
    let np = pow(clamp(n, 0.0, 1.0), 1.0 / 78.84375);
    let l = max(np - 0.8359375, 0.0) / (18.8515625 - 18.6875 * np);
    return pow(l, 1.0 / 0.1593017578125) * 100.0;
}

fn gt7_to_ictcp(c: vec3<f32>) -> vec3<f32> {
    let l = gt7_inv_eotf((c.r * 1688.0 + c.g * 2146.0 + c.b * 262.0) / 4096.0);
    let m = gt7_inv_eotf((c.r * 683.0 + c.g * 2951.0 + c.b * 462.0) / 4096.0);
    let s = gt7_inv_eotf((c.r * 99.0 + c.g * 309.0 + c.b * 3688.0) / 4096.0);
    return vec3<f32>((2048.0 * l + 2048.0 * m) / 4096.0,
                     (6610.0 * l - 13613.0 * m + 7003.0 * s) / 4096.0,
                     (17933.0 * l - 17390.0 * m - 543.0 * s) / 4096.0);
}

fn gt7_from_ictcp(c: vec3<f32>) -> vec3<f32> {
    let l = gt7_eotf(c.x + 0.00860904 * c.y + 0.11103 * c.z);
    let m = gt7_eotf(c.x - 0.00860904 * c.y - 0.11103 * c.z);
    let s = gt7_eotf(c.x + 0.560031 * c.y - 0.320627 * c.z);
    return max(vec3<f32>(3.43661 * l - 2.50645 * m + 0.0698454 * s,
                         -0.79133 * l + 1.98360 * m - 0.192271 * s,
                         -0.0259499 * l - 0.0989137 * m + 1.12486 * s), vec3<f32>(0.0));
}

fn gt7_curve(x: f32) -> f32 {
    if (x < 0.0) { return 0.0; }
    let t = clamp(x / GT7_MID, 0.0, 1.0);
    let w_lin = t * t * (3.0 - 2.0 * t);
    if (x < GT7_LINEAR * GT7_PEAK) {
        var toe = 0.0;
        if (x > 0.0) { toe = GT7_MID * pow(x / GT7_MID, GT7_TOE); }
        return (1.0 - w_lin) * toe + w_lin * x;
    }
    return GT7_KA + GT7_KB * exp(x * GT7_KC);
}

fn gt7_tonemap(c709: vec3<f32>) -> vec3<f32> {
    let c = max(vec3<f32>(
        dot(vec3<f32>(0.627404, 0.329282, 0.0433136), c709),
        dot(vec3<f32>(0.069097, 0.919541, 0.0113612), c709),
        dot(vec3<f32>(0.0163916, 0.0880132, 0.895595), c709)), vec3<f32>(0.0));
    let ucs = gt7_to_ictcp(c);
    let skewed = vec3<f32>(gt7_curve(c.r), gt7_curve(c.g), gt7_curve(c.b));
    let skewed_ucs = gt7_to_ictcp(skewed);
    let fade = clamp((ucs.x / GT7_UCS_TARGET - 0.98) / (1.16 - 0.98), 0.0, 1.0);
    let chroma = 1.0 - fade * fade * (3.0 - 2.0 * fade);
    let scaled = gt7_from_ictcp(vec3<f32>(skewed_ucs.x, ucs.y * chroma, ucs.z * chroma));
    let b = min(mix(skewed, scaled, 0.6), vec3<f32>(GT7_PEAK)) / GT7_PEAK;
    return vec3<f32>(
        dot(vec3<f32>(1.660496, -0.587656, -0.072840), b),
        dot(vec3<f32>(-0.124547, 1.132900, -0.008352), b),
        dot(vec3<f32>(-0.018154, -0.100597, 1.118751), b));
}

fn to_srgb(c: vec3<f32>) -> vec3<f32> {
    let lo = c * 12.92;
    let hi = 1.055 * pow(c, vec3<f32>(1.0 / 2.4)) - 0.055;
    return select(hi, lo, c <= vec3<f32>(0.0031308));
}

@fragment
fn fs_tonemap(v: TOut) -> @location(0) vec4<f32> {
    // shaders/common/postFx/hdr/combinePass (main_coconut)
    let uv = v.clip.xy / ep[1].xy;
    var c = textureLoad(hdr, vec2<i32>(v.clip.xy), 0).rgb * ex[0];
    c = c * local_gain(c, uv) + textureSampleLevel(halo, smooth_sampler, uv, 0.0).rgb * HALO;
    return vec4<f32>(to_srgb(clamp(gt7_tonemap(c), vec3<f32>(0.0), vec3<f32>(1.0))), 1.0);
}
"""


MIPS_WGSL = """
struct Step {                    // a level and the one it is made from, in words of the buffer
    src: u32, src_pitch: u32, src_w: u32, src_h: u32,
    dst: u32, dst_pitch: u32, dst_w: u32, dst_h: u32,
    large: u32,                // 1: the source has 2^20 pixels or more
};
@group(0) @binding(0) var<storage, read_write> texels: array<u32>;
@group(0) @binding(1) var<storage, read> straight: array<u32>;
@group(0) @binding(2) var<uniform> level: Step;

// the bottom row comes first in the preview's textures
@compute @workgroup_size(64)
fn cs_flip(@builtin(global_invocation_id) at: vec3<u32>) {
    if (at.x >= level.src_w || at.y >= level.src_h / 2u) { return; }
    let a = at.y * level.src_pitch + at.x;
    let b = (level.src_h - 1u - at.y) * level.src_pitch + at.x;
    let kept = texels[a];
    texels[a] = texels[b];
    texels[b] = kept;
}

fn bytes(p: u32) -> vec4<u32> {
    return vec4<u32>(p & 255u, (p >> 8u) & 255u, (p >> 16u) & 255u, p >> 24u);
}
fn word(c: vec4<u32>) -> u32 {
    return c.r | (c.g << 8u) | (c.b << 16u) | (c.a << 24u);
}
fn premultiplied(p: u32) -> vec4<u32> {
    let c = bytes(p);
    // the same as (t + (t >> 8) + 128) >> 8 for t = colour * alpha, which AMD's Vulkan driver
    // compiles to twice the result
    return vec4<u32>((c.rgb * (c.a * 257u) + 32768u) >> vec3<u32>(16u), c.a);
}
fn looked_up(a: u32, v: u32) -> u32 {        // the value v of a pixel with the alpha a, not premultiplied
    let i = a * 256u + v;
    return (straight[i >> 2u] >> ((i & 3u) * 8u)) & 255u;
}
// Qt's scaling of a large picture: the mean of four premultiplied pixels, rounded down
fn large_level(at: vec2<u32>) -> u32 {
    let i = level.src + at.y * 2u * level.src_pitch + at.x * 2u;
    let j = i + level.src_pitch;
    let m = (premultiplied(texels[i]) + premultiplied(texels[i + 1u])
             + premultiplied(texels[j]) + premultiplied(texels[j + 1u])) >> vec4<u32>(2u);
    return word(vec4<u32>(looked_up(m.a, m.r), looked_up(m.a, m.g), looked_up(m.a, m.b), m.a));
}
// ... and of any smaller one: 16 bits a channel, blended down and then across. Its weights are
// 0x8001 and 0x7fff, and four pixels in a row are only premultiplied if one of them is not opaque.
fn four_opaque(row: u32, x: u32) -> bool {
    let first = row + (x & ~3u);
    var all_bits = texels[first];
    for (var i = 1u; i < min(4u, level.src_w); i++) { all_bits &= texels[first + i]; }
    return (all_bits >> 24u) == 255u;
}
fn wide(p: u32, opaque: bool) -> vec4<u32> {
    let c = bytes(p) * 257u;
    if (opaque) { return c; }
    let t = (c.rgb * c.a) >> vec3<u32>(16u);
    return vec4<u32>(t + (t >> vec3<u32>(15u)), c.a);
}
fn between(a: vec4<u32>, b: vec4<u32>) -> vec4<u32> {
    return ((a * 0x8001u) >> vec4<u32>(16u)) + ((b * 0x7fffu) >> vec4<u32>(16u));
}
fn small_level(at: vec2<u32>) -> u32 {
    let x0 = min(at.x * 2u, level.src_w - 1u);
    let x1 = min(at.x * 2u + 1u, level.src_w - 1u);
    let r0 = level.src + min(at.y * 2u, level.src_h - 1u) * level.src_pitch;
    let r1 = level.src + min(at.y * 2u + 1u, level.src_h - 1u) * level.src_pitch;
    let o0 = four_opaque(r0, x0);
    let o1 = four_opaque(r1, x0);
    let v = between(between(wide(texels[r0 + x0], o0), wide(texels[r1 + x0], o1)),
                    between(wide(texels[r0 + x1], o0), wide(texels[r1 + x1], o1)));
    if (v.a == 0u) { return 0u; }
    let whole = v.rgb * 510u + v.a;
    let q = whole / (2u * v.a);
    // a tie goes to the even number
    let tie = vec3<u32>(whole == q * (2u * v.a)) & q & vec3<u32>(1u);
    let half = v.a + 128u;
    return word(vec4<u32>(min(q - tie, vec3<u32>(255u)), (half - (half >> 8u)) >> 8u));
}
@compute @workgroup_size(8, 8)
fn cs_half(@builtin(global_invocation_id) at: vec3<u32>) {
    if (at.x >= level.dst_w || at.y >= level.dst_h) { return; }
    var p: u32;
    if (level.large != 0u) { p = large_level(at.xy); } else { p = small_level(at.xy); }
    texels[level.dst + at.y * level.dst_pitch + at.x] = p;
}
"""


def _between(a: int, b: int) -> int:
    return (a * 0x8001 >> 16) + (b * 0x7fff >> 16)


VALUES_WGSL = """
struct Step {                    // a level and the one it is made from, in words of the buffer
    src: u32, src_pitch: u32, src_w: u32, src_h: u32,
    dst: u32, dst_pitch: u32, dst_w: u32, dst_h: u32,
    large: u32,                // 1: the source has 2^20 pixels or more
};
@group(0) @binding(0) var<storage, read_write> words: array<u32>;
@group(0) @binding(2) var<uniform> level: Step;
@group(1) @binding(0) var whole: texture_2d<f32>;

const OPAQUE = __OPAQUE__u;      // what small_level (above) has as the alpha of an opaque picture

fn between(a: vec4<u32>, b: vec4<u32>) -> vec4<u32> {
    return ((a * 0x8001u) >> vec4<u32>(16u)) + ((b * 0x7fffu) >> vec4<u32>(16u));
}
// Four texels, each made of a left and a right one of the row ``a`` and of ``b``, the one above it
// (which is the first one in MIPS_WGSL, where the picture is upside down)
fn mean(a_left: vec4<u32>, a_right: vec4<u32>, b_left: vec4<u32>, b_right: vec4<u32>) -> u32 {
    var c = (a_left + a_right + b_left + b_right) >> vec4<u32>(2u);
    if (level.large == 0u) {
        let v = between(between(a_left * 257u, b_left * 257u), between(a_right * 257u, b_right * 257u));
        let wide = v * 510u + OPAQUE;
        let q = wide / (2u * OPAQUE);
        c = min(q - (vec4<u32>(wide == q * (2u * OPAQUE)) & q & vec4<u32>(1u)), vec4<u32>(255u));
    }
    return c.x | (c.y << 8u) | (c.z << 16u) | (c.w << 24u);
}
// (the lower row, the upper row, the column on the left, on the right) for the word ``at``
fn from_where(at: vec2<u32>) -> vec4<u32> {
    let last = vec2<u32>(level.src_w, level.src_h) - 1u;
    return vec4<u32>(min(at.y * 2u + 1u, last.y), min(at.y * 2u, last.y), at.x * 8u,
                     select(at.x * 8u + 1u, 0u, last.x == 0u));
}
fn put(at: vec2<u32>, four: u32) { words[level.dst + at.y * level.dst_pitch + at.x] = four; }

// the texels x, x + 2, x + 4 and x + 6 of a row
fn opened(x: u32, y: u32) -> vec4<u32> {
    let at = min(vec4<u32>(x, x + 2u, x + 4u, x + 6u), vec4<u32>(level.src_w - 1u));
    let c = vec4<f32>(textureLoad(whole, vec2<u32>(at.x, y), 0).r, textureLoad(whole, vec2<u32>(at.y, y), 0).r,
                      textureLoad(whole, vec2<u32>(at.z, y), 0).r, textureLoad(whole, vec2<u32>(at.w, y), 0).r);
    return vec4<u32>(c * 255.0 + 0.5);
}
fn kept(x: u32, y: u32) -> vec4<u32> {
    let i = level.src + y * level.src_pitch + (x >> 2u);
    let a = words[i] >> ((x & 3u) * 8u);
    let b = words[i + 1u] >> ((x & 3u) * 8u);
    return vec4<u32>(a, a >> 16u, b, b >> 16u) & vec4<u32>(255u);
}
@compute @workgroup_size(8, 8)
fn cs_first(@builtin(global_invocation_id) at: vec3<u32>) {
    if (at.x * 4u >= level.dst_w || at.y >= level.dst_h) { return; }
    let w = from_where(at.xy);
    put(at.xy, mean(opened(w.z, w.x), opened(w.w, w.x), opened(w.z, w.y), opened(w.w, w.y)));
}
@compute @workgroup_size(8, 8)
fn cs_next(@builtin(global_invocation_id) at: vec3<u32>) {
    if (at.x * 4u >= level.dst_w || at.y >= level.dst_h) { return; }
    let w = from_where(at.xy);
    put(at.xy, mean(kept(w.z, w.x), kept(w.w, w.x), kept(w.z, w.y), kept(w.w, w.y)));
}
""".replace("__OPAQUE__", str(_between(*[_between(65535, 65535)] * 2)))


_BLOCKS = """
struct Picture {
    src: u32, src_pitch: u32, src_w: u32, src_h: u32,
    dst: u32, dst_pitch: u32, dst_w: u32, dst_h: u32,
    grey: u32,                 // 1: the file has one channel, 2: its transparency is not read
};
@group(0) @binding(0) var<storage, read_write> texels: array<u32>;
@group(0) @binding(2) var<uniform> level: Picture;
@group(1) @binding(0) var blocks: texture_2d<f32>;
@group(1) @binding(1) var<uniform> weights: array<vec4<i32>, __WEIGHTS__>;

fn bytes(p: u32) -> vec4<u32> {
    return vec4<u32>(p & 255u, (p >> 8u) & 255u, (p >> 16u) & 255u, p >> 24u);
}
fn word(c: vec4<u32>) -> u32 {
    return c.r | (c.g << 8u) | (c.b << 16u) | (c.a << 24u);
}
fn opened(at: vec2<u32>) -> vec4<u32> {
    let c = vec4<u32>(textureLoad(blocks, at, 0) * 255.0 + 0.5);
    if (level.grey == 1u) { return vec4<u32>(c.rrr, 255u); }
    if (level.grey == 2u) { return vec4<u32>(c.rgb, 255u); }
    return c;
}
// the bottom row comes first in the preview's textures
fn put(at: vec2<u32>, c: vec4<u32>) {
    texels[level.dst + (level.dst_h - 1u - at.y) * level.dst_pitch + at.x] = word(c);
}
@compute @workgroup_size(8, 8)
fn cs_open(@builtin(global_invocation_id) at: vec3<u32>) {
    if (at.x < level.dst_w && at.y < level.dst_h) { put(at.xy, opened(at.xy)); }
}

const FACTOR = __FACTOR__u;                 // the file is so many times larger
const TAPS = 6u * FACTOR;                   // texels of a row (or column) that make one,
const LEAD = 5u * FACTOR / 2u;              // the first of them so far before it
const LINES = 13u * FACTOR;                 // rows that 8 rows of the result are made of
var<workgroup> across: array<u32, 8u * LINES>;

fn weight(line: u32, i: u32) -> i32 {
    let k = line * TAPS + i;
    return weights[k >> 2u][k & 3u];
}
fn line_of(at: u32, count: u32) -> u32 {    // the weights of a texel: near the edges it has its own
    if (at < 3u) { return at; }
    if (at + 3u >= count) { return at + 7u - count; }
    return 3u;
}
fn texel(x: u32, y: u32) -> vec4<i32> {
__TEXEL__
}
fn rounded(sum: vec4<i32>) -> vec4<u32> {
    return vec4<u32>(clamp(sum >> vec4<u32>(22u), vec4<i32>(0), vec4<i32>(255)));
}
@compute @workgroup_size(8, 26)
fn cs_shrink(@builtin(workgroup_id) tile: vec3<u32>, @builtin(local_invocation_id) me: vec3<u32>) {
    let size = vec2<u32>(level.dst_w, level.dst_h);
    let last = vec2<i32>(size * FACTOR) - 1;
    let first = tile.xy * 8u;
    let x = first.x + me.x;
    let column = line_of(x, size.x);
    for (var part = 0u; part < LINES / 26u; part++) {
        let row = part * 26u + me.y;
        let y = u32(clamp(i32(first.y * FACTOR + row) - i32(LEAD), 0, last.y));
        var sum = vec4<i32>(1 << 21u);
        for (var i = 0u; i < TAPS; i++) {
            sum += texel(u32(clamp(i32(x * FACTOR + i) - i32(LEAD), 0, last.x)), y) * weight(column, i);
        }
        across[row * 8u + me.x] = word(rounded(sum));
    }
    workgroupBarrier();
    let y = first.y + me.y;
    if (me.y >= 8u || x >= size.x || y >= size.y) { return; }
    let line = line_of(y, size.y);
    var sum = vec4<i32>(1 << 21u);
    for (var i = 0u; i < TAPS; i++) {
        sum += vec4<i32>(bytes(across[(me.y * FACTOR + i) * 8u + me.x])) * weight(line, i);
    }
    var c = rounded(sum);
    if (c.a != 0u && c.a != 255u) { c = vec4<u32>(min(c.rgb * 255u / c.a, vec3<u32>(255u)), c.a); }
    put(vec2<u32>(x, y), c);
}
"""


def blocks_wgsl(factor: int, halve: bool, weights: int) -> str:
    if halve:
        texel = ("    let a = vec2<u32>(x, y) * 2u;\n"
                 "    return vec4<i32>((opened(a) + opened(a + vec2<u32>(1u, 0u)) + opened(a + vec2<u32>(0u, 1u))\n"
                 "                      + opened(a + vec2<u32>(1u, 1u)) + 2u) >> vec4<u32>(2u));")
    else:
        texel = ("    let c = opened(vec2<u32>(x, y));\n"
                 "    return vec4<i32>(vec4<u32>((c.rgb * (c.a * 257u) + 32896u) >> vec3<u32>(16u), c.a));")
    return (_BLOCKS.replace("__FACTOR__", str(factor)).replace("__WEIGHTS__", str(weights))
            .replace("__TEXEL__", texel))


_NUMBERS = """
@group(0) @binding(0) var<storage, read_write> words: array<u32>;
const BLOCKS = __BLOCKS__u;             // the most a text can have
const COUNTS = BLOCKS * 64u;            // numbers in each block, later: in those before it in its row
const ROWS = COUNTS + BLOCKS;           // the same for each row of 256 blocks
const FOUND = ROWS + BLOCKS / 256u;     // all numbers of the text (two words), then the numbers

const MINUS = 1u << 26u;                // what stands above a number's 53 bits and 5 for its decimals
const OTHER = 1u << 27u;                // not a plain number: the first word says where it begins
const MARK = 1u << 28u;                 // a ~, which goes before every list

fn blocks() -> u32 { return words[0] & 0xffffffu; }

// 0x80 for each of the four characters in word i that is not blank
fn solid(i: u32) -> u32 {
    if (i == 0u) { return 0u; }
    let w = words[i];
    return (((w & 0x7f7f7f7fu) + 0x5f5f5f5fu) | w) & 0x80808080u;
}
fn before(block: u32) -> u32 {
    if (block == 0u) { return 0u; }
    return solid(block * 64u - 1u);
}
fn first_ones(now: u32, last: u32) -> u32 { return now & ~((now << 8u) | (last >> 24u)); }

@compute @workgroup_size(64)
fn cs_count(@builtin(global_invocation_id) id: vec3<u32>) {
    if (id.x >= blocks()) { return; }
    var last = before(id.x);
    var n = 0u;
    for (var i = id.x * 64u; i < id.x * 64u + 64u; i++) {
        let now = solid(i);
        n += countOneBits(first_ones(now, last));
        last = now;
    }
    words[COUNTS + id.x] = n;
}
@compute @workgroup_size(1)
fn cs_row(@builtin(global_invocation_id) id: vec3<u32>) {
    var sum = 0u;
    for (var i = id.x * 256u; i < min(id.x * 256u + 256u, blocks()); i++) {
        let n = words[COUNTS + i];
        words[COUNTS + i] = sum;
        sum += n;
    }
    words[ROWS + id.x] = sum;
}
@compute @workgroup_size(1)
fn cs_all() {
    var sum = 0u;
    for (var i = 0u; i < (blocks() + 255u) / 256u; i++) {
        let n = words[ROWS + i];
        words[ROWS + i] = sum;
        sum += n;
    }
    words[FOUND] = sum;
    words[FOUND + 1u] = 0u;
}

fn character(p: u32) -> u32 { return (words[p >> 2u] >> ((p & 3u) * 8u)) & 255u; }

fn read_number(start: u32, to: u32) {
    var p = start;
    var c = character(p);
    if (c == 126u) {
        words[to] = 0u;
        words[to + 1u] = MARK;
        return;
    }
    var above = 0u;
    if (c == 45u) {
        above = MINUS;
        p += 1u;
        c = character(p);
    }
    var low = 0u;                       // the digits as one number of 64 bits
    var high = 0u;
    var digits = 0u;                    // without zeros in front
    var decimals = 0u;
    var any_digit = false;
    var point = false;
    while (p < start + 64u) {
        let digit = c - 48u;
        if (digit <= 9u) {
            let a = (low & 0xffffu) * 10u + digit;
            let b = (low >> 16u) * 10u + (a >> 16u);
            low = (a & 0xffffu) | (b << 16u);
            high = high * 10u + (b >> 16u);
            any_digit = true;
            if ((low | high) != 0u) { digits += 1u; }
            if (point) { decimals += 1u; }
        } else if (c == 46u && !point) {
            point = true;
        } else {
            break;
        }
        p += 1u;
        c = character(p);
    }
    if (c == 101u && any_digit && character(p + 1u) == 45u && character(p + 2u) - 48u <= 9u) {
        var shift = character(p + 2u) - 48u;            // e-5, e-05: so many decimals more
        p += 3u;
        c = character(p);
        if (c - 48u <= 9u) {
            shift = shift * 10u + c - 48u;
            c = character(p + 1u);
        }
        decimals += shift;
        point = true;
    }
    if (c > 32u || !any_digit || digits > 18u || high >= (1u << 21u) || decimals > 22u
            || (point && (words[0] >> 31u) != 0u)) {
        words[to] = start;
        words[to + 1u] = OTHER;
        return;
    }
    words[to] = low;
    words[to + 1u] = high | (decimals << 21u) | above;
}
@compute @workgroup_size(64)
fn cs_read(@builtin(global_invocation_id) id: vec3<u32>) {
    if (id.x >= blocks()) { return; }
    var last = before(id.x);
    var to = FOUND + 2u + 2u * (words[ROWS + (id.x >> 8u)] + words[COUNTS + id.x]);
    for (var i = id.x * 64u; i < id.x * 64u + 64u; i++) {
        let now = solid(i);
        var left = first_ones(now, last);
        last = now;
        while (left != 0u) {
            read_number(i * 4u + (countTrailingZeros(left) >> 3u), to);
            to += 2u;
            left &= left - 1u;
        }
    }
}
"""


def numbers_wgsl(blocks: int) -> str:
    return _NUMBERS.replace("__BLOCKS__", str(blocks))


FIRST_MAP = 3


def mesh_wgsl(slots: int, array: bool = False) -> str:
    if array:
        decls = f"@group(2) @binding(0) var maps: binding_array<texture_2d<f32>, {slots}>;"
        read = "    return textureSampleGrad(maps[slot], ms, uv, gx, gy);"
    else:
        decls = "\n".join(
            f"@group(1) @binding({FIRST_MAP + i}) var t{i}: texture_2d<f32>;" for i in range(slots))
        read = "\n".join(
            ["    switch slot {"]
            + [f"        case {i}u: {{ return textureSampleGrad(t{i}, ms, uv, gx, gy); }}" for i in range(slots)]
            + ["        default: { return vec4<f32>(1.0); }", "    }"])
    body = (_MESH.replace("__TEXTURE_DECLS__", decls)
            .replace("__TEXTURE_READ__", read)
            .replace("__TOP_DOWN__", f"{TOP_DOWN}u")
            .replace("__NO__", f"{NO_SLOT}u"))
    return _COMMON + body + _SKY
