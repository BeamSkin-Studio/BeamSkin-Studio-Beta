from __future__ import annotations

NO_SLOT = 0xFF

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
    env: vec4<f32>,          // x intensity, y top mips not uploaded, z background mip, w uploaded mips - 1
    paint: array<vec4<f32>, 3>,        // linear paint colours (instanceColors)
    paint_data: array<vec4<f32>, 3>,   // roughness, metallic, clear coat, clear coat roughness
    amb: vec4<f32>,          // rgb the level's flat ambient colour (Sun.ambient), w its weight against the SH
    world: vec4<f32>,        // x cos, y sin of the vehicle's heading in the level (cubemap lookups turn with it)
};
@group(0) @binding(0) var<uniform> fr: Frame;
@group(0) @binding(1) var env_tex: texture_cube<f32>;
@group(0) @binding(2) var env_samp: sampler;
@group(0) @binding(3) var<storage, read> sh: array<vec4<f32>, 9>;
// the level's lights. Header: [0] = (count, sky shadow layer or -1, 1 / shadow map size, -),
// [1..4] = sky shadow matrix columns. Then 8 vec4 per light:
// (pos.xyz, 1/radius), (travel dir.xyz, kind 0 point / 1 spot / 2 sun), (rgb, brightness),
// (cosOuter, invFalloff, shadow layer or -1, -), shadow matrix columns
@group(0) @binding(4) var<storage, read> lights: array<vec4<f32>>;
@group(0) @binding(5) var shadow_tex: texture_depth_2d_array;
@group(0) @binding(6) var shadow_samp: sampler_comparison;

const LIGHT_HEAD: u32 = 5u;
const LIGHT_STRIDE: u32 = 8u;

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
    let sh_part = sh_irradiance(cube_dir(n)) * fr.env.x;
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
    emis: vec4<f32>,     // emissive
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
    s_under: vec4<f32>,  // skin: has layers below, has mask, uv flags (see vs), -
    s_mat: vec4<f32>,    // skin: roughness, metallic, clear coat, retroreflectivity
    s_det: vec4<f32>,    // skin: detail scale xy, clear coat roughness, uses uv set 0 for colour
    s_p1: vec4<f32>,     // colorable skin paints (linear)
    s_p2: vec4<f32>,
    s_p3: vec4<f32>,
};
@group(1) @binding(0) var<uniform> m: MatU;
@group(1) @binding(1) var ms: sampler;
__TEXTURE_DECLS__

fn tex(slot: u32, uv: vec2<f32>, gx: vec2<f32>, gy: vec2<f32>) -> vec4<f32> {
    switch slot {
__TEXTURE_CASES__
        default: { return vec4<f32>(1.0); }
    }
}

struct VIn {
    @location(0) pos: vec3<f32>,
    @location(1) nrm: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) uv0: vec2<f32>,
    @location(4) uv1: vec2<f32>,
    @location(5) col: vec4<f32>,
};
struct VOut {
    @builtin(position) clip: vec4<f32>,
    @location(0) n: vec3<f32>,
    @location(1) pos: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) uv0: vec2<f32>,
    @location(4) uv1: vec2<f32>,
    @location(5) col: vec4<f32>,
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
        let L = m.layers[i];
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
        var iem = L.emis.rgb;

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
    let gcx = dpdx(uvc);
    let gcy = dpdy(uvc);
    let uv_mask = select(uvc, u.uv0, (fl & 2u) != 0u);
    let uv_surf = select(uvc, u.uv0, (fl & 4u) != 0u);
    let uv_under = select(uvc, u.uv0, (fl & 8u) != 0u);
    let uv_det = select(uvc, u.uv0, (fl & 16u) != 0u) * m.s_det.xy;
    let t = tex(0u, uvc, gcx, gcy);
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
        out.d += l2.rgb * irr * retro_mul;
        out.s += dd * g * f * irr * l2.rgb;
    }
    return out;
}

fn sky_colour(dir: vec3<f32>) -> vec3<f32> {
    return textureSampleLevel(env_tex, env_samp, cube_dir(dir), fr.env.z).rgb * fr.env.x;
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

@fragment
fn fs_main(v: VOut, @builtin(front_facing) front: bool) -> @location(0) vec4<f32> {
    var u: UvSet;
    u.uv0 = v.uv0;
    u.uv1 = v.uv1;
    // vertex colours are 8-bit sRGB values (like the game's vertex colour stream): linear for lighting
    let vc = v.col.rgb;
    u.vc = select(pow((vc + vec3<f32>(0.055)) / 1.055, vec3<f32>(2.4)), vc / 12.92, vc <= vec3<f32>(0.04045));
    u.d0x = dpdx(v.uv0);
    u.d0y = dpdy(v.uv0);
    u.d1x = dpdx(v.uv1);
    u.d1y = dpdy(v.uv1);
    let dp1 = dpdx(v.pos);
    let dp2 = dpdy(v.pos);

    let mode = m.head.y;
    if (mode == 4u) { return shadow_catcher(v.pos); }
    var s: Surf;
    if (mode == 1u) {
        s = eval_layers(u);
    } else if (mode == 2u) {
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
    let flags = m.head.z;
    let alpha = s.opacity * m.headf.y;
    if ((flags & 1u) != 0u && alpha < m.headf.x) { discard; }
    // translucent: nothing is drawn where the opacity is 0 (permutations.h.hlsl), even with PreMulAlpha
    if ((flags & 2u) != 0u && alpha <= 0.0) { discard; }
    if ((flags & 16u) != 0u && !front) { discard; }
    if ((flags & 128u) != 0u && front) { discard; }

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
        col += coat * rf * vis * fr.env.x * ibl;
        rf = vec3<f32>(1.0) - rf;
    }
    let resp = rf * env_brdf(spec, rough, dnv) * vis * hv;
    col += textureSampleLevel(env_tex, env_samp, cube_dir(r), env_lod(rough)).rgb * resp * fr.env.x * ibl;
    // translucent materials carry coverage in that gbuffer alpha instead, so no retro
    let retro = select(clamp(s.retro, 0.0, 1.0), 0.0, (flags & 2u) != 0u);
    let lit = level_lights(v.pos, n, ng, vdir, spec, rough, true, retro);
    col += diff * lit.d + lit.s * PI;
    col += s.emissive;

    let out_alpha = select(1.0, clamp(alpha, 0.0, 1.0), (flags & 2u) != 0u);
    return vec4<f32>(max(col, vec3<f32>(0.0)), out_alpha);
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
// ep[0] = target luminance, exposure scale (2^EV), low percentile, high percentile
// ep[1] = image width, height, min exposure, max exposure
// ep[2].x = 1 for manual exposure: the metered exposure in ex[2] is kept (locked) and only
//           scaled by 2^EV; 0 = auto exposure, ex[2] follows the meter every frame

const BINS: u32 = 64u;
const LOG_MIN: f32 = -14.0;
const LOG_RANGE: f32 = 22.0;
var<workgroup> bins: array<atomic<u32>, 64>;

@compute @workgroup_size(256)
fn cs_exposure(@builtin(local_invocation_index) li: u32) {
    if (li < BINS) { atomicStore(&bins[li], 0u); }
    workgroupBarrier();
    let w = u32(ep[1].x);
    let h = u32(ep[1].y);
    for (var k = li; k < 16384u; k = k + 256u) {
        let gx = k % 128u;
        let gy = k / 128u;
        let px = vec2<i32>(i32((gx * 2u + 1u) * w / 256u), i32((gy * 2u + 1u) * h / 256u));
        let c = textureLoad(hdr, px, 0).rgb;
        let lum = dot(c, vec3<f32>(0.2126, 0.7152, 0.0722));
        let l = log2(max(lum, 1e-7));
        let b = u32(clamp((l - LOG_MIN) / LOG_RANGE * f32(BINS), 0.0, f32(BINS - 1u)));
        atomicAdd(&bins[b], 1u);
    }
    workgroupBarrier();
    if (li == 0u) {
        let total = 16384.0;
        let low = ep[0].z * total;
        let high = ep[0].w * total;
        var prefix = 0.0;
        var sum_log = 0.0;
        var weight = 0.0;
        for (var b = 0u; b < BINS; b = b + 1u) {
            let n = f32(atomicLoad(&bins[b]));
            let next = prefix + n;
            let keep = max(0.0, min(next, high) - max(prefix, low));
            let center = LOG_MIN + (f32(b) + 0.5) / f32(BINS) * LOG_RANGE;
            sum_log = sum_log + center * keep;
            weight = weight + keep;
            prefix = next;
        }
        var avg = 0.0;
        if (weight > 0.0) { avg = sum_log / weight; }
        if (ep[2].x < 0.5 || ex[2] <= 0.0) { ex[2] = ep[0].x / exp2(avg); }
        let exposure = clamp(ex[2] * ep[0].y, ep[1].z, ep[1].w);
        ex[0] = exposure;
        ex[1] = avg;
    }
}
"""

TONEMAP_WGSL = """
@group(0) @binding(0) var hdr: texture_2d<f32>;
@group(0) @binding(1) var<storage, read> ex: array<f32, 4>;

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
    let c = textureLoad(hdr, vec2<i32>(v.clip.xy), 0).rgb * ex[0];
    return vec4<f32>(to_srgb(clamp(gt7_tonemap(c), vec3<f32>(0.0), vec3<f32>(1.0))), 1.0);
}
"""


def mesh_wgsl(slots: int) -> str:
    decls = "\n".join(
        f"@group(1) @binding({2 + i}) var t{i}: texture_2d<f32>;" for i in range(slots))
    cases = "\n".join(
        f"        case {i}u: {{ return textureSampleGrad(t{i}, ms, uv, gx, gy); }}" for i in range(slots))
    body = (_MESH.replace("__TEXTURE_DECLS__", decls)
            .replace("__TEXTURE_CASES__", cases)
            .replace("__NO__", f"{NO_SLOT}u"))
    return _COMMON + body + _SKY
